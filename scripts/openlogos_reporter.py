#!/usr/bin/env python3
"""OpenLogos 共享 runner 与 reporter（fix-sync-injection-migration）。

回归脚本共用的三件事：按用例列表逐条执行、逐条打印结果、把结果按用例 ID 合并写入
logos/resources/verify/test-results.jsonl（格式见 logos/spec/test-results.md）。
scripts/test_team_launch.py 与 scripts/test_sync_injection.py 都经由本模块收尾，
reporter 的写法只有这一份。纯 Python 标准库，零第三方依赖。

用法（在回归脚本末尾）：
    sys.dont_write_bytecode = True      # 导入本模块不在 scripts/ 下留 __pycache__
    from openlogos_reporter import run_cases
    def main():
        return run_cases(CASES, "S02", tmp_prefix="team-launch-")
    if __name__ == "__main__":
        sys.exit(main())
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# 入口把标准流重配置为 UTF-8（详细设计第 4 节）：环境显式设了 PYTHONIOENCODING=gbk 时，
# 标准流会跟随系统区域设置变 GBK；标准流被重定向成没有 reconfigure 方法的对象时
# （如 redirect_stdout(io.StringIO())）安静跳过，不影响 run_cases 的调用形态与行为。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RESULT_PATH = ROOT / "logos" / "resources" / "verify" / "test-results.jsonl"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def merge_report(result_path, results):
    """运行结束时一次性合并：读现有文件 → 剔除自身 ID 的旧记录 → 追加本次记录 →
    原地覆写，保留其他脚本的记录（沿用 lint_skills.py 先例）。
    不做原子替换：验收沙箱下结果文件可能是单独挂载的可写路径，替换整个文件会失败。"""
    result_path.parent.mkdir(parents=True, exist_ok=True)
    ours = {r["id"] for r in results}
    kept = []
    if result_path.exists():
        for line in result_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                kept.append(line)   # 损坏行原样保留
                continue
            if rec.get("id") not in ours:
                kept.append(line)
    with result_path.open("w", encoding="utf-8", newline="\n") as f:   # 显式 LF：Windows 文本模式默认会翻转换行
        for line in kept:
            f.write(line + "\n")
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


class CaseSkipped(Exception):
    """用例上报「环境感知跳过」的专用异常（携带跳过原因文本）。

    强门禁：只有 os.name == "nt" 且 case_id 在 run_cases 的 allow_skip 白名单内、
    原因非空时才按 status="skip" 上报；其他任何平台或任何用例抛出本异常一律按
    fail 上报（退出码 1）——skip 永不静默。"""
    pass


def _eligible_cases(cases):
    """OpenLogos 切片验收只执行并上报本轮 eligible 用例；未设置变量时保持全量运行。"""
    raw = os.environ.get("OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS")
    if raw is None:
        return list(cases)
    try:
        eligible = json.loads(raw)
    except ValueError as e:
        raise ValueError("OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS 不是合法 JSON") from e
    if not isinstance(eligible, list) or not all(isinstance(case_id, str) for case_id in eligible):
        raise ValueError("OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS 必须是用例 ID 字符串数组")
    allowed = set(eligible)
    return [(case_id, fn) for case_id, fn in cases if case_id in allowed]


def run_cases(cases, scenario, *, result_path=None, tmp_prefix="case-", label="回归", allow_skip=None):
    """逐条执行用例并上报。

    cases：[(用例 ID, fn)]；fn(临时目录) 正常返回即通过，抛出任何异常即失败
    （AssertionError 记其消息，其他异常记「类型: 消息」，不让 runner 中断）。
    每条用例独占一个系统临时目录，跑完即删。
    result_path 缺省为仓库的结果文件；测试本模块自身时可指向临时文件。
    OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS 存在时，只执行并上报列表内的用例；
    其余用例属于未来切片，不打印结果行，也不写入账本。
    allow_skip：允许「环境感知跳过」的用例 ID 白名单（默认 None=不允许任何跳过）。
    仅当 os.name == "nt" 且 case_id 在白名单内、原因非空时，抛 CaseSkipped 才按
    status="skip" 上报（stdout 打印 ⊘ 行）；其他任何平台或任何用例抛 CaseSkipped
    一律按 fail 上报（退出码 1）——skip 永不静默。
    返回退出码：0 全部通过，1 至少一条失败。
    """
    cases = _eligible_cases(cases)
    result_path = Path(result_path) if result_path is not None else DEFAULT_RESULT_PATH
    results = []
    any_fail = False
    for case_id, fn in cases:
        tmp = Path(tempfile.mkdtemp(prefix=tmp_prefix))
        started = time.monotonic()
        err = None
        skip_reason = None
        try:
            fn(tmp)
        except CaseSkipped as sk:
            skip_reason = str(sk).strip()
        except AssertionError as e:
            err = str(e)
        except Exception as e:   # 意外异常同样按用例失败上报，不让 runner 中断
            err = f"{type(e).__name__}: {e}"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if skip_reason is not None:
            # 强门禁：仅 Windows + 白名单 + 原因非空才允许 skip；否则一律判 fail
            allowed = (os.name == "nt" and bool(allow_skip) and case_id in allow_skip
                       and skip_reason)
            if allowed:
                rec = {"id": case_id, "scenario": scenario, "status": "skip",
                       "duration_ms": round((time.monotonic() - started) * 1000),
                       "timestamp": now(), "reason": skip_reason}
                results.append(rec)
                print(f"⊘ {case_id} — {skip_reason}")
                any_fail = any_fail or False
                continue
            err = f"CaseSkipped（不允许跳过）: {skip_reason}"
        rec = {"id": case_id, "scenario": scenario, "status": "pass" if err is None else "fail",
               "duration_ms": round((time.monotonic() - started) * 1000), "timestamp": now()}
        if err is not None:
            rec["error"] = err
        results.append(rec)
        mark = "✓" if err is None else "✗"
        print(f"{mark} {case_id}" + (f" — {err}" if err else ""))
        any_fail = any_fail or err is not None
    merge_report(result_path, results)
    try:
        shown = result_path.relative_to(ROOT)
    except ValueError:
        shown = result_path
    print(f"{label} {len(cases)} 条用例，结果已合并写入 {shown}")
    return 1 if any_fail else 0


# ———————— 跨平台测试公共层（M8 Windows 取证修复，供各回归脚本复用） ————————
# 纯 Python 标准库；只在本文件内新增，不改变 run_cases / merge_report 的既有行为。

def _is_windows():
    return os.name == "nt"


def _win_usable_bash(p):
    """候选 bash 可用：文件存在，且不是 System32 下的 WSL 启动器（Win32 CreateProcessW
    对裸 "bash" 会优先命中它并报 Bash/Service/0x8007072c）。"""
    try:
        if not os.path.isfile(p):
            return False
    except OSError:
        return False
    low = p.lower()
    return not (low.endswith("bash.exe") and "system32" in low)


def find_bash():
    """定位可用的 bash：Linux/macOS 取 shutil.which("bash")；Windows 上绝不返回
    System32\\bash.exe，依次尝试 MALP_BASH → CLAUDE_CODE_GIT_BASH_PATH → EXEPATH
    （含自身、bin、usr/bin 及上级目录形态）→ PATH 上全部 git.exe 向上 1～3 级父目录
    推导 bin/bash.exe 与 usr/bin/bash.exe → PATH 上非 System32 的 bash.exe → 常见
    Git 安装目录。找不到返回 None。"""
    if not _is_windows():
        found = shutil.which("bash")
        return found

    candidates = []
    if os.environ.get("MALP_BASH"):
        candidates.append(os.environ["MALP_BASH"])
    if os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"):
        candidates.append(os.environ["CLAUDE_CODE_GIT_BASH_PATH"])
    exe_path = os.environ.get("EXEPATH")
    if exe_path:
        up = os.path.dirname(exe_path.rstrip("\\/"))
        for base in (exe_path, up):
            candidates += [os.path.join(base, "bash.exe"),
                           os.path.join(base, "bin", "bash.exe"),
                           os.path.join(base, "usr", "bin", "bash.exe")]
    # PATH 上全部 git.exe（不遇首个就停）向上 1～3 级父目录推导两种形态
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if not d:
            continue
        git_exe = os.path.join(d, "git.exe")
        if os.path.isfile(git_exe):
            cur = d
            for _ in range(3):
                cur = os.path.dirname(cur)
                if not cur or cur == os.path.dirname(cur):
                    break
                candidates.append(os.path.join(cur, "bin", "bash.exe"))
                candidates.append(os.path.join(cur, "usr", "bin", "bash.exe"))
    # PATH 上非 System32 的 bash.exe
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if d:
            candidates.append(os.path.join(d, "bash.exe"))
    # 常见 Git 安装目录
    for base in (r"C:\Program Files\Git", r"C:\Program Files (x86)\Git",
                 r"C:\Git", r"D:\Git"):
        candidates += [os.path.join(base, "bin", "bash.exe"),
                       os.path.join(base, "usr", "bin", "bash.exe")]
    for c in candidates:
        if c and _win_usable_bash(c):
            return c
    return None


def to_posix_path(p):
    """Windows 路径（如 C:\\foo\\bar）转为 Git Bash 识别的 /c/foo/bar；
    POSIX 形态路径原样返回（仅统一反斜杠）。"""
    p = str(p)
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", p)
    if not m:
        return p.replace("\\", "/")
    return "/{}/{}".format(m.group(1).lower(), m.group(2).replace("\\", "/"))


def win_msys_cmdline(argv):
    """Windows 上原生 Python 启动 MSYS2 bash.exe 的命令行构造：subprocess.list2cmdline
    只对含空白/双引号的参数加引号，裸 it's 的单引号会被 MSYS2 吞到行尾（实测已证实）——
    对空串或含空白/双引号/单引号/通配符（'*?[）的参数显式按 Win32 规则双引号包裹
    （内部 " 翻倍），返回完整命令行字符串（交 subprocess.run 直接执行，不经 shell）。"""
    parts = []
    for a in argv:
        if a == "" or re.search(r"""[\s"'*?\[]""", a):
            parts.append('"' + a.replace('"', '""') + '"')
        else:
            parts.append(a)
    return " ".join(parts)


def run_bash(args, **kwargs):
    """封装 subprocess.run 执行 bash 调用：args[0] 为 "bash" 时，Windows 上换成
    find_bash() 的绝对路径并把整行经 win_msys_cmdline 转成字符串命令行（CreateProcessW
    对裸 "bash" 优先命中 System32 的 WSL 启动器；不经 shell）；Linux/macOS 直接传 argv
    列表。其余关键字参数原样透传 subprocess.run。"""
    argv = list(args)
    if _is_windows() and argv and argv[0] == "bash":
        bash = find_bash()
        argv[0] = bash if bash else "bash"
        return subprocess.run(win_msys_cmdline(argv), **kwargs)
    return subprocess.run(argv, **kwargs)


def win_base_env(tmp):
    """Windows 上须合并进受控 env 的基础系统变量：TEMP/TMP 指向用例临时目录（防 Node
    os.tmpdir() 解析成 undefined\\temp）；存在时条件透传 SystemRoot / SystemDrive /
    COMSPEC / ProgramData / WINDIR（防部分工具在假项目内生成 %SystemDrive% 字面缓存
    目录）。绝不打印、记录这些变量的值。POSIX 返回空字典。"""
    if not _is_windows():
        return {}
    env = {"TEMP": str(tmp), "TMP": str(tmp)}
    for k in ("SystemRoot", "SystemDrive", "COMSPEC", "ProgramData", "WINDIR"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def mask_posix_base(text, base):
    """把 text 中 base 的各种路径形态（Windows 原生、正斜杠化、Git Bash 挂载的
    /c/… 形式、含末尾分隔符与否）统一替换为 <BASE>，供跨平台断言比对（后续
    test_xplat.py 复用）。"""
    base = str(base)
    norm = base.replace("\\", "/").rstrip("/\\")
    variants = {base, base.rstrip("\\/"), norm, norm.rstrip("/")}
    m = re.match(r"^([A-Za-z]):/(.*)$", norm)
    if m:
        posix = "/{}/{}".format(m.group(1).lower(), m.group(2)).rstrip("/")
        variants.add(posix)
        variants.add(posix + "/")
    out = text
    for v in sorted((x for x in variants if x), key=len, reverse=True):
        out = out.replace(v, "<BASE>")
    return out
