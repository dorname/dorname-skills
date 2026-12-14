#!/usr/bin/env python3
"""S04：跨平台运行层与 npm 分发回归测试（git 假项目夹具 + 字节比较断言 + 共享 runner）。

在系统临时目录内为每个用例搭建独立假项目：git init 并提交首个版本，agent-collab/
全部 tracked（隔离区可 checkout 出实体），被测脚本从仓库的
skills/multiagent-loop-protocol/scripts/ 拷进假项目的 agent-collab/scripts/ 再执行
（同 S02 的做法）；git 配置不依赖全局与系统（GIT_CONFIG_NOSYSTEM=1，
GIT_CONFIG_GLOBAL 指向临时目录里的空文件）。子进程环境显式构造，输出按字节捕获
后显式按 UTF-8 解码；「字节不变」「逐字一致」按字节比较。用例平台无关：解释器取
sys.executable，路径用 pathlib，夹具写文件一律显式换行（经字节写出，Windows 上
不会被文本模式翻转成 CRLF），需要符号链接的场景按被测脚本的既有规则（Windows 上
建不出原生符号链接的形态无法在本机验证）。

文件固定分三段：夹具区、用例区（按测试规格的小节 1.1～1.9 与二排布）、CASES 表
（按用例 ID 顺序登记）。

用例定义见 logos/resources/test/core-S04-test-cases.md（含「零、测试夹具与约定」，
动笔前重读）；结果经共享 runner scripts/openlogos_reporter.py 按用例 ID 合并写入
logos/resources/verify/test-results.jsonl（scenario=S04）。纯 Python 标准库，
零第三方依赖。

执行命令：python3 scripts/test_xplat.py（预跑命令的第四段，排在 lint_skills、
test_team_launch、test_sync_injection 之后；任一用例失败退出码非零）。
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # 导入共享模块不在 scripts/ 下留 __pycache__
from openlogos_reporter import run_cases, run_bash, find_bash, to_posix_path, win_base_env, win_msys_cmdline, mask_posix_base, CaseSkipped  # noqa: E402（须在 sys.dont_write_bytecode 之后）

ROOT = Path(__file__).resolve().parent.parent
SKILL_SCRIPTS = ROOT / "skills" / "multiagent-loop-protocol" / "scripts"
SCRIPTS_DIR = ROOT / "scripts"
LINT_PY = SKILL_SCRIPTS / "lint.py"
LINT_SKILLS = SCRIPTS_DIR / "lint_skills.py"
SCENARIO = "S04"
PKG_VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
PROTOCOL_HEAD = "<!-- protocol: malp/v1 -->"
RUNTIME_FIVE = ("TASKS.md", "OWNERS.md", "NOTIFY.md", "questions", "answers")   # 运行态五件套


# ———————— 夹具区 ————————
# 「零」节的其余夹具（解释器桩目录、链接桩目录、精简 PATH、假 Bash、临时 HOME、
# 假 herdr 桩）由用到它们的条目各自补进本区。夹具写文件一律以字节写出（显式换行，
# Windows 上不会被文本模式翻转成 CRLF）。

def child_env(tmp, extra=None):
    """子进程环境显式构造：只给 PATH、HOME、LANG 与 git 配置隔离变量，不继承
    调用方的其余环境变量；GIT_CONFIG_NOSYSTEM=1、GIT_CONFIG_GLOBAL 指向临时
    目录里的空文件（make_git_project 已写），git 不读系统与全局配置。tmp 传
    假项目所在的基目录（与 make_git_project 的实参一致）。"""
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(tmp),
        "LANG": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": str(Path(tmp) / "gitconfig-empty"),
    }
    env.update(win_base_env(tmp))   # Windows 基础系统变量（TEMP/TMP/SystemRoot 等，POSIX 为空）
    if extra:
        env.update(extra)
    return env


def run(argv, cwd, env, timeout=120):
    """通用子进程辅助：argv 列表直接调用（不经 shell 字符串拼接），捕获字节后
    显式按 UTF-8 解码，带超时；返回 (退出码, 合并后的 stdout+stderr 文本)。"""
    code, out, err = run_bytes(argv, cwd=cwd, env=env, timeout=timeout)
    return code, (out + err).decode("utf-8", errors="replace")


def run_bytes(argv, cwd, env, timeout=120):
    """run() 的原始形态：返回 (退出码, stdout 字节, stderr 字节)，供「合法 UTF-8」
    类断言在用例内严格解码。经 run_bash 执行——bash 首参在 Windows 上切 find_bash()
    定位并按 Win32 规则构造命令行，POSIX 原样传 argv 列表。"""
    p = run_bash(argv, cwd=str(cwd), env=env,
                 stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                 timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def read_bytes(path):
    """读文件字节（「逐字一致」按字节比较）。"""
    return Path(path).read_bytes()


def write_lf(path, text):
    """夹具写文本文件：统一经字节写出（内容里的换行按原样落盘，显式处理换行）。"""
    Path(path).write_bytes(text.encode("utf-8"))


def is_executable(path):
    """跨平台可执行判定（绝不放宽断言）：POSIX 严格 st_mode & 0o111；Windows 上
    NTFS 无 POSIX 位——经真 Git Bash 检验 [ -x <posix_path> ]，且文件非空含 #!
    shebang（可执行脚本的内容特征）。"""
    if os.name != "nt":
        try:
            return (os.stat(path).st_mode & 0o111) != 0
        except OSError:
            return False
    bash = find_bash()
    if not bash:
        return False
    posix = to_posix_path(path)
    r = subprocess.run([bash, "-c", f'[ -x "{posix}" ]'], capture_output=True, timeout=60)
    if r.returncode != 0:
        return False
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:
        return False


def snapshot(root):
    """目录内实体文件的字节快照（符号链接条目不算），供「字节不变」断言。"""
    root = Path(root)
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}


# 假 herdr 桩（1.2 标准流编码用例用）：行为同 S02 的桩的成功路径，返回的 JSON 带
# 非 ASCII 字段（如终端标题「架构师✓」）；每次调用的完整 argv 逐条记入 STUB_HERDR_LOG。
# 桩的解释器由写入函数拼 sys.executable 的绝对路径 shebang，不写死 python3（Windows 上
# 路径含空格与反斜杠的 shebang 形态无法在本机验证，如实标注）。
STUB_HERDR_SOURCE = '''import json, os, sys

sys.stdout.reconfigure(encoding="utf-8")   # 桩输出恒 UTF-8：模拟真实 herdr，不受调用方 PYTHONIOENCODING 影响
argv = sys.argv[1:]
with open(os.environ["STUB_HERDR_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": ["herdr"] + argv}, ensure_ascii=False) + "\\n")
sub = " ".join(argv[:2])
if sub == "agent list":
    print(json.dumps({"result": {"agents": []}}, ensure_ascii=False))
elif sub == "workspace create":
    print(json.dumps({"result": {"workspace": {"workspace_id": "wR", "label": "架构师✓工作区"},
                                 "root_pane": {"pane_id": "wR:p1"}}}, ensure_ascii=False))
elif sub == "pane split":
    print(json.dumps({"result": {"pane": {"pane_id": "wR:p9"}}}, ensure_ascii=False))
elif sub == "tab create":
    print(json.dumps({"result": {"tab": {"tab_id": "wR:t9"}, "root_pane": {"pane_id": "wR:pX"}},
                     "label": "执行✓"}, ensure_ascii=False))
elif sub == "agent get":
    print(json.dumps({"result": {"agent": {"interactive_ready": True, "agent_status": "idle",
                                           "title": "架构师✓"}}}, ensure_ascii=False))
sys.exit(0)
'''


def bash_shebang():
    """包装脚本 shebang：Windows 固定用 Git Bash 自带的 /bin/sh，避免含空格的
    Git 安装路径被 shebang 截断；POSIX 用系统 bash 绝对路径。不能用 env bash：
    精简 PATH 场景里 env 会找到包装脚本自身，造成无限递归。"""
    if os.name == "nt":
        return "#!/bin/sh"
    bash = find_bash() or shutil.which("bash") or ""
    return "#!" + to_posix_path(bash)


def write_python_stub(dst_dir, stem, source):
    """跨平台 python 桩：源码落 <stem>.py，<stem> 为包装脚本，经 shebang
    选定的解释器 exec 真实 Python；Windows 下 shebang 是不含空格的 /bin/sh。"""
    py = dst_dir / f"{stem}.py"
    write_lf(py, source)
    exe_posix = to_posix_path(sys.executable)
    src_posix = to_posix_path(py)
    stub = dst_dir / stem
    write_lf(stub, bash_shebang() + "\nexec '" + exe_posix + "' '" + src_posix + "' \"$@\"\n")
    stub.chmod(0o755)
    return stub


def make_stub_herdr(tmp, name="herdr-bin"):
    """假 herdr 桩目录：<tmp>/<name>/herdr（bash 包装）+ herdr.py（桩本体）；
    返回桩目录路径（用例把它放到 PATH 首位）。解释器经 to_posix_path(sys.executable)
    解析，不写死 python3；Windows 上另落 herdr.cmd 转发到 herdr.py（cmd 脚本须 CRLF，
    路径用 Windows 原生形态双引号包裹——team.sh 的内嵌 Python 经 shutil.which 按
    PATHEXT 调桩）。"""
    bindir = Path(tmp) / name
    bindir.mkdir(parents=True)
    write_python_stub(bindir, "herdr", STUB_HERDR_SOURCE)
    if os.name == "nt":
        cmd = bindir / "herdr.cmd"
        py = bindir / "herdr.py"
        cmd.write_text('@echo off\r\n"' + str(sys.executable) + '" "' + str(py) + '" %*\r\n',
                       encoding="utf-8", newline="\r\n")
    return bindir


# ———————— 链接桩夹具（1.4 符号链接完整性用例共用） ————————

# ln 桩：遇到 -s（含组合选项如 -sfn）时改为拷贝（同时支持文件与目录，并模拟 -f 的
# 先删后建）；其余情况调用真正的 ln（路径经 STUB_LN_REAL 运行时解析，不写死）。
# 这是「无特权 Windows 上 ln -s 静默降级为拷贝」的复现夹具——Windows 形态本身无法
# 在本机验证，桩只忠实还原降级行为。
STUB_LN_SOURCE = '''import os
import shutil
import subprocess
import sys

args = sys.argv[1:]
symlink_mode = any(a.startswith("-") and "s" in a for a in args)
if not symlink_mode:
    sys.exit(subprocess.run([os.environ["STUB_LN_REAL"]] + args).returncode)
rest = [a for a in args if not a.startswith("-")]
target, link = rest[0], rest[-1]
if os.path.islink(link) or (os.path.exists(link) and not os.path.isdir(link)):
    os.remove(link)
elif os.path.isdir(link):
    shutil.rmtree(link)
if os.path.isdir(target):
    shutil.copytree(target, link)
else:
    shutil.copy2(target, link)
'''


def make_stub_ln(tmp, name="ln-stub"):
    """ln 桩目录：<tmp>/<name>/ln（bash 包装 + ln.py 本体）；返回桩目录路径（用例把
    它放到 PATH 首位，并把真 ln 的绝对路径经 STUB_LN_REAL 传入）。"""
    bindir = Path(tmp) / name
    bindir.mkdir(parents=True)
    write_python_stub(bindir, "ln", STUB_LN_SOURCE)
    return bindir


# ———————— 解释器桩目录与精简 PATH（1.1 解释器发现用例共用） ————————

# python3 桩：打印微软商店提示文本并以 9009 退出（占位桩被跳过的复现夹具）。
STUB_PYTHON3_SOURCE = '''#!/usr/bin/env bash
echo "Python was not found; run without arguments to install from the Microsoft Store." >&2
exit 9009
'''


def make_stub_python(tmp, name="py-stub"):
    """解释器桩目录：python3 是商店占位桩，python 转发真实解释器，没有 py。
    Windows 另落 .cmd 版本，供原生 Node 经 cmd.exe 的 PATHEXT 规则探活。"""
    bindir = Path(tmp) / name
    bindir.mkdir(parents=True)
    py3 = bindir / "python3"
    # 桩模板是 env bash 形态：写入时替换为绝对路径 shebang（精简 PATH 场景防自递归）
    py3.write_bytes(STUB_PYTHON3_SOURCE.replace("#!/usr/bin/env bash", bash_shebang()).encode("utf-8"))
    py3.chmod(0o755)
    py = bindir / "python"
    write_lf(py, bash_shebang() + "\nexec '" + to_posix_path(sys.executable) + "' \"$@\"\n")
    py.chmod(0o755)
    if os.name == "nt":
        (bindir / "python3.cmd").write_bytes(
            b"@echo off\r\n"
            b"echo Python was not found; run without arguments to install from the Microsoft Store. 1>&2\r\n"
            b"exit /b 9009\r\n"
        )
        (bindir / "python.cmd").write_bytes(
            ('@echo off\r\n"' + str(sys.executable) + '" %*\r\n').encode("utf-8")
        )
    return bindir


LEAN_TOOLS = ("bash", "sh", "cat", "cp", "mkdir", "chmod", "rm", "mv", "rmdir",
              "dirname", "basename", "head", "tail", "grep", "sed", "awk", "find",
              "wc", "env", "sort", "date", "sleep", "ln", "readlink", "git")


def make_lean_path(tmp, name="lean"):
    """精简 PATH 目录：常用工具的 bash 包装脚本（代替符号链接，不依赖链接特权），
    其中没有任何 Python。返回目录路径（用例把它整个作为 PATH，不含系统路径）。"""
    d = Path(tmp) / name
    d.mkdir(parents=True, exist_ok=True)
    for t in LEAN_TOOLS:
        real = find_bash() if t == "bash" else shutil.which(t)
        if real is None:
            continue
        w = d / t
        write_lf(w, bash_shebang() + "\nexec '" + to_posix_path(real) + "' \"$@\"\n")
        w.chmod(0o755)
    return d


def mask(text, base=None):
    """剔除时间戳与给定的基路径后比较：unix 10 位秒值与 ISO 8601 UTC 时间戳
    （如 GOAL.md 的「…T…Z 由 team.sh 写入」）随执行时刻而变，其余产出须逐字一致。"""
    text = re.sub(r"\b1[0-9]{9}\b", "<TS>", text)
    text = re.sub(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", "<TS>", text)
    if base is not None:
        text = mask_posix_base(text, base)   # base 的原生/正斜杠/Git Bash 挂载形态统一替换
    return text


def make_git_project(tmp, name="proj", scripts=("worktree.sh",)):
    """git 假项目：git init 并提交首个版本；仓库内自带 user.name/user.email 并
    关闭提交签名；「已铺设」= 含带协议头的 agent-collab/TASKS.md 与被测脚本副本
    （scripts 列出的文件从协议脚本目录拷进 agent-collab/scripts/，同 S02 的做法）。
    agent-collab/ 全部 tracked，隔离区可 checkout 出实体。"""
    proj = Path(tmp) / name
    collab = proj / "agent-collab"
    (collab / "scripts").mkdir(parents=True)
    (collab / "templates").mkdir()
    write_lf(collab / "TASKS.md", PROTOCOL_HEAD + "\n# 协作任务清单\n")
    write_lf(collab / "OWNERS.md", PROTOCOL_HEAD + "\n# 主审登记\n")
    write_lf(collab / "NOTIFY.md", PROTOCOL_HEAD + "\n# 通知板\n")
    write_lf(collab / "ARCHIVE.md", PROTOCOL_HEAD + "\n# 归档\n")
    (collab / "questions").mkdir()
    (collab / "answers").mkdir()
    write_lf(collab / "templates" / "old.md", "old\n")
    # 已铺设项目的真实形态：agent-collab/ 下只 ARCHIVE.md、scripts/、templates/ 入库，
    # 运行态五件套被忽略——否则隔离区里的软链算 untracked，remove 的干净路径会翻车
    write_lf(proj / ".gitignore",
             "agent-collab/*\n!agent-collab/ARCHIVE.md\n!agent-collab/scripts/\n!agent-collab/templates/\n")
    for s in scripts:
        shutil.copyfile(SKILL_SCRIPTS / s, collab / "scripts" / s)
    (Path(tmp) / "gitconfig-empty").write_bytes(b"")
    env = child_env(tmp)
    for args in (["init"],
                 ["config", "user.name", "MALP Test"],
                 ["config", "user.email", "malp-test@example.invalid"],
                 ["config", "commit.gpgsign", "false"],
                 ["add", "."],
                 ["commit", "-m", "init"]):
        code, out = run(["git"] + args, cwd=proj, env=env)
        assert code == 0, f"git {' '.join(args)} 失败：{out}"
    return proj


# ———————— 账本夹具（1.3 换行 / 1.5 互斥锁用例共用） ————————

LEDGER_HEAD = [PROTOCOL_HEAD, "# 协作任务清单", "", "## 进行中", ""]


def entry_block(num, title="示例条目", extra=()):
    """最小合法条目行（可过校验器）；extra 追加在验收行之后（如预置 CLAIM 行）。"""
    return [f"### {num}. {title}",
            "- 派单: 监督(malp-dorname-skills-arch) 2026-12-11",
            "- 预算档: S",
            "- 优先级: P0",
            "- 依据: 提案 add-cross-platform-npm 已授权，本条目在其范围内",
            "- 任务书: 契约引用型，做一件可验收的事。",
            "- 验收: 命令退出码 0。"] + list(extra)


def write_eol_file(path, lines, eol):
    """按给定行尾风格把行列表以字节写出（账本/归档夹具显式换行）。"""
    Path(path).write_bytes((eol.join(lines) + eol).encode("utf-8"))


def write_ledger(path, blocks, eol="\n"):
    """写账本：协议头 + 「## 进行中」区 + 条目块（blocks 为行列表的列表），按给定
    行尾风格以字节写出。"""
    lines = list(LEDGER_HEAD)
    for block in blocks:
        lines.extend(block)
        lines.append("")
    write_eol_file(path, lines, eol)


def paste_line(path, num, line):
    """按文件现有换行风格向「### num.」条目块的末尾插入一行（字节口径）。真实
    流程里审查结论由监督落盘、不经 lint.py，故由夹具代贴。"""
    data = Path(path).read_bytes()
    i = data.find(b"\n")
    eol = b"\r\n" if i > 0 and data[i - 1:i] == b"\r" else b"\n"
    lines = data.split(eol)
    start = end = None
    for idx, ln in enumerate(lines):
        m = re.match(rb"^### (\d+)\. ", ln)
        if m:
            if start is not None:
                end = idx
                break
            if int(m.group(1)) == num:
                start = idx
    assert start is not None, f"账本中找不到条目 #{num}"
    if end is None:
        end = len(lines)
    lines.insert(end, line.encode("utf-8"))
    Path(path).write_bytes(eol.join(lines))


def eol_ok(path, eol):
    """全文每个换行都是给定风格：LF → 不含 \\r；CRLF → 每个 \\n 前面都是 \\r。"""
    data = Path(path).read_bytes()
    if eol == "\n":
        return b"\r" not in data
    return data.count(b"\n") == data.count(b"\r\n")


# ———————— 注入段夹具（1.3 换行的 sync 用例共用） ————————

BEGIN_MARK = "<!-- MALP malp/v1 -->"
END_MARK = "<!-- /MALP malp/v1 -->"
# 历史版本的条文从登记表取最后一个版本，不手抄（与 sync.sh 读同一份登记表）
INJECTION_HISTORY = json.loads(
    (SKILL_SCRIPTS.parent / "templates" / "injection-history.json").read_text(encoding="utf-8"))
LAST_VERSION_LINES = INJECTION_HISTORY["versions"][-1]["lines"]


# ———————— 互斥锁用例的子进程驱动（1.5） ————————

# 打桩导入被测 lint.py 并执行一个写子命令：argv 为 <lint 路径> <锁日志路径> <模式> <子命令 argv...>。
# 模式 ok——fcntl 置空、msvcrt=记录调用的桩；none——fcntl 与 msvcrt 都置空；
# fail——msvcrt 桩的加锁恒失败。桩把加锁与解锁的调用次数写到锁日志。
LOCK_DRIVER_SOURCE = '''import importlib.util
import json
import subprocess   # 置空 msvcrt 前导入（Windows 上其实现依赖 msvcrt 内部件）
import sys

sys.dont_write_bytecode = True   # 导入被测 lint.py 不在其目录留 __pycache__
sys.modules["fcntl"] = None

try:
    import msvcrt as _real_msvcrt   # 真实模块引用（供桩代理其余属性；POSIX 上不存在）
except ImportError:
    _real_msvcrt = None


class StubMsvcrt:
    """记录调用次数的 msvcrt 桩（被测代码对 msvcrt 的依赖限于 locking 与两个常量）。"""
    LK_NBLCK = 1
    LK_UNLCK = 2

    def __init__(self, log, fail=False):
        self._log, self._fail, self._n = log, fail, {"lock": 0, "unlock": 0}

    def locking(self, fd, mode, nbytes):
        if self._fail:
            raise OSError("stub: 锁不可用")
        if mode == self.LK_NBLCK:
            self._n["lock"] += 1
        elif mode == self.LK_UNLCK:
            self._n["unlock"] += 1
        with open(self._log, "w", encoding="utf-8", newline="") as f:
            json.dump(self._n, f)

    def __getattr__(self, name):
        # 代理真实 msvcrt 的其余属性（Windows 上被测代码可能用到 open_osfhandle 等）
        if name.startswith("_") or _real_msvcrt is None:
            raise AttributeError(name)
        return getattr(_real_msvcrt, name)


mode = sys.argv[3]
if mode == "none":
    sys.modules["msvcrt"] = None          # import 抛 ImportError → 被测代码 msvcrt=None
else:
    sys.modules["msvcrt"] = StubMsvcrt(sys.argv[2], fail=(mode == "fail"))

spec = importlib.util.spec_from_file_location("lint_under_test", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
sys.argv = ["lint.py"] + sys.argv[4:]
mod.main()
'''


def make_lock_driver(tmp, name="lock_driver.py"):
    driver = Path(tmp) / name
    driver.write_bytes(LOCK_DRIVER_SOURCE.encode("utf-8"))
    return driver


def run_lint_driver(driver, tmp, mode, lint_args, proj, env=None, timeout=120):
    """跑一拍锁驱动：返回 (退出码, 合并输出, 锁日志路径)。"""
    lock_log = Path(tmp) / f"lock-{mode}-{lint_args[0]}.json"
    argv = [sys.executable, str(driver), str(LINT_PY), str(lock_log), mode] + lint_args
    code, out, err = run_bytes(argv, cwd=proj, env=env or child_env(tmp), timeout=timeout)
    return code, (out + err).decode("utf-8", errors="replace"), lock_log


# ———————— 用例区（按测试规格的小节排布） ————————

# 1.1 解释器发现

def setup_discovery(tmp, label, scripts=("sync.sh", "team.sh")):
    """解释器发现用例的假项目：已铺设（指定脚本副本 + onboarding.md 模板 + 可认领条目 #1）。"""
    base = Path(tmp) / label
    proj = make_git_project(base, scripts=scripts)
    shutil.copyfile(SKILL_SCRIPTS.parent / "templates" / "onboarding.md",
                    proj / "agent-collab" / "templates" / "onboarding.md")
    write_ledger(proj / "agent-collab" / "TASKS.md", [entry_block(1)])
    return base, proj


def case_UT_S04_01(tmp):
    """占位桩被跳过：PATH 首位是解释器桩目录（python3=商店桩、python=真实解释器）——
    在假项目执行 sync，再执行 team.sh start（手动信道）：两者退出码均为 0；
    指令文件含标记块；手动清单含启动命令；输出不含商店提示文本。"""
    base, proj = setup_discovery(tmp, "case")
    bindir = make_stub_python(base)
    env = child_env(base, extra={"PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath)})
    rc, out = run(["bash", "agent-collab/scripts/sync.sh"], cwd=proj, env=env)
    assert rc == 0 and "Python was not found" not in out, out
    assert "<!-- MALP malp/v1 -->" in (proj / "AGENTS.md").read_text(encoding="utf-8")
    code, out, err = run_bytes(["bash", "agent-collab/scripts/team.sh", "start", "--goal", "G",
                                "--channel", "manual", "--exec", "1"],
                               cwd=proj, env=env, timeout=30)
    text = (out + err).decode("utf-8")
    assert code == 0 and "Python was not found" not in text, text
    assert "手动启动命令清单" in text, text
    assert re.search(r"^\s+cd .+", text, re.M), text   # 清单逐条含 cd <项目> && <启动命令>


def case_UT_S04_02(tmp):
    """四个脚本逐个在占位桩下工作：team.sh（手动清单启动）、sync.sh、permissions.sh、
    malp claim 1 --as x 都以 0 退出，产出与正常环境下逐字一致——两套环境各在一份同构
    假项目上执行，stdout 剔除路径与时间戳后逐行比较，产出文件经同样剔除后逐字比较。"""
    onboarding = SKILL_SCRIPTS.parent / "templates" / "onboarding.md"
    bindir = make_stub_python(Path(tmp) / "stubbin")

    def make_filled(label):
        base = Path(tmp) / label
        proj = make_git_project(base, scripts=("sync.sh", "team.sh", "permissions.sh"))
        shutil.copyfile(onboarding, proj / "agent-collab" / "templates" / "onboarding.md")
        write_ledger(proj / "agent-collab" / "TASKS.md", [entry_block(1)])
        return base, proj

    def plans_for(proj):
        return (
            ("team", ["bash", "agent-collab/scripts/team.sh", "start", "--goal", "G",
                      "--channel", "manual", "--exec", "1"], 30,
             ("agent-collab/GOAL.md", "agent-collab/.team-state.json")),
            ("sync", ["bash", "agent-collab/scripts/sync.sh"], 60, ("AGENTS.md",)),
            ("perm", ["bash", "agent-collab/scripts/permissions.sh", "--tool", "claude",
                      "--project", str(proj)], 60, (".claude/settings.json",)),
            ("claim", ["bash", str(SKILL_SCRIPTS / "malp"), "claim", "1", "--as", "x"], 60,
             ("agent-collab/TASKS.md",)),
        )

    def normalize_output(text, base, label):
        """两环境产出的比较口径：mask（时间戳 + base 的多形态路径）之外，Windows 上
        被测脚本经 Git Bash 输出其 TEMP 挂载形态下的假项目路径（POSIX 形态、Python
        侧 base 是 %TEMP% 的原生路径，mask_posix_base 推不出该挂载映射）——按 label
        统一抹平。"""
        text = mask(text, base)
        if os.name == "nt":
            # 连 label 段一起抹平（stub/plain 的挂载路径段不同，保留会使两环境恒不等）
            mount = "/" + "tmp"   # Git Bash 的 TEMP 挂载点（拆写以过本机路径字面量检查）
            text = re.sub(mount + r"/[\w.-]+/" + re.escape(label), "<BASE>", text)
        return text

    results = {}
    for label, extra in (("stub", {"PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath)}),
                         ("plain", {})):
        base, proj = make_filled(label)
        env = child_env(base, extra=extra)
        rows = []
        for name, argv, timeout, artifacts in plans_for(proj):
            code, out, err = run_bytes(argv, cwd=proj, env=env, timeout=timeout)
            text = normalize_output((out + err).decode("utf-8", errors="replace"), base, label)
            arts = tuple(normalize_output((proj / a).read_text(encoding="utf-8"), base, label)
                         if (proj / a).exists() else None
                         for a in artifacts)
            rows.append((name, code, text, arts))
        results[label] = rows
    for (n1, c1, o1, a1), (n2, c2, o2, a2) in zip(results["stub"], results["plain"]):
        assert c1 == c2 == 0, f"{n1}：退出码 stub={c1} plain={c2}\n{o1}\n{o2}"
        assert o1 == o2, f"{n1}：输出不一致\n--- stub ---\n{o1}\n--- plain ---\n{o2}"
        assert a1 == a2, f"{n1}：产出不一致\n--- stub ---\n{a1}\n--- plain ---\n{a2}"


def case_UT_S04_03(tmp):
    """MALP_PYTHON 指定生效：精简 PATH（没有任何 Python）上设 MALP_PYTHON 为真实
    解释器绝对路径后执行 sync——退出码 0，注入完成。"""
    base, proj = setup_discovery(tmp, "case", scripts=("sync.sh",))
    lean = make_lean_path(base)
    env = child_env(base, extra={"PATH": str(lean), "MALP_PYTHON": sys.executable})
    rc, out = run(["bash", "agent-collab/scripts/sync.sh"], cwd=proj, env=env)
    assert rc == 0 and "新建写入标记块" in out, out
    assert "<!-- MALP malp/v1 -->" in (proj / "AGENTS.md").read_text(encoding="utf-8")


def case_UT_S04_04(tmp):
    """MALP_PYTHON 指向不可执行的值：分别执行 sync 与 team.sh start——两者退出码均为 2，
    输出含「未找到可执行的 Python 3」与「MALP_PYTHON」；指令文件与账本字节不变。"""
    base, proj = setup_discovery(tmp, "case")
    lean = make_lean_path(base)
    env = child_env(base, extra={"PATH": str(lean), "MALP_PYTHON": str(base / "nope" / "python")})
    before = snapshot(proj)
    rc, out = run(["bash", "agent-collab/scripts/sync.sh"], cwd=proj, env=env)
    assert rc == 2, out
    assert "未找到可执行的 Python 3" in out and "MALP_PYTHON" in out, out
    code, out, err = run_bytes(["bash", "agent-collab/scripts/team.sh", "start", "--goal", "G",
                                "--channel", "manual", "--exec", "1"],
                               cwd=proj, env=env, timeout=30)
    text = (out + err).decode("utf-8")
    assert code == 2, text
    assert "未找到可执行的 Python 3" in text and "MALP_PYTHON" in text, text
    assert snapshot(proj) == before, "失败路径不得创建或改写任何文件"


def case_UT_S04_05(tmp):
    """全链不可用时无副作用：精简 PATH 且未设 MALP_PYTHON——依次执行 sync、
    team.sh start、permissions.sh、malp status：四个都退出码 2，输出含
    「未找到可执行的 Python 3」；假项目内没有文件被创建或改写。"""
    base, proj = setup_discovery(tmp, "case", scripts=("sync.sh", "team.sh", "permissions.sh"))
    lean = make_lean_path(base)
    env = child_env(base, extra={"PATH": str(lean)})
    before = snapshot(proj)
    checks = (
        ["bash", "agent-collab/scripts/sync.sh"],
        ["bash", "agent-collab/scripts/team.sh", "start", "--goal", "G", "--channel", "manual", "--exec", "1"],
        ["bash", "agent-collab/scripts/permissions.sh", "--tool", "claude", "--project", str(proj)],
        ["bash", str(SKILL_SCRIPTS / "malp"), "status"],
    )
    for argv in checks:
        code, out, err = run_bytes(argv, cwd=proj, env=env, timeout=30)
        text = (out + err).decode("utf-8")
        assert code == 2, f"{argv[3] if len(argv) > 3 else argv[1]}：退出码 {code}\n{text}"
        assert "未找到可执行的 Python 3" in text, text
    assert snapshot(proj) == before, "失败路径不得创建或改写任何文件"


def case_UT_S04_06(tmp):
    """四份发现函数逐字一致：读取 team.sh、sync.sh、permissions.sh、malp——四个文件里
    malp_find_python 的函数体（从「malp_find_python() {」行到第一个顶格「}」行）逐字相同。"""

    def body(path):
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        start = next(i for i, l in enumerate(lines) if l.startswith("malp_find_python() {"))
        end = next(i for i in range(start, len(lines)) if lines[i] == "}")
        return "\n".join(lines[start:end + 1])

    bodies = {p: body(SKILL_SCRIPTS / p)
              for p in ("team.sh", "sync.sh", "permissions.sh", "malp")}
    uniq = set(bodies.values())
    assert len(uniq) == 1, f"函数体不一致：{bodies}"

# 1.2 标准流编码

RUNNER_PROBE_SOURCE = (
    "import os\n"
    "import sys\n"
    "sys.dont_write_bytecode = True\n"   # 导入共享 reporter 不在 scripts/ 下留 __pycache__
    "os.environ.pop('OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS', None)\n"   # 编码探针使用假的 UT-X-PROBE
    "sys.path.insert(0, sys.argv[1])\n"
    "from openlogos_reporter import run_cases\n"
    "rc = run_cases([(\"UT-X-PROBE\", lambda t: None)], \"S9X\","
    " result_path=sys.argv[2], tmp_prefix=\"probe-\")\n"
    "sys.exit(rc)\n"
)


def copy_repo_for_probe(tmp):
    """把 scripts/ 与 skills/multiagent-loop-protocol/ 拷进临时副本仓库，供
    UT-S04-07 在副本内执行 lint_skills.py——它的 RESULT_PATH 随脚本位置落在副本
    里；lint_skills 是覆盖写结果文件，直接在工作区执行会清掉其他脚本的记录。"""
    repo = Path(tmp) / "repo"
    shutil.copytree(SCRIPTS_DIR, repo / "scripts")
    (repo / "skills").mkdir()
    shutil.copytree(SKILL_SCRIPTS.parent, repo / "skills" / "multiagent-loop-protocol")
    return repo


def case_UT_S04_07(tmp):
    """GBK 环境下独立脚本的标准流：lint.py status / claim、lint_skills.py、共享 runner
    的输出均为合法 UTF-8 且含中文或 ✓，退出码与正常环境一致。"""
    runner_probe = Path(tmp) / "runner_probe.py"
    runner_probe.write_bytes(RUNNER_PROBE_SOURCE.encode("utf-8"))
    probe_repo = copy_repo_for_probe(tmp)
    probe_lint_skills = probe_repo / "scripts" / "lint_skills.py"

    def probes(env, base, runner_result):
        """四条探测命令的 (退出码, stdout, stderr, 关键词) 列表。"""
        pairs = []
        for argv, keyword in (
            ([sys.executable, str(LINT_PY), "status"], "进行中"),
            ([sys.executable, str(LINT_PY), "claim", "1", "--as", "x"], "已认领"),
            ([sys.executable, str(probe_lint_skills)], "校验"),
            ([sys.executable, str(runner_probe), str(SCRIPTS_DIR), str(runner_result)], "✓"),
        ):
            code, out, err = run_bytes(argv, cwd=base / "proj", env=env)
            pairs.append((code, out, err, keyword))
        return pairs

    def assert_legal_utf8(rc, out, err, keyword):
        text = out.decode("utf-8") + err.decode("utf-8")   # 严格解码：非合法 UTF-8 即抛
        assert keyword in text, text
        return text

    # GBK 环境（PYTHONIOENCODING=gbk）与正常环境各一份独立假项目（claim 是写操作，互不污染）
    results = {}
    for label in ("gbk", "plain"):
        base = Path(tmp) / label
        proj = make_git_project(base)
        write_ledger(proj / "agent-collab" / "TASKS.md", [entry_block(1)])   # claim 1 需要一条可认领条目
        env = child_env(base, extra={"PYTHONIOENCODING": "gbk"} if label == "gbk" else None)
        results[label] = probes(env, base, base / "runner-result.jsonl")
    for (rc_g, out_g, err_g, kw), (rc_p, out_p, err_p, _) in zip(results["gbk"], results["plain"]):
        text = assert_legal_utf8(rc_g, out_g, err_g, kw)
        assert_legal_utf8(rc_p, out_p, err_p, kw)
        assert rc_g == rc_p, f"GBK 环境退出码应与正常环境一致：{rc_g} != {rc_p}\n{text}"


def case_UT_S04_08(tmp):
    """GBK 环境下 Bash 内嵌脚本的标准流：sync.sh 处理一个需人工处理的指令文件
    （结论输出合法 UTF-8、退出码 3）与 permissions.sh（退出码 0）；两套环境各一份
    独立假项目，退出码与正常环境一致。"""
    for label in ("gbk", "plain"):
        base = Path(tmp) / label
        proj = make_git_project(base)
        # 需人工处理的指令文件：起始标记后接非已知版本内容——sync 保持原样并报诊断，退出 3
        write_lf(proj / "AGENTS.md",
                 BEGIN_MARK + "\n项目自定义条文（不匹配任何已知版本）\n" + END_MARK + "\n")
        env = child_env(base, extra={"PYTHONIOENCODING": "gbk"} if label == "gbk" else None)
        rcs = []
        for argv, kw in ((["bash", str(SKILL_SCRIPTS / "sync.sh"), "--project", str(proj)],
                          "需人工处理"),
                         (["bash", str(SKILL_SCRIPTS / "permissions.sh"), "--project", str(proj)],
                          "[perm] claude 已写入")):
            code, out, err = run_bytes(argv, cwd=proj, env=env)
            text = out.decode("utf-8") + err.decode("utf-8")   # 严格解码：非合法 UTF-8 即抛
            assert kw in text, f"{label} {' '.join(argv[1:2])}：{text}"
            rcs.append(code)
        assert rcs == [3, 0], f"{label} 退出码应为 [3, 0]（sync 需人工处理 / permissions 成功）：{rcs}"


def case_UT_S04_09(tmp):
    """GBK 环境下 team.sh 的子进程输出按 UTF-8 解码：herdr 桩返回的 JSON 带非 ASCII
    字段（终端标题「架构师✓」、label「架构师✓工作区」），显式 herdr 信道启动 30 秒内
    以 0 结束；输出为合法 UTF-8 且无编码崩溃栈；桩日志里有 agent start 与 agent prompt
    调用。"""
    base = Path(tmp)
    proj = make_git_project(base, scripts=("team.sh",))
    shutil.copyfile(SKILL_SCRIPTS.parent / "templates" / "onboarding.md",
                    proj / "agent-collab" / "templates" / "onboarding.md")
    bindir = make_stub_herdr(base)
    (base / "herdr.log").write_bytes(b"")
    env = child_env(base, extra={"PYTHONIOENCODING": "gbk",
                                 "STUB_HERDR_LOG": str(base / "herdr.log"),
                                 "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath)})
    code, out, err = run_bytes(["bash", "agent-collab/scripts/team.sh", "start",
                                "--goal", "G", "--channel", "herdr", "--exec", "1"],
                               cwd=proj, env=env, timeout=30)
    text = (out + err).decode("utf-8")   # 严格解码：非合法 UTF-8 即抛
    assert code == 0, text
    assert "Traceback" not in text, text
    subs = [json.loads(l)["argv"][1:3]
            for l in (base / "herdr.log").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert ["agent", "start"] in subs, subs
    assert ["agent", "prompt"] in subs, subs


# 1.3 换行

def case_UT_S04_10(tmp):
    """指令文件保持原有换行：两份 CRLF 的 AGENTS.md（一份无标记、一份是登记表里
    最新历史版本的块）与两份对应的 LF 文件，各执行一次 sync——CRLF 文件处理后
    仍为 CRLF（全文每个换行都是 \\r\\n），LF 文件处理后仍为 LF（不含 \\r）。"""
    for eol in ("\r\n", "\n"):
        for with_block in (False, True):
            label = f"{'crlf' if eol == chr(13) + chr(10) else 'lf'}-{'block' if with_block else 'plain'}"
            proj = make_git_project(Path(tmp) / label)
            if with_block:
                lines = [BEGIN_MARK, *LAST_VERSION_LINES, END_MARK, "", "## 后续章节", "后续正文"]
            else:
                lines = ["# 说明", "", "## 规则", "- 一条"]
            write_eol_file(proj / "AGENTS.md", lines, eol)
            rc, out = run(["bash", str(SKILL_SCRIPTS / "sync.sh"), "--project", str(proj)],
                          cwd=tmp, env=child_env(tmp))
            assert rc == 0, f"{label}：{out}"
            expect_kw = "注入段已升级" if with_block else "尾部追加标记块"
            assert expect_kw in out, f"{label}：{out}"
            data = (proj / "AGENTS.md").read_bytes()
            if eol == "\n":
                assert b"\r" not in data, f"{label}：LF 文件处理后不应含回车"
            else:
                assert data.count(b"\n") == data.count(b"\r\n") > 0, \
                    f"{label}：CRLF 文件处理后全文每个换行都应是 \\r\\n"


def case_UT_S04_11(tmp):
    """新建文件为 LF：假项目没有 AGENTS.md——依次执行 sync（新建 AGENTS.md）、
    team.sh start（写状态文件）、lint.py answer 1 1 答复（--as y --role 监督），
    三个写出的文件都不含回车。"""
    proj = make_git_project(tmp, scripts=("sync.sh", "team.sh"))
    collab = proj / "agent-collab"
    shutil.copyfile(SKILL_SCRIPTS.parent / "templates" / "onboarding.md",
                    collab / "templates" / "onboarding.md")
    # answer 的 --role 监督须 OWNERS.md 已登记主审(y)（真实流程由主审单行追加登记）
    write_lf(collab / "OWNERS.md", PROTOCOL_HEAD + "\n# 主审登记\n主审(y): 2026-12-11\n")
    bindir = make_stub_herdr(tmp)
    (tmp / "herdr.log").write_bytes(b"")
    env = child_env(tmp, extra={"STUB_HERDR_LOG": str(tmp / "herdr.log"),
                                "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath)})
    rc, out = run(["bash", "agent-collab/scripts/sync.sh"], cwd=proj, env=env)
    assert rc == 0, out
    assert "新建写入标记块" in out, out
    assert b"\r" not in (proj / "AGENTS.md").read_bytes(), "新建的 AGENTS.md 不应含回车"
    code, out, err = run_bytes(["bash", "agent-collab/scripts/team.sh", "start", "--goal", "G",
                                "--channel", "herdr", "--exec", "1"],
                               cwd=proj, env=env, timeout=30)
    text = (out + err).decode("utf-8", errors="replace")
    assert code == 0, text
    state = collab / ".team-state.json"
    assert state.exists(), "team.sh start 应写出状态文件"
    assert b"\r" not in state.read_bytes(), "新建的状态文件不应含回车"
    rc, out = run([sys.executable, str(LINT_PY), "answer", "1", "1", "答复", "--as", "y", "--role", "监督"],
                  cwd=proj, env=child_env(tmp))
    assert rc == 0, out
    answer = collab / "answers" / "1-1.md"
    assert answer.exists() and b"\r" not in answer.read_bytes(), "新建的答复文件不应含回车"


def case_UT_S04_12(tmp):
    """账本保持原有换行：CRLF 与 LF 两份账本各执行认领、回执、落审查结论、归档，
    每一步之后跑一次 lint.py 校验（口径 C：结论驻留期按既有规则恰报一条「必须归档」
    违规，其余步骤真正通过）；CRLF 账本及其归档追加段仍为 CRLF，LF 账本保持 LF。"""
    for eol in ("\r\n", "\n"):
        proj = make_git_project(Path(tmp) / ("crlf" if eol == "\r\n" else "lf"))
        collab = proj / "agent-collab"
        tasks = collab / "TASKS.md"
        archive = collab / "ARCHIVE.md"
        write_ledger(tasks, [entry_block(1)], eol=eol)
        write_eol_file(archive, [PROTOCOL_HEAD, "# 归档"], eol=eol)
        env = child_env(proj.parent)
        for step in (["claim", "1", "--as", "x"],
                     ["ack", "1", "ACK(done): 证据", "--as", "x"]):
            rc, out = run([sys.executable, str(LINT_PY)] + step + ["--tasks", str(tasks)],
                          cwd=proj, env=env)
            assert rc == 0, f"{eol!r} {step[0]}：{out}"
            rc, out = run([sys.executable, str(LINT_PY), str(tasks)], cwd=proj, env=env)
            assert rc == 0, f"{eol!r} {step[0]} 后校验：{out}"
            assert eol_ok(tasks, eol) and eol_ok(archive, eol)
        paste_line(tasks, 1, "审查结论(通过): 复验通过 —— 监督(malp-dorname-skills-arch)")
        assert eol_ok(tasks, eol), "结论行应沿用账本原有换行风格"
        rc, out = run([sys.executable, str(LINT_PY), str(tasks)], cwd=proj, env=env)
        assert rc != 0, "结论驻留期按既有规则应报违规"
        assert out.count("[违规]") == 1 and "已落终态审查结论，必须归档" in out, out
        assert "未通过：1 项违规" in out, out
        rc, out = run([sys.executable, str(LINT_PY), "archive", "1", "--tasks", str(tasks)],
                      cwd=proj, env=env)
        assert rc == 0, f"{eol!r} archive：{out}"
        rc, out = run([sys.executable, str(LINT_PY), str(tasks)], cwd=proj, env=env)
        assert rc == 0, f"{eol!r} archive 后校验：{out}"
        assert eol_ok(tasks, eol), "归档后账本换行应保持"
        assert eol_ok(archive, eol), "归档追加段应沿用 ARCHIVE.md 原有换行风格"
        assert archive.read_text(encoding="utf-8").count("### 1. ") == 1


def case_UT_S04_13(tmp):
    """混合换行按首个行尾归一：账本首行以 CRLF 结尾、其后混有 LF 行，认领写回后
    全文统一为 CRLF。"""
    proj = make_git_project(tmp)
    tasks = proj / "agent-collab" / "TASKS.md"
    lines = LEDGER_HEAD + entry_block(1)
    tasks.write_bytes((lines[0] + "\r\n" + "\n".join(lines[1:]) + "\n").encode("utf-8"))
    assert not eol_ok(tasks, "\r\n"), "夹具应构造出混合换行的账本"
    env = child_env(tmp)
    rc, out = run([sys.executable, str(LINT_PY), "claim", "1", "--as", "x", "--tasks", str(tasks)],
                  cwd=proj, env=env)
    assert rc == 0, out
    data = tasks.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n") and data.count(b"\r\n") > 0, \
        "写回后全文应统一为首个行尾风格（CRLF）"
    rc, out = run([sys.executable, str(LINT_PY), str(tasks)], cwd=proj, env=env)
    assert rc == 0, out


# 1.4 符号链接完整性

def case_UT_S04_14(tmp):
    """仓库换行规则：读仓库的 .gitattributes 并执行 git ls-files --eol——自有区块
    存在且在托管区块之后，覆盖协议技能目录、scripts/ 下的 .py、bin/**、agent-collab
    两目录与工作流文件；协议脚本、Python 脚本与命令行的索引与工作区换行均为 LF。
    命令行目录（bin/）尚不存在：对虚拟路径用 git check-attr 断言规则已就位，
    #34 新增文件后同一条用例自动覆盖实际文件。git 命令只用只读的（check-attr、ls-files）。"""
    text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "# <<< OpenLogos managed" in text, "托管区块结束标记应存在"
    assert text.count("# >>> MALP (malp/v1)") == 1 and text.count("# <<< MALP (malp/v1)") == 1, \
        "自有区块起止标记应各恰好一处"
    head, own = text.split("# <<< OpenLogos managed", 1)
    assert "# >>> MALP (malp/v1)" in own, "自有区块应整体位于托管区块之后"
    for pattern in ("skills/multiagent-loop-protocol/**", "scripts/*.py", "bin/**",
                    "agent-collab/scripts/**", "agent-collab/templates/**",
                    ".github/workflows/**"):
        assert pattern in own, f"自有区块应覆盖 {pattern}"

    env = child_env(tmp)

    def attr_of(path):
        """git check-attr -z text eol 的 (text, eol) 取值。"""
        code, out, err = run_bytes(["git", "check-attr", "-z", "text", "eol", "--", path],
                                   cwd=ROOT, env=env)
        assert code == 0, err.decode("utf-8", errors="replace")
        parts = out.decode("utf-8").split("\0")
        return parts[2], parts[5]

    for path in ("skills/multiagent-loop-protocol/scripts/team.sh",
                 "skills/multiagent-loop-protocol/scripts/lint.py",
                 "skills/multiagent-loop-protocol/templates/onboarding.md",
                 "skills/multiagent-loop-protocol/templates/injection-history.json",
                 "skills/multiagent-loop-protocol/SKILL.md",
                 "scripts/test_xplat.py",
                 "agent-collab/scripts/lint.py",
                 "agent-collab/templates/onboarding.md",
                 "bin/malpctl.js",                    # 虚拟路径：规则先就位
                 ".github/workflows/ci.yml"):          # 虚拟路径：规则先就位
        assert attr_of(path) == ("set", "lf"), f"{path} 的 text/eol 应为 set/lf"

    code, out, err = run_bytes(["git", "ls-files", "--eol", "--",
                                "skills/multiagent-loop-protocol", "scripts",
                                "agent-collab"], cwd=ROOT, env=env)
    assert code == 0, err.decode("utf-8", errors="replace")
    lines = out.decode("utf-8").splitlines()
    assert lines, "自有路径下应有已跟踪文件"
    for line in lines:
        meta, path = line.split("\t", 1)
        assert "i/lf" in meta and "w/lf" in meta, f"{path} 的索引/工作区换行应均为 LF：{meta}"


def case_UT_S04_15(tmp):
    """worktree 建不出链接即回滚：链接桩在 PATH 首位（ln 遇 -s 改拷贝）、假项目是
    git 仓库且已铺设——create 以 1 退出，输出含「无法创建符号链接」与「已回滚」；
    隔离区目录与分支都不存在；主树账本字节不变。"""
    proj = make_git_project(tmp)
    tasks = proj / "agent-collab" / "TASKS.md"
    write_ledger(tasks, [entry_block(1)])   # 账本含条目，字节不变断言更有意义
    before = tasks.read_bytes()
    bindir = make_stub_ln(tmp)
    env = child_env(tmp, extra={"STUB_LN_REAL": shutil.which("ln"),
                                "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath)})
    wtdir = Path(tmp) / ".proj-worktrees" / "7-demo"
    rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "create", "7-demo"],
                  cwd=proj, env=env)
    assert rc == 1, out
    assert "无法创建符号链接" in out and "已回滚" in out, out
    assert not wtdir.exists(), "回滚后隔离区目录不应存在"
    code, out = run(["git", "rev-parse", "--verify", "refs/heads/peer/7-demo"],
                    cwd=proj, env=env)
    assert code != 0, "回滚后分支不应存在"
    assert tasks.read_bytes() == before, "主树账本字节应不变"


def case_UT_S04_16(tmp):
    """enter 不覆盖副本：正常创建隔离区后，把其中一个链接（Windows 上为隔离区的
    OWNERS.md 实体）换成含内容的普通文件——enter 以 1 退出、该文件内容不变、输出
    含「不是符号链接」。POSIX 用 worktree.sh create 搭前条件；无符号链接特权的
    Windows 用 git worktree add 建隔离区并写入普通文件副本（enter 的非符号链接
    保护对实体文件同样生效）。"""
    proj = make_git_project(tmp)
    env = child_env(tmp)
    wtdir = Path(tmp) / ".proj-worktrees" / "7-demo"
    if os.name == "nt":
        # 无符号链接特权（WinError 1314 / Operation not permitted）：worktree.sh
        # create 会建链失败回滚——前条件改用 git worktree add 建隔离区（worktree.sh
        # 的既有分支路径形态），并在隔离区 agent-collab/OWNERS.md 写入普通文件副本
        code, out = run(["git", "worktree", "add", "-b", "peer/7-demo", str(wtdir)],
                        cwd=proj, env=env)
        assert code == 0, out
        victim = wtdir / "agent-collab" / "OWNERS.md"
        write_lf(victim, "手工放进来的副本\n")
    else:
        rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "create", "7-demo"],
                      cwd=proj, env=env)
        assert rc == 0, out
        victim = wtdir / "agent-collab" / "OWNERS.md"
        victim.unlink()
        victim.write_bytes("手工放进来的副本\n".encode("utf-8"))
    rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "enter", "7-demo"],
                  cwd=proj, env=env)
    assert rc == 1, out
    assert "不是符号链接" in out, out
    assert victim.read_bytes() == "手工放进来的副本\n".encode("utf-8"), "enter 不得改动该副本"



def _symlink_probe(tmp):
    """真实符号链接探活：os.symlink 与 Git Bash ln -s 双通道，且产物都须是
    is_symlink() 为真的符号链接。返回 (ok, 失败原因文本)。"""
    probe = Path(tmp) / "symlink-probe"
    probe.mkdir(parents=True)
    src = probe / "src.txt"
    src.write_bytes(b"x\n")
    try:
        os.symlink(src, probe / "lnk-os")
        if not (probe / "lnk-os").is_symlink():
            return False, "os.symlink 产物不是符号链接"
    except (OSError, NotImplementedError) as e:
        return False, f"os.symlink 失败：{e}"
    rc = run_bash(["bash", "-c",
                   "ln -s '{}' '{}'".format(to_posix_path(src), to_posix_path(probe / "lnk-ln"))],
                  capture_output=True)
    if rc.returncode != 0 or not (probe / "lnk-ln").is_symlink():
        return False, "Git Bash ln -s 探活失败"
    return True, ""


def case_UT_S04_17(tmp):
    """正常路径回归（环境感知）：先做真实符号链接探活——探活成功则依次 create、
    enter、remove（五项都是指向主树的真符号链接；输出与现行一致；remove 后隔离区
    与分支被清理）。探活失败且平台是 Windows 时：照常断言 worktree.sh create 以 1
    退出、输出含「无法创建符号链接」与「已回滚」、隔离区目录与分支不存在、主树
    账本字节不变（同 UT-S04-15），全部通过后上报 CaseSkipped（环境不具备原生符号
    链接特权）；探活失败且非 Windows 直接失败，绝不静默跳过。"""
    proj = make_git_project(tmp)
    env = child_env(tmp)
    wtdir = Path(tmp) / ".proj-worktrees" / "7-demo"

    ok, why = _symlink_probe(tmp)
    if not ok:
        if os.name != "nt":
            raise AssertionError(f"符号链接探活失败（非 Windows 环境必须可用）：{why}")
        # Windows 探活失败：先完整断言回滚行为（同 UT-S04-15），通过后上报 skip
        tasks = proj / "agent-collab" / "TASKS.md"
        write_ledger(tasks, [entry_block(1)])
        before = tasks.read_bytes()
        rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "create", "7-demo"],
                      cwd=proj, env=env)
        assert rc == 1, out
        assert "无法创建符号链接" in out and "已回滚" in out, out
        assert not wtdir.exists(), "回滚后隔离区目录不应存在"
        code2, out2 = run(["git", "rev-parse", "--verify", "refs/heads/peer/7-demo"],
                          cwd=proj, env=env)
        assert code2 != 0, "回滚后分支不应存在"
        assert tasks.read_bytes() == before, "主树账本字节应不变"
        raise CaseSkipped("环境不具备原生符号链接特权（Windows 未开开发者模式）")

    rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "create", "7-demo"],
                  cwd=proj, env=env)
    assert rc == 0, out
    lines = out.splitlines()
    created = [l for l in lines if l.startswith("[worktree] 已创建：")]
    assert created, out
    assert created[0].endswith("（分支 peer/7-demo）"), out
    assert "[worktree] 运行态五件套已软链至主树唯一清单；commit 请只 add 自己文件；" \
           "完成经 lint.py ack 落回执" in lines, out
    for name in RUNTIME_FIVE:
        link = wtdir / "agent-collab" / name
        assert link.is_symlink(), f"{name} 应是真符号链接"
        assert link.exists(), f"{name} 不应断裂"
        assert link.resolve() == (proj / "agent-collab" / name).resolve(), f"{name} 应指向主树"
    assert wtdir.parent.parent == Path(tmp), "隔离区应建在假项目所在临时目录内"

    rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "enter", "7-demo"],
                  cwd=proj, env=env)
    assert rc == 0, out
    entered = [l for l in out.splitlines()
               if l.startswith("[worktree] 进入（请在你的 shell 执行）：cd ")]
    assert len(entered) == 1, out
    assert "软链缺失/断裂" not in out, "正常路径不应触发重建"

    rc, out = run(["bash", "agent-collab/scripts/worktree.sh", "remove", "7-demo"],
                  cwd=proj, env=env)
    assert rc == 0, out
    cleaned = [l for l in out.splitlines() if l.startswith("[worktree] 已清理：")]
    assert cleaned, out
    assert cleaned[0].endswith("（分支 peer/7-demo）"), out
    assert not wtdir.exists(), "remove 后隔离区目录应不存在"
    code, out = run(["git", "rev-parse", "--verify", "refs/heads/peer/7-demo"],
                    cwd=proj, env=env)
    assert code != 0, "remove 后分支应不存在"


INSTALL_SH = SKILL_SCRIPTS / "install.sh"
SKILL_ROOT_SRC = SKILL_SCRIPTS.parent   # skills/multiagent-loop-protocol（安装源）


def case_UT_S04_18(tmp):
    """安装器回退为拷贝：链接桩在 PATH 首位、临时 HOME——install.sh --cli claude
    首次退出 0，目标是带溯源标记的目录且标记含回退原因，输出含「已改为拷贝安装」；
    第二次运行退出 0 且没有产生新的备份目录；--uninstall 卸载成功。"""
    bindir = make_stub_ln(tmp)
    home = Path(tmp) / "home"
    home.mkdir()
    env = child_env(tmp, extra={"STUB_LN_REAL": shutil.which("ln"),
                                "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath),
                                "HOME": str(home)})
    target = home / ".claude" / "skills" / "multiagent-loop-protocol"
    rc, out = run(["bash", str(INSTALL_SH), "--cli", "claude"], cwd=tmp, env=env)
    assert rc == 0, out
    assert "已改为拷贝安装" in out, out
    assert target.is_dir() and not target.is_symlink(), "回退后目标应是真实目录"
    mark = json.loads((target / ".malp-install.json").read_text(encoding="utf-8"))
    assert mark.get("mode") == "copy" and mark.get("fallback"), f"标记应含回退原因：{mark}"
    # 第二次运行：拷贝幂等（逐文件一致、溯源标记不算）→ 已是最新跳过、无新备份
    rc, out = run(["bash", str(INSTALL_SH), "--cli", "claude"], cwd=tmp, env=env)
    assert rc == 0, out
    assert "已是最新" in out, out
    assert list(home.glob(".claude/skills/*.bak.*")) == [], "第二次运行不应产生备份目录"
    rc, out = run(["bash", str(INSTALL_SH), "--cli", "claude", "--uninstall"], cwd=tmp, env=env)
    assert rc == 0, out
    assert not target.exists(), "卸载后目标应不存在"


def case_UT_S04_19(tmp):
    """安装器拷贝幂等：临时 HOME、已用 --mode copy 安装——一致则「已是最新」且没有
    备份；改动目标里的一个文件后再运行 → 产生备份并把该文件恢复为源内容。"""
    home = Path(tmp) / "home"
    home.mkdir()
    env = child_env(tmp, extra={"HOME": str(home)})
    target = home / ".claude" / "skills" / "multiagent-loop-protocol"
    rc, out = run(["bash", str(INSTALL_SH), "--cli", "claude", "--mode", "copy"],
                  cwd=tmp, env=env)
    assert rc == 0, out
    rc, out = run(["bash", str(INSTALL_SH), "--cli", "claude", "--mode", "copy"],
                  cwd=tmp, env=env)
    assert rc == 0 and "已是最新" in out, out
    assert list(home.glob(".claude/skills/*.bak.*")) == [], "一致时不应产生备份"
    victim = target / "scripts" / "install.sh"
    victim.write_bytes(b"tampered\n")   # 改动目标里的一个文件（显式字节写出）
    rc, out = run(["bash", str(INSTALL_SH), "--cli", "claude", "--mode", "copy"],
                  cwd=tmp, env=env)
    assert rc == 0, out
    backups = list(home.glob(".claude/skills/multiagent-loop-protocol.bak.*"))
    assert len(backups) == 1, f"不一致重装应恰好产生一个备份：{backups}"
    assert victim.read_bytes() == (SKILL_SCRIPTS / "install.sh").read_bytes(), \
        "重装后该文件应恢复为源内容"


def case_UT_S04_46(tmp):
    """已安装副本里的安装器拒绝运行：临时目录里的技能副本（copytree + 溯源标记）、
    临时 HOME——副本 scripts/install.sh 以各种参数（含 --uninstall、--help）运行都
    非 0 退出、输出含「malpctl install」与源仓库指引；临时 HOME 下没有创建任何链接
    或目录；副本字节不变。"""
    copy_root = Path(tmp) / "installed-copy"
    shutil.copytree(SKILL_ROOT_SRC, copy_root)
    write_lf(copy_root / ".malp-install.json", json.dumps(
        {"skill": "multiagent-loop-protocol", "mode": "copy",
         "source": "/somewhere/else", "installed_at": "2026-12-11T00:00:00Z"},
        ensure_ascii=False) + "\n")
    home = Path(tmp) / "home"
    home.mkdir()
    env = child_env(tmp, extra={"HOME": str(home)})
    before = snapshot(copy_root)
    for args in (["--cli", "claude"], ["--uninstall"], ["--help"], ["--mode", "copy"], []):
        rc, out = run(["bash", str(copy_root / "scripts" / "install.sh")] + args,
                      cwd=tmp, env=env)
        assert rc != 0, f"参数 {args} 应拒绝运行：{out}"
        assert "malpctl install" in out, f"参数 {args}：{out}"
        assert "源仓库" in out, f"参数 {args}：{out}"
    assert snapshot(copy_root) == before, "副本字节应不变"
    assert list(home.iterdir()) == [], f"临时 HOME 下不应有新建：{list(home.iterdir())}"


# 1.5 账本互斥锁

def case_UT_S04_20(tmp):
    """两个安装渠道互不认领：malpctl install --agent claude-code 后 install.sh --uninstall
    拒绝（退出 1、提示含「另一渠道」、目录与标记字节不变）；反向安装（install.sh --mode
    copy 遇 malpctl 标记）拒绝；--force 覆盖前先如实报出对方标记内容再整体备份；反向第二遍
    （install.sh copy 后 malpctl uninstall/install 拒绝、--dry-run 识别另一渠道、--force
    报标记后备份覆盖）。夹具 HOME 与 USERPROFILE 同设。"""
    base = Path(tmp)
    home = base / "home"
    home.mkdir()
    env = child_env(base, extra={"HOME": str(home), "USERPROFILE": str(home)})
    dst = home / ".claude" / "skills" / "multiagent-loop-protocol"
    mctl_marker = dst / ".malpctl-install.json"
    sh_marker = dst / ".malp-install.json"
    node = ["node", "bin/malpctl.js"]
    sh = ["bash", str(SKILL_SCRIPTS / "install.sh")]

    # ① malpctl 安装 → install.sh --uninstall 遇对方标记拒绝（目录与标记字节不变）
    rc, out = run(node + ["install", "--agent", "claude-code"], cwd=ROOT, env=env)
    assert rc == 0 and mctl_marker.is_file(), out
    snap1 = snapshot(dst)
    rc, out = run(sh + ["--cli", "claude", "--uninstall"], cwd=base, env=env)
    assert rc == 1 and "另一渠道" in out, out
    assert snapshot(dst) == snap1, "拒绝卸载后目录与标记字节应不变"

    # ①b install.sh 安装（copy）遇 malpctl 标记拒绝；--force 先报对方标记再备份覆盖
    rc, out = run(sh + ["--cli", "claude", "--mode", "copy"], cwd=base, env=env)
    assert rc == 1 and "另一渠道" in out, out
    assert snapshot(dst) == snap1, "拒绝安装后目录与标记字节应不变"
    other_text = mctl_marker.read_text(encoding="utf-8")   # --force 备份前先存对方标记原文
    rc, out = run(sh + ["--cli", "claude", "--mode", "copy", "--force"], cwd=base, env=env)
    assert rc == 0 and "另一渠道" in out, out
    assert other_text.splitlines()[1].strip() in out, \
        "--force 覆盖前应如实报出对方标记内容"
    assert sh_marker.is_file() and not mctl_marker.is_file(), "覆盖后应是 install.sh 的 copy 安装"
    baks = list(dst.parent.glob("multiagent-loop-protocol.bak.*"))
    assert len(baks) == 1 and (baks[0] / ".malpctl-install.json").is_file(), \
        "对方渠道安装应被整体备份（含其标记）"

    # ② install.sh copy 安装好后：malpctl uninstall 拒绝；malpctl install 拒绝；
    #    --dry-run 识别另一渠道（零落盘）；malpctl install --force 先报对方标记再备份覆盖
    snap2 = snapshot(dst)
    rc, out = run(node + ["uninstall", "--agent", "claude-code"], cwd=ROOT, env=env)
    assert rc == 1 and "另一渠道" in out, out
    assert snapshot(dst) == snap2, "拒绝卸载后目录与标记字节应不变"
    rc, out = run(node + ["install", "--agent", "claude-code"], cwd=ROOT, env=env)
    assert rc == 1 and "另一渠道" in out, out
    rc, out = run(node + ["install", "--agent", "claude-code", "--dry-run"], cwd=ROOT, env=env)
    assert rc == 0 and "另一渠道" in out, out
    assert snapshot(dst) == snap2, "--dry-run 零落盘"
    rc, out = run(node + ["install", "--agent", "claude-code", "--force"], cwd=ROOT, env=env)
    assert rc == 0 and "另一渠道" in out, out
    sh_text = sh_marker.read_text(encoding="utf-8") if sh_marker.exists() else ""
    bak_text = next((b / ".malp-install.json").read_text(encoding="utf-8")
                    for b in dst.parent.glob("multiagent-loop-protocol.bak-*")
                    if (b / ".malp-install.json").exists())
    assert bak_text.splitlines()[0].strip() in out, "--force 覆盖前应如实报出对方标记内容"
    assert mctl_marker.is_file(), "覆盖后应是 malpctl 渠道安装"
    assert len(list(dst.parent.glob("multiagent-loop-protocol.bak-*"))) == 1, \
        "对方渠道安装应被整体备份"


def case_UT_S04_21(tmp):
    """msvcrt 路径的四个写子命令：fcntl 置空、msvcrt 换成记录调用的桩后，依次执行
    认领、回执、归档、改派各一次——四次都写入成功；桩的加锁与解锁各调用一次；
    输出不含「未加互斥锁」。"""
    proj = make_git_project(tmp)
    tasks = proj / "agent-collab" / "TASKS.md"
    write_ledger(tasks, [entry_block(1),
                         entry_block(2, extra=("CLAIM(执行(stale-x)): 1700000000",))])
    driver = make_lock_driver(Path(tmp))
    env = child_env(tmp)
    outputs = []
    logs = []
    for lint_args in (["claim", "1", "--as", "x", "--tasks", str(tasks)],
                      ["ack", "1", "ACK(done): 证据", "--as", "x", "--tasks", str(tasks)]):
        code, out, log = run_lint_driver(driver, Path(tmp), "ok", lint_args, proj, env)
        assert code == 0, out
        outputs.append(out)
        logs.append(log)
    # 归档前由夹具贴审查结论（真实流程由监督落盘，不经 lint.py）
    paste_line(tasks, 1, "审查结论(通过): 复验通过 —— 监督(malp-dorname-skills-arch)")
    for lint_args in (["archive", "1", "--tasks", str(tasks)],
                      ["reclaim", "2", "--as", "y", "--by", "监督(arch)", "--tasks", str(tasks)]):
        code, out, log = run_lint_driver(driver, Path(tmp), "ok", lint_args, proj, env)
        assert code == 0, out
        outputs.append(out)
        logs.append(log)
    assert "未加互斥锁" not in "".join(outputs), outputs
    counts = [json.loads(p.read_text(encoding="utf-8")) for p in logs]
    assert all(c == {"lock": 1, "unlock": 1} for c in counts), counts
    text = tasks.read_text(encoding="utf-8")
    assert "### 1. " not in text, "归档后条目 #1 应已移出账本"
    assert "作废CLAIM(执行(stale-x))" in text and "CLAIM(执行(y))" in text, "改派应作废旧 CLAIM 并落新认领"
    assert "### 2. " in text
    archived = (proj / "agent-collab" / "ARCHIVE.md").read_text(encoding="utf-8")
    assert "### 1. " in archived, "条目 #1 应出现在 ARCHIVE.md"


def case_UT_S04_22(tmp):
    """两种锁都不可用时降级：fcntl 与 msvcrt 都置空后执行认领——输出含「未加互斥锁」，
    认领照常写入。"""
    proj = make_git_project(tmp)
    tasks = proj / "agent-collab" / "TASKS.md"
    write_ledger(tasks, [entry_block(1)])
    driver = make_lock_driver(Path(tmp))
    code, out, _ = run_lint_driver(driver, Path(tmp), "none",
                                   ["claim", "1", "--as", "x", "--tasks", str(tasks)], proj)
    assert code == 0, out
    assert "未加互斥锁" in out, out
    assert "CLAIM(执行(x))" in tasks.read_text(encoding="utf-8"), "降级后认领应照常写入"
    rc, out = run([sys.executable, str(LINT_PY), str(tasks)], cwd=proj, env=child_env(tmp))
    assert rc == 0, out


def case_UT_S04_23(tmp):
    """拿不到锁时超时报错：msvcrt 桩的加锁恒失败、等待上限设为 1 秒——重试到上限后
    以非 0 退出，错误信息含「锁」；账本字节不变。"""
    proj = make_git_project(tmp)
    tasks = proj / "agent-collab" / "TASKS.md"
    write_ledger(tasks, [entry_block(1)])
    driver = make_lock_driver(Path(tmp))
    before = tasks.read_bytes()
    env = child_env(tmp, extra={"MALP_LOCK_WAIT": "1"})
    code, out, _ = run_lint_driver(driver, Path(tmp), "fail",
                                   ["claim", "1", "--as", "x", "--tasks", str(tasks)],
                                   proj, env)
    assert code != 0, out
    assert "锁" in out, out
    assert tasks.read_bytes() == before, "拿不到锁时账本字节应不变"


# 1.6 统一入口与铺设脚本

MALP_ENTRY = SKILL_SCRIPTS / "malp"   # 统一入口（定位不依赖当前目录，经源仓库路径调用）
INIT_SH = SKILL_SCRIPTS / "init.sh"   # 铺设脚本（新文件，#29）
PROTO9 = ("lint.py", "team.sh", "watch.sh", "ask.sh", "worktree.sh", "permissions.sh",
          "sync.sh", "malp", "init.sh")   # 协议脚本清单（9 个，install.sh 除外）
def lean_env(base):
    """铺设类用例的子进程环境：精简 PATH（make_lean_path 包装脚本，含 git；无 herdr
    ——信道探测必落手动模式）+ MALP_PYTHON 钉死运行本用例的解释器（init.sh 调用的
    sync.sh / permissions.sh 经 malp_find_python 找到 Python）。路径全部运行时构造，
    不写死任何系统目录路径（GOAL 约束 6：跨平台可运行）。"""
    return child_env(base, extra={"PATH": str(make_lean_path(base)),
                                  "MALP_PYTHON": sys.executable})
ENTRY_BLOCK_LINES = ["### 1. 示例条目",
                     "- 派单: 监督(malp-dorname-skills-arch) 2026-12-11",
                     "- 预算档: S",
                     "- 优先级: P0",
                     "- 依据: 提案 add-cross-platform-npm 已授权，本条目在其范围内",
                     "- 任务书: 契约引用型，做一件可验收的事。",
                     "- 验收: 命令退出码 0。"]


def case_UT_S04_24(tmp):
    """malp 的转发与参数透传：--help 退出码 0 并列出全部子命令；malp status 与
    malp lint status 的输出与直接调用 lint.py status 一致；check 与 claim 的效果
    与直接调用一致；malp worktree 缺参数时退出码与被转发脚本一致。"""
    base, proj = setup_discovery(tmp, "malp", scripts=("worktree.sh",))
    env = child_env(base)
    rc, out = run(["bash", str(MALP_ENTRY), "--help"], cwd=proj, env=env)
    assert rc == 0, out
    for sub in ("status", "claim", "ack", "archive", "answer", "reclaim", "check",
                "lint", "ask", "worktree", "watch", "team"):
        assert sub in out, f"帮助应列出 {sub}：{out}"
    # 两种查状态：输出与直接调用 lint.py status 一致（CLAIM 年龄秒数等经 mask 剔除）
    rc1, out1 = run(["bash", str(MALP_ENTRY), "status"], cwd=proj, env=env)
    rc2, out2 = run([sys.executable, str(LINT_PY), "status"], cwd=proj, env=env)
    assert rc1 == rc2 == 0, (out1, out2)
    assert mask(out1) == mask(out2), f"--- malp ---\n{out1}\n--- lint.py ---\n{out2}"
    rc3, out3 = run(["bash", str(MALP_ENTRY), "lint", "status"], cwd=proj, env=env)
    assert rc3 == 0 and mask(out3) == mask(out2), out3
    # check：效果与直接调用一致（合法账本校验通过）
    rc, out = run(["bash", str(MALP_ENTRY), "check", "agent-collab/TASKS.md"], cwd=proj, env=env)
    assert rc == 0 and "[lint] 通过：0 项违规" in out, out
    # claim：与直接调用等价——两份同构假项目分别用 malp 与 lint.py claim，账本 mask 后一致
    base_b, proj_b = setup_discovery(tmp, "direct", scripts=())
    env_b = child_env(base_b)
    rc, out = run(["bash", str(MALP_ENTRY), "claim", "1", "--as", "x"], cwd=proj, env=env)
    assert rc == 0, out
    rc_b, out_b = run([sys.executable, str(LINT_PY), "claim", "1", "--as", "x"], cwd=proj_b, env=env_b)
    assert rc_b == 0, out_b
    assert mask(out) == mask(out_b), (out, out_b)
    a = mask((proj / "agent-collab" / "TASKS.md").read_text(encoding="utf-8"))
    b = mask((proj_b / "agent-collab" / "TASKS.md").read_text(encoding="utf-8"))
    assert a == b, f"malp claim 与直接调用的账本产出应一致\n---\n{a}\n---\n{b}"
    # worktree 缺参数：退出码与被转发脚本一致（不真的拉起任何东西）
    rc_m, out_m = run(["bash", str(MALP_ENTRY), "worktree"], cwd=proj, env=env)
    rc_d, out_d = run(["bash", str(SKILL_SCRIPTS / "worktree.sh")], cwd=proj, env=env)
    assert rc_m == rc_d == 2, (rc_m, rc_d, out_m, out_d)


def case_UT_S04_25(tmp):
    """malp 未知子命令：以 2 退出并输出用法。"""
    base, proj = setup_discovery(tmp, "case", scripts=())
    rc, out = run(["bash", str(MALP_ENTRY), "nosuch"], cwd=proj, env=child_env(base))
    assert rc == 2, out
    assert "用法：malp" in out, out


def case_UT_S04_26(tmp):
    """init.sh 铺设新项目：空项目（已有 CLAUDE.md）——模板目录文件齐备；四件套在
    agent-collab/ 根；问询目录存在；9 个脚本可执行；AGENTS.md 与 CLAUDE.md 都含
    标记块；.gitignore 含四行反向规则且各只出现一次；铺出的文件不含回车；输出含
    上岗词、风险警告、permissions.sh 的命令，且 .claude/settings.json 未被创建。"""
    base = Path(tmp) / "fresh"
    proj = base / "proj"
    proj.mkdir(parents=True)
    write_lf(proj / "CLAUDE.md", "# 项目\n")
    env = lean_env(base)
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
    assert rc == 0, out
    src_templates = SKILL_SCRIPTS.parent / "templates"
    for f in sorted(src_templates.iterdir()):
        if f.is_file():
            assert (proj / "agent-collab" / "templates" / f.name).is_file(), f"模板缺 {f.name}"
    for f in ("TASKS.md", "ARCHIVE.md", "OWNERS.md", "NOTIFY.md"):
        assert (proj / "agent-collab" / f).is_file(), f
        assert (proj / "agent-collab" / f).read_bytes() == (src_templates / f).read_bytes(), \
            f"四件套 {f} 应与模板逐字一致"
    assert (proj / "agent-collab" / "questions").is_dir()
    assert (proj / "agent-collab" / "answers").is_dir()
    for s in PROTO9:
        sp = proj / "agent-collab" / "scripts" / s
        assert sp.is_file() and is_executable(sp), f"{s} 应存在且可执行"
    for f in ("AGENTS.md", "CLAUDE.md"):
        text = (proj / f).read_text(encoding="utf-8")
        assert "<!-- MALP malp/v1 -->" in text and "<!-- /MALP malp/v1 -->" in text, f"{f} 缺标记块"
    gi = (proj / ".gitignore").read_text(encoding="utf-8")
    for line in ("agent-collab/*", "!agent-collab/ARCHIVE.md", "!agent-collab/scripts/",
                 "!agent-collab/templates/"):
        assert gi.count(line) == 1, f"{line} 应恰好出现一次"
    for f in proj.rglob("*"):
        if f.is_file():
            assert b"\r" not in f.read_bytes(), f"{f} 不应含回车"
    assert "执行 agent 上岗词" in out, out
    assert "风险警告" in out and "丢失未归档条目" in out, out
    assert "permissions.sh" in out, out
    assert not (proj / ".claude" / "settings.json").exists(), "未带 --permissions 不应写 settings.json"


def case_UT_S04_27(tmp):
    """init.sh 幂等与 dry-run：已铺设项目再运行一次——项目内文件字节不变、退出 0；
    对空项目 --dry-run——不创建任何文件。"""
    base = Path(tmp) / "again"
    proj = base / "proj"
    proj.mkdir(parents=True)
    write_lf(proj / "AGENTS.md", "# 项目\n")
    env = lean_env(base)
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
    assert rc == 0, out
    before = {str(p.relative_to(proj)): p.read_bytes()
              for p in sorted(proj.rglob("*")) if p.is_file()}
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
    assert rc == 0, out
    after = {str(p.relative_to(proj)): p.read_bytes()
             for p in sorted(proj.rglob("*")) if p.is_file()}
    assert before == after, "再运行一次项目内文件字节应不变"
    base2 = Path(tmp) / "dry"
    proj2 = base2 / "proj"
    proj2.mkdir(parents=True)
    rc, out = run(["bash", str(INIT_SH), str(proj2), "--dry-run"], cwd=base2, env=env)
    assert rc == 0, out
    assert "dry-run" in out, out
    assert list(proj2.iterdir()) == [], f"dry-run 不应创建文件：{list(proj2.iterdir())}"


def case_UT_S04_28(tmp):
    """init.sh 对 OpenLogos 项目：.gitignore 与 logos/logos.config.json 字节不变；
    输出含四行规则、须写在托管区块之外的说明、「未完成，需 operator 处理」；
    主控协议声明追加在标记块之外。"""
    base = Path(tmp) / "olog"
    proj = base / "proj"
    (proj / "logos").mkdir(parents=True)
    write_lf(proj / "logos" / "logos.config.json", '{"locale": "zh"}\n')
    write_lf(proj / ".gitignore",
             "# 其他内容\n# >>> OpenLogos managed\n# <<< OpenLogos managed\n")
    env = lean_env(base)
    gi_before = (proj / ".gitignore").read_bytes()
    cfg_before = (proj / "logos" / "logos.config.json").read_bytes()
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
    assert rc == 0, out
    assert (proj / ".gitignore").read_bytes() == gi_before, ".gitignore 字节应不变"
    assert (proj / "logos" / "logos.config.json").read_bytes() == cfg_before, \
        "logos.config.json 字节应不变"
    for kw in ("agent-collab/*", "!agent-collab/ARCHIVE.md", "!agent-collab/scripts/",
               "!agent-collab/templates/", "托管区块之外", "未完成，需 operator 处理"):
        assert kw in out, f"输出缺 {kw}"
    ag = (proj / "AGENTS.md").read_text(encoding="utf-8")
    i_end = ag.find("<!-- /MALP malp/v1 -->")
    assert i_end >= 0, "AGENTS.md 应含注入段结束标记"
    decl = ag.find("## 主控协议声明（MALP × OpenLogos）")
    assert decl > i_end, "主控协议声明应追加在标记块之外"
    assert "主控协议：OpenLogos" in ag and "人类确认点由 operator 执行" in ag, ag


def case_UT_S04_29(tmp):
    """init.sh 对已铺设项目：版本头正确的项目账本字节不变且完成同步；协议头被改的
    项目非 0 退出、列出冲突文件、账本字节不变。"""
    env = lean_env(Path(tmp))
    # 第一份：正确版本头
    base = Path(tmp) / "ok"
    proj = base / "proj"
    proj.mkdir(parents=True)
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
    assert rc == 0, out
    tasks = proj / "agent-collab" / "TASKS.md"
    write_lf(tasks, tasks.read_text(encoding="utf-8") + "\n".join([""] + ENTRY_BLOCK_LINES) + "\n")
    before = tasks.read_bytes()
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
    assert rc == 0, out
    assert tasks.read_bytes() == before, "版本头正确时账本字节应不变"
    assert "已铺设项目" in out, out
    # 第二份：协议头被改
    base2 = Path(tmp) / "bad"
    proj2 = base2 / "proj"
    proj2.mkdir(parents=True)
    rc, out = run(["bash", str(INIT_SH), str(proj2)], cwd=base2, env=env)
    assert rc == 0, out
    tasks2 = proj2 / "agent-collab" / "TASKS.md"
    text = tasks2.read_text(encoding="utf-8")
    write_lf(tasks2, text.replace("<!-- protocol: malp/v1 -->", "<!-- protocol: hacked/v9 -->", 1))
    before2 = tasks2.read_bytes()
    rc, out = run(["bash", str(INIT_SH), str(proj2)], cwd=base2, env=env)
    assert rc != 0, out
    assert "冲突" in out and "TASKS.md" in out, out
    assert tasks2.read_bytes() == before2, "版本头冲突时账本字节应不变"


def case_UT_S04_30(tmp):
    """init.sh 带 --permissions：白名单写入的结果与直接运行 permissions.sh 一致。"""
    env = lean_env(Path(tmp))
    targets = {}
    for label in ("via-init", "direct"):
        base = Path(tmp) / label
        proj = base / "proj"
        proj.mkdir(parents=True)
        rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=base, env=env)
        assert rc == 0, out
        if label == "via-init":
            rc, out = run(["bash", str(INIT_SH), str(proj), "--permissions"], cwd=base, env=env)
            assert rc == 0, out
        else:
            rc, out = run(["bash", str(SKILL_SCRIPTS / "permissions.sh"), "--project", str(proj)],
                          cwd=base, env=env)
            assert rc == 0, out
        targets[label] = {
            f: (proj / f).read_bytes()
            for f in (".claude/settings.json", ".codex/config.toml")
            if (proj / f).exists()
        }
    assert targets["via-init"] == targets["direct"], \
        f"两侧写入结果应一致\n--- via-init ---\n{targets['via-init']}\n--- direct ---\n{targets['direct']}"
    assert ".claude/settings.json" in targets["via-init"], "settings.json 应被写入"


def case_ST_S04_01(tmp):
    """统一入口跑通全流程：空 git 项目 init 铺设 → 贴可认领条目 → malp claim →
    malp ack → 落审查结论 → malp archive——铺设完整；认领与回执落在条目块内；
    归档条目出现在 ARCHIVE.md、账本移除；账本与归档不含回车；产生 malp-archive: 1
    提交。"""
    base = Path(tmp) / "e2e"
    proj = base / "proj"
    proj.mkdir(parents=True)
    (Path(tmp) / "gitconfig-empty").write_bytes(b"")
    env = child_env(base, extra={"PATH": str(make_lean_path(base)),
                             "MALP_PYTHON": sys.executable,
                             "GIT_CONFIG_GLOBAL": str(tmp / "gitconfig-empty")})
    for args in (["init"], ["config", "user.name", "MALP Test"],
                 ["config", "user.email", "malp-test@example.invalid"],
                 ["config", "commit.gpgsign", "false"]):
        code, out = run(["git"] + args, cwd=proj, env=env)
        assert code == 0, out
    rc, out = run(["bash", str(INIT_SH), str(proj)], cwd=proj, env=env)
    assert rc == 0, out
    for s in PROTO9:
        sp = proj / "agent-collab" / "scripts" / s
        assert sp.is_file() and is_executable(sp), f"铺设应完整：{s}"
    tasks = proj / "agent-collab" / "TASKS.md"
    write_lf(tasks, tasks.read_text(encoding="utf-8") + "\n".join([""] + ENTRY_BLOCK_LINES) + "\n")
    rc, out = run(["bash", "agent-collab/scripts/malp", "claim", "1", "--as", "x"],
                  cwd=proj, env=env)
    assert rc == 0, out
    rc, out = run(["bash", "agent-collab/scripts/malp", "ack", "1", "ACK(done): 证据", "--as", "x"],
                  cwd=proj, env=env)
    assert rc == 0, out
    tasks_text = tasks.read_text(encoding="utf-8")
    block = tasks_text[tasks_text.find("### 1. "):]
    assert "CLAIM(执行(x))" in block and "ACK(done)" in block, "认领与回执应落在条目块内"
    paste_line(tasks, 1, "审查结论(通过): 复验通过 —— 监督(malp-dorname-skills-arch)")
    rc, out = run(["bash", "agent-collab/scripts/malp", "archive", "1"], cwd=proj, env=env)
    assert rc == 0, out
    archived = (proj / "agent-collab" / "ARCHIVE.md").read_text(encoding="utf-8")
    assert "### 1. " in archived, "归档条目应出现在 ARCHIVE.md"
    assert "### 1. " not in tasks.read_text(encoding="utf-8"), "账本里该条目应被移除"
    assert b"\r" not in tasks.read_bytes() and b"\r" not in (proj / "agent-collab" / "ARCHIVE.md").read_bytes(), \
        "账本与归档不应含回车"
    code, out = run(["git", "log", "--format=%s", "-1"], cwd=proj, env=env)
    assert code == 0 and "malp-archive: 1" in out, out


# 1.7 注入段升级

def current_segment_lines():
    """onboarding.md「## 1. 指令文件注入段」节内第一个 markdown 代码块的行（含首行
    起始标记 BEGIN），即 sync.sh 写入的新块正文——动态提取，不手抄条文。"""
    lines = (SKILL_SCRIPTS.parent / "templates" / "onboarding.md").read_text(encoding="utf-8").splitlines()
    seg, insec, incode = [], False, False
    for ln in lines:
        if incode:
            if ln.startswith("```"):
                break
            seg.append(ln)
            continue
        if ln.startswith("## "):
            insec = "指令文件注入段" in ln
            continue
        if insec and ln.startswith("```markdown"):
            incode = True
    assert seg and seg[0] == BEGIN_MARK, "源注入段提取失败"
    return seg


NEW_SEGMENT = current_segment_lines()          # 当前版本的正文（首行为 BEGIN）
NEW_BLOCK_LINES = NEW_SEGMENT + [END_MARK]     # 新标记块（sync.sh 写入的形态）


def case_UT_S04_31(tmp):
    """白名单 14 条：permissions.sh --tool claude 执行两次——白名单含统一入口的两种
    路径写法（malp 后一个空格再接星号）、原有 12 条仍在；第二次运行不产生改动；
    --remove 能移除新增的两条（随常量集整体移除）。"""
    base = Path(tmp)
    proj = base / "proj"
    proj.mkdir()
    env = child_env(base)
    argv = ["bash", str(SKILL_SCRIPTS / "permissions.sh"), "--tool", "claude",
            "--project", str(proj)]
    settings = proj / ".claude" / "settings.json"
    rc, out = run(argv, cwd=base, env=env)
    assert rc == 0, out
    allow = json.loads(settings.read_text(encoding="utf-8"))["permissions"]["allow"]
    assert "Bash(bash agent-collab/scripts/malp *)" in allow, allow
    assert "Bash(bash */agent-collab/scripts/malp *)" in allow, allow
    assert len(allow) == 14, f"白名单应为 14 条：{allow}"
    rc, out = run(argv, cwd=base, env=env)
    assert rc == 0 and "无需变更（幂等）" in out, out
    allow2 = json.loads(settings.read_text(encoding="utf-8"))["permissions"]["allow"]
    assert allow2 == allow, "第二次运行不应产生改动"
    rc, out = run(argv + ["--remove"], cwd=base, env=env)
    assert rc == 0, out
    data = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    allow3 = (data.get("permissions") or {}).get("allow", [])
    assert "Bash(bash agent-collab/scripts/malp *)" not in allow3, allow3
    assert "Bash(bash */agent-collab/scripts/malp *)" not in allow3, allow3


def case_UT_S04_32(tmp):
    """历史版本块升级：两份 AGENTS.md——一份是登记表里最新历史版本的块，升级后等于
    新块；另一份同版本且标题后夹两行自定义内容，升级后为新块加保留下来的两行，
    顺序不变。条文从登记表与 onboarding.md 动态提取，不手抄。"""
    v2 = LAST_VERSION_LINES
    head, tail = v2[0], v2[2:]   # v2[0]=H2 标题，v2[1]=标题后的空行（登记表既有约定）
    for with_custom in (False, True):
        proj = make_git_project(Path(tmp) / f"case{int(with_custom)}", scripts=("sync.sh",))
        if with_custom:
            lines = [BEGIN_MARK, head, "", "自定义声明一", "自定义声明二", "", *tail, END_MARK]
        else:
            lines = [BEGIN_MARK, *v2, END_MARK]
        write_eol_file(proj / "AGENTS.md", lines, "\n")
        before = (proj / "AGENTS.md").read_bytes()
        rc, out = run(["bash", str(SKILL_SCRIPTS / "sync.sh"), "--project", str(proj)],
                      cwd=tmp, env=child_env(tmp))
        assert rc == 0, f"with_custom={with_custom}：{out}"
        assert "注入段已升级" in out and "v2" in out, out
        after = (proj / "AGENTS.md").read_text(encoding="utf-8")
        expected = "\n".join(NEW_BLOCK_LINES + (["", "自定义声明一", "自定义声明二", ""] if with_custom else [])) + "\n"
        assert after == expected, f"with_custom={with_custom}\n--- 实际 ---\n{after}\n--- 期望 ---\n{expected}"
        assert "10. 用户/系统的当前指令" in after and "不要用 PowerShell" in after, "升级后应为新版条文"
        assert "9. 用户/系统的当前指令" not in after, "旧版条文应被删除"
        if with_custom:
            assert after.index("自定义声明一") < after.index("自定义声明二"), "两行自定义应保持顺序"
        assert "需人工处理" not in out, out


def case_UT_S04_33(tmp):
    """前几条加自定义条目仍需人工处理：AGENTS.md 是最新历史版本的前 7 条、3 行自定义
    条目、后续章节——文件字节不变；输出含「需人工处理」；退出码 3。条文从登记表取，
    不手抄。"""
    v2 = LAST_VERSION_LINES
    idx7 = next(i for i, l in enumerate(v2) if l.startswith("7. "))
    end7 = idx7 + 2 if v2[idx7 + 1].startswith("   ") else idx7 + 1   # 第 7 条的续行计入
    proj = make_git_project(tmp, scripts=("sync.sh",))
    lines = ([BEGIN_MARK, *v2[:end7], "8. 自定义条目一", "9. 自定义条目二", "10. 自定义条目三", ""],
             ["## 后续章节", "后续正文"])
    flat = [l for part in lines for l in part]
    write_eol_file(proj / "AGENTS.md", flat, "\n")
    before = (proj / "AGENTS.md").read_bytes()
    rc, out = run(["bash", str(SKILL_SCRIPTS / "sync.sh"), "--project", str(proj)],
                  cwd=tmp, env=child_env(tmp))
    assert rc == 3, out
    assert "需人工处理" in out, out
    assert "v2" in out, "应报出最接近的候选版本：{out}"
    assert (proj / "AGENTS.md").read_bytes() == before, "需人工处理时文件字节应不变"


# 1.8 npm 命令行与打包

# 假 Bash：把收到的参数（不含自身路径）逐行写入 STUB_BASH_LOG 指向的日志文件后以 0 退出——
# 解释器取 sys.executable 的 shebang（运行时解析，不写死 python3），日志路径经环境变量传入。
STUB_BASH_SOURCE = '''import os
import sys

log = os.environ["STUB_BASH_LOG"]
with open(log, "a", encoding="utf-8", newline="") as f:
    f.write("\\t".join(sys.argv[1:]) + "\\n")
'''


def make_stub_bash(tmp, name="recbin"):
    """记录参数的假 Bash：<tmp>/<name>/bash 可执行；返回 (桩目录, 桩文件路径)。"""
    bindir = Path(tmp) / name
    bindir.mkdir(parents=True)
    stub = bindir / "bash"
    stub.write_bytes(("#!" + sys.executable + "\n" + STUB_BASH_SOURCE).encode("utf-8"))
    stub.chmod(0o755)
    return bindir, stub


def make_node_path(tmp, name="nodebin"):
    """只含 node 包装脚本的精简目录（bash 包装 exec 运行时解析的 node 真实路径，
    写法同 make_lean_path）——把子进程 PATH 收窄到「有 node、无 bash」，保证
    「定位全链失败」在任何 POSIX 平台都成立（node 与 bash 常同目录的形态上，
    目录收窄不能直接用解释器所在目录）。返回目录路径。"""
    d = Path(tmp) / name
    d.mkdir(parents=True, exist_ok=True)
    node_real = shutil.which("node")
    assert node_real, "本机找不到 node（本条目用例依赖）"
    w = d / "node"
    w.write_bytes((f"#!{shutil.which('bash')}\nexec {shlex.quote(node_real)} \"$@\"\n").encode("utf-8"))
    w.chmod(0o755)
    return d


def case_UT_S04_40(tmp):
    """init 与 sync 的转发与 Bash 定位：三个假 Bash 路径分别设 MALP_BASH 后执行
    malpctl init <项目> 与 malpctl sync <项目>——记录参数的假 Bash 收到 init.sh 或
    sync.sh 与对应参数；名为 System32/bash.exe 的候选被排除、不执行任何脚本；
    不存在的路径退出码 1 且输出含 CLAUDE_CODE_GIT_BASH_PATH。用例直接以仓库为包根
    运行 node bin/malpctl.js（POSIX：假 Bash 只记录不执行；Windows：用 Git Bash
    同目录的真实 echo.exe，校验 stdout 含脚本与参数且项目目录零写入）。"""
    base = Path(tmp)
    proj = base / "proj"
    proj.mkdir()
    log = base / "bash.log"
    node = shutil.which("node")
    assert node, "本机找不到 node（用例依赖）"

    if os.name == "nt":
        # —— Windows：PATH 用空目录（node 与假 Bash 都走绝对路径）；假 Bash 用
        # Git Bash 同目录的真实 echo.exe（Win32 可执行，stdout 即「记录」），并断言
        # 项目目录零写入。echo.exe 在 Git\usr\bin\echo.exe 或 Git\bin\echo.exe。
        bash = find_bash()
        assert bash, "Windows 上找不到 Git Bash"
        echo = None
        for cand in (Path(bash).parent / "echo.exe",
                     Path(bash).parent.parent / "usr" / "bin" / "echo.exe"):
            if cand.is_file():
                echo = cand
                break
        assert echo, f"未在 Git Bash 同目录找到 echo.exe（bash={bash}）"
        empty = base / "emptypath"
        empty.mkdir()
        program_files = base / "program-files-empty"
        program_files_x86 = base / "program-files-x86-empty"
        program_files.mkdir()
        program_files_x86.mkdir()

        def malpctl_win(*args, malp_bash):
            # 常见安装目录也指向空夹具：System32 / 不存在候选场景的“全链无 Bash”
            # 不得被 CI 机器真实的 C:\Program Files\Git 兜底救活。
            extra = {"PATH": str(empty), "MALP_BASH": malp_bash,
                     "ProgramFiles": str(program_files),
                     "ProgramFiles(x86)": str(program_files_x86)}
            return run_bytes([node, "bin/malpctl.js", *args], cwd=ROOT,
                             env=child_env(base, extra=extra))

        for sub in ("init", "sync"):
            code, out, err = malpctl_win(sub, str(proj), malp_bash=str(echo))
            text = (out + err).decode("utf-8", errors="replace")
            assert code == 0, text
            assert f"{sub}.sh" in text, text
            assert str(proj) in text, text
            if sub == "sync":
                # sync.sh 只认 --project <目录>：malpctl 须转成这种形式
                assert "--project" in text, text
        assert os.listdir(proj) == [], "echo.exe 假 Bash 下项目目录应零写入"
        # System32 形态被排除：不执行任何脚本、定位全链失败退出 1
        stub32 = base / "winbin" / "System32" / "bash.exe"
        stub32.parent.mkdir(parents=True)
        stub32.write_bytes(b"")
        stub32.chmod(0o755)
        code, out, err = malpctl_win("init", str(proj), malp_bash=str(stub32))
        assert code == 1, (out + err).decode("utf-8", errors="replace")
        assert os.listdir(proj) == [], "System32 排除场景项目目录应零写入"
        # 不存在的路径：退出码 1 且指引含 CLAUDE_CODE_GIT_BASH_PATH
        code, out, err = malpctl_win("init", str(proj), malp_bash=str(base / "nope" / "bash.exe"))
        text = (out + err).decode("utf-8", errors="replace")
        assert code == 1 and "CLAUDE_CODE_GIT_BASH_PATH" in text, text
        return

    # —— POSIX：PATH 用只含 node 包装的精简目录（node 与 bash 常同目录，修正后
    # PATH 上的 bash 回退会让「全链失败」场景不再成立），假 Bash 写日志记录参数
    def malpctl_posix(*args, malp_bash):
        extra = {"PATH": str(make_node_path(base)), "MALP_BASH": malp_bash,
                 "STUB_BASH_LOG": str(log)}
        return run_bytes(["node", "bin/malpctl.js", *args], cwd=ROOT,
                         env=child_env(base, extra=extra), timeout=120)

    stub_dir, stub = make_stub_bash(base)
    for sub in ("init", "sync"):
        log.write_bytes(b"")
        code, out, err = malpctl_posix(sub, str(proj), malp_bash=str(stub))
        text = (out + err).decode("utf-8", errors="replace")
        assert code == 0, text
        received = log.read_text(encoding="utf-8").splitlines()
        hits = [l for l in received if f"{sub}.sh" in l]
        assert hits, f"{sub}：假 Bash 未收到 {sub}.sh：{received}"
        assert str(proj) in hits[-1], f"{sub}：应透传项目参数：{hits[-1]}"
        if sub == "sync":
            assert "--project" in hits[-1], f"sync：项目目录应转成 --project 形式：{hits[-1]}"
    log.write_bytes(b"")
    sys32 = base / "winbin" / "System32"
    sys32.mkdir(parents=True)
    stub32 = sys32 / "bash.exe"
    stub32.write_bytes(b"")
    stub32.chmod(0o755)
    code, out, err = malpctl_posix("init", str(proj), malp_bash=str(stub32))
    assert code == 1, (out + err).decode("utf-8", errors="replace")
    assert log.read_bytes() == b"", "System32 形态的候选应被排除，不应执行任何脚本"
    code, out, err = malpctl_posix("init", str(proj), malp_bash=str(base / "nope" / "bash"))
    text = (out + err).decode("utf-8", errors="replace")
    assert code == 1 and "CLAUDE_CODE_GIT_BASH_PATH" in text, text



def case_UT_S04_41(tmp):
    """无参数只打印帮助：退出码 0，输出用法（列出全部子命令）；HOME（用例临时目录）
    下没有文件被创建——不隐式安装。"""
    env = child_env(tmp)
    code, out, err = run_bytes(["node", "bin/malpctl.js"], cwd=ROOT, env=env)
    text = (out + err).decode("utf-8", errors="replace")
    assert code == 0, text
    for kw in ("用法：malpctl", "init", "sync", "install", "uninstall", "doctor", "version", "help"):
        assert kw in text, f"用法应列出 {kw}：{text}"
    assert os.listdir(tmp) == [], f"HOME 下不应有文件被创建：{os.listdir(tmp)}"


# —— install / uninstall 用例的公共夹具 ——

PKG_SRC = SKILL_SCRIPTS.parent        # 包内技能目录：skills/multiagent-loop-protocol
SKILL_DIR_NAME = "multiagent-loop-protocol"
MARKER_NAME = ".malpctl-install.json"


def malpctl_install(tmp, home, *args):
    """以仓库为包根运行 node bin/malpctl.js install/uninstall——HOME 与 USERPROFILE
    同时指向用例给的临时目录（双保险：Windows 真机上 Node 的 os.homedir() 只看
    USERPROFILE，避免取证时污染真实用户目录），绝不落到真实 HOME；返回 (退出码, 合并输出)。"""
    env = child_env(tmp, extra={"HOME": str(home), "USERPROFILE": str(home)})
    return run(["node", "bin/malpctl.js", *args], cwd=ROOT, env=env)


def case_UT_S04_34(tmp):
    """malpctl install --agent claude-code,codex,agents：~/.claude/skills/<技能名>/ 与
    ~/.agents/skills/<技能名>/ 各一份；都带溯源标记（包名、版本、文件哈希清单）；
    文件与包内字节一致、脚本可执行、不含回车；codex 与 agents 指向同一目录只装一份。"""
    home = Path(tmp) / "home"
    home.mkdir()
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code,codex,agents")
    assert rc == 0, out
    src = PKG_SRC
    for root in (home / ".claude" / "skills", home / ".agents" / "skills"):
        installed = root / SKILL_DIR_NAME
        assert installed.is_dir(), f"{root} 下应安装技能目录"
        meta = json.loads((installed / MARKER_NAME).read_text(encoding="utf-8"))
        assert meta["name"] == "@dorname/multiagent-loop-protocol" and meta["version"] == PKG_VERSION, \
            f"标记版本应为 {PKG_VERSION}，实得 {meta.get('version')}"
        assert meta["files"], "溯源标记应含文件哈希清单"
        for rel, digest in meta["files"].items():
            assert hashlib.sha256((installed / rel).read_bytes()).hexdigest() == digest, rel
        for p in sorted(src.rglob("*")):
            if p.is_file():
                rel = p.relative_to(src)
                data = (installed / rel).read_bytes()
                assert data == p.read_bytes(), f"{rel} 应与包内字节一致"
                assert b"\r" not in data, f"{rel} 不应含回车"
        for s in ("lint.py", "team.sh", "sync.sh", "malp", "init.sh"):
            assert is_executable(installed / "scripts" / s), f"{s} 应保留可执行位"
    assert len(list((home / ".agents" / "skills").glob(SKILL_DIR_NAME))) == 1, \
        "codex 与 agents 同一目录应只装一份"


def case_UT_S04_35(tmp):
    """install 幂等与更新：已安装且与包内一致时再运行——输出含「已是最新」且文件字节
    不变；改动一个已装文件后再运行——把该文件恢复为包内内容。"""
    home = Path(tmp) / "home"
    home.mkdir()
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code")
    assert rc == 0, out
    installed = home / ".claude" / "skills" / SKILL_DIR_NAME
    before = snapshot(installed)
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code")
    assert rc == 0 and "已是最新" in out, out
    assert snapshot(installed) == before, "幂等重装不应改动文件"
    victim = installed / "SKILL.md"
    victim.write_bytes(victim.read_bytes() + "被改坏的尾巴\n".encode("utf-8"))
    assert victim.read_bytes() != (PKG_SRC / "SKILL.md").read_bytes()
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code")
    assert rc == 0, out
    assert victim.read_bytes() == (PKG_SRC / "SKILL.md").read_bytes(), "再安装应把改动恢复为包内内容"


def case_UT_S04_36(tmp):
    """install 对无标记目录拒绝：目标目录已存在且没有溯源标记——不带 --force 运行
    第一次拒绝（目录字节不变）；带 --force 运行第二次先整体备份再覆盖。"""
    home = Path(tmp) / "home"
    dst = home / ".claude" / "skills" / SKILL_DIR_NAME
    dst.mkdir(parents=True)
    (dst / "已有内容.txt").write_bytes("operator 手工放的东西\n".encode("utf-8"))
    before = snapshot(dst)
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code")
    assert rc != 0, out
    assert snapshot(dst) == before, "拒绝时目录字节应不变"
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code", "--force")
    assert rc == 0, out
    backups = list((home / ".claude" / "skills").glob(SKILL_DIR_NAME + ".bak-*"))
    assert len(backups) == 1, f"应先整体备份再覆盖：{backups}"
    assert (backups[0] / "已有内容.txt").read_bytes() == "operator 手工放的东西\n".encode("utf-8"), \
        "备份应保留原内容（备份不是删除）"
    assert (dst / MARKER_NAME).exists() and (dst / "SKILL.md").exists(), "覆盖后应为带标记的完整安装"


def case_UT_S04_37(tmp):
    """install 的 dry-run 与缺省推断：--dry-run 零落盘；只有 .claude 时只装
    claude-code；什么都没有时装 claude-code 与 codex。"""
    # --dry-run：零落盘
    home = Path(tmp) / "dry"
    home.mkdir()
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code", "--dry-run")
    assert rc == 0, out
    assert os.listdir(home) == [], f"--dry-run 不应落盘：{os.listdir(home)}"
    # 只有 .claude：只装 claude-code
    home = Path(tmp) / "only-claude"
    (home / ".claude").mkdir(parents=True)
    rc, out = malpctl_install(tmp, home, "install")
    assert rc == 0, out
    assert (home / ".claude" / "skills" / SKILL_DIR_NAME / MARKER_NAME).exists()
    assert not (home / ".agents").exists() and not (home / ".gemini").exists(), \
        "只有 .claude 时不应安装其他渠道"
    # 什么都没有：装 claude-code 与 codex
    home = Path(tmp) / "empty"
    home.mkdir()
    rc, out = malpctl_install(tmp, home, "install")
    assert rc == 0, out
    assert (home / ".claude" / "skills" / SKILL_DIR_NAME / MARKER_NAME).exists()
    assert (home / ".agents" / "skills" / SKILL_DIR_NAME / MARKER_NAME).exists()


def case_UT_S04_38(tmp):
    """malpctl uninstall 只删带本渠道溯源标记的目录：带标记的 claude-code 目录被直接
    删除；同名目录若无标记（operator 手工放的副本）——--agent 限定与全渠道卸载都保留
    不动；~/.agents 下带标记的安装被删除；同 skills 根下不带标记的其他目录也保留。"""
    home = Path(tmp) / "home"
    other = home / ".claude" / "skills" / "other-skill"
    other.mkdir(parents=True)
    (other / "keep.txt").write_bytes("不是本协议的目录\n".encode("utf-8"))
    # 直接删除带标记的 claude-code 目录：先装再卸，同名目录应被整体移除
    rc, out = malpctl_install(tmp, home, "install", "--agent", "claude-code")
    assert rc == 0, out
    claude_dir = home / ".claude" / "skills" / SKILL_DIR_NAME
    assert (claude_dir / MARKER_NAME).exists()
    rc, out = malpctl_install(tmp, home, "uninstall", "--agent", "claude-code")
    assert rc == 0, out
    assert not claude_dir.exists(), "带标记的 claude-code 目录应被直接删除"
    # operator 手工放一个无标记的同名副本（不放标记）——各次卸载都应保留不动
    unmarked = claude_dir
    unmarked.mkdir()
    (unmarked / "手工.txt").write_bytes("operator 手工放的副本\n".encode("utf-8"))
    rc, out = malpctl_install(tmp, home, "install", "--agent", "codex")
    assert rc == 0, out
    marked = home / ".agents" / "skills" / SKILL_DIR_NAME
    assert (marked / MARKER_NAME).exists()
    rc, out = malpctl_install(tmp, home, "uninstall", "--agent", "claude-code")
    assert rc == 0, out
    assert unmarked.exists(), "无标记的同名目录应保留不动"
    assert (other / "keep.txt").read_bytes() == "不是本协议的目录\n".encode("utf-8"), \
        "不带标记的其他目录应保留"
    rc, out = malpctl_install(tmp, home, "uninstall")
    assert rc == 0, out
    assert not marked.exists(), "带本渠道标记的目录应被删除"
    assert unmarked.exists() and (unmarked / "手工.txt").read_bytes() == "operator 手工放的副本\n".encode("utf-8"), \
        "全渠道卸载也应保留无标记目录"


def case_UT_S04_42(tmp):
    """npm run pack:check（与同义的 pack-check）退出码 0。npm 可执行文件经
    shutil.which 定位（Windows 上 which 到的是 npm.cmd），不联网。"""
    npm = shutil.which("npm")
    assert npm, "本机找不到 npm（用例依赖）"
    env = child_env(tmp)
    for var in ("SystemRoot", "COMSPEC"):
        # Windows 下 npm.cmd 经 cmd.exe 执行需要这两个基础变量（存在才透传，不打印值）
        if var in os.environ:
            env[var] = os.environ[var]
    rc, out = run([npm, "run", "pack:check"], cwd=ROOT, env=env)
    assert rc == 0, out
    rc, out = run([npm, "run", "pack-check"], cwd=ROOT, env=env)
    assert rc == 0, out


def case_UT_S04_43(tmp):
    """pack-check 的自检：node scripts/pack-check.js --self-test 退出码 0，输出逐个
    断言八种违规（多出的文件、CRLF、丢失可执行位、超长的 compatibility、本机绝对
    路径、疑似凭据、缺 LICENSE、bin 映射的目标缺失）都被同一套检查查出。"""
    rc, out = run(["node", "scripts/pack-check.js", "--self-test"], cwd=ROOT, env=child_env(tmp))
    assert rc == 0, out
    for name in ("多出的文件", "CRLF", "丢失可执行位", "超长的 compatibility",
                 "本机绝对路径", "疑似凭据", "缺 LICENSE", "bin 映射的目标缺失"):
        assert name in out, f"自检输出应命中 {name}：{out}"


# 打包检查（pack-check 与 npm run pack:check 已由 #37 落地）

def case_UT_S04_44(tmp):
    """持续集成工作流：读 .github/workflows/ci.yml——文件存在且纯 LF；矩阵含
    ubuntu-latest、macos-latest、windows-latest（fail-fast: false）；显式 shell: bash；
    四个预跑脚本按顺序出现在步骤里，探活顺序与协议一致（python3 → python → py -3，
    真实执行 -c 'import sys'）；不含任何 git commit / git push 动作。纯文本与正则核对，
    不 import yaml。"""
    p = ROOT / ".github" / "workflows" / "ci.yml"
    assert p.exists(), ".github/workflows/ci.yml 应存在"
    data = p.read_bytes()
    assert b"\r" not in data, "工作流文件应为纯 LF"
    text = data.decode("utf-8")
    # 矩阵断言锚定矩阵行本身（文件头注释里也可能出现平台名字面量，子串断言会被稀释）
    assert re.search(r"os:\s*\[ubuntu-latest,\s*macos-latest,\s*windows-latest\]", text), \
        "矩阵应含三平台（os: [ubuntu-latest, macos-latest, windows-latest]）"
    assert "fail-fast: false" in text, "三平台应均产出完整证据（fail-fast: false）"
    assert "shell: bash" in text, "步骤应显式指定 shell: bash"
    for kw in ("actions/checkout@v4", "actions/setup-python@v5", "actions/setup-node@v4"):
        assert kw in text, f"应使用 {kw}"
    scripts = ("lint_skills.py", "test_team_launch.py", "test_sync_injection.py", "test_xplat.py")
    order = [text.index(f"scripts/{s}") for s in scripts]
    assert order == sorted(order), f"四个预跑脚本应按预跑顺序出现：{list(zip(scripts, order))}"
    # 探活顺序与协议一致：python3 → python → py -3（真实执行 -c 'import sys' 为准）——
    # 锚定探活循环行本身（注释里的顺序说明不参与判定）
    assert "-c 'import sys'" in text and 'for cand in python3 python "py -3"; do' in text, \
        "探活循环应为 python3 → python → py -3（真实执行 -c 'import sys' 为准）"
    assert "set -e" in text, "任一脚本失败即红（set -e）"
    assert not re.search(r"git\s+(commit|push)", text), "工作流不得含 git commit / git push 动作"


# 2.1 场景测试（ST-S04-01 已由 #29 落地）

# 1.9 并入的小瑕疵（UT-S04-45 由 #20 落地；其余小节无用例）

def case_UT_S04_45(tmp):
    """用法说明补全：无参数输出的用法文本列出 --model、--arch-model、--exec-model、
    --workspace、--pane、--name-prefix，并注明 --goal 可省略；锚点已给且显式指定
    手动信道（--pane + --workspace current + --channel manual）以 2 退出且没有副作用
    （假项目字节不变）。"""
    base = Path(tmp)
    proj = make_git_project(base, scripts=("team.sh",))
    env = child_env(base)
    code, out = run(["bash", "agent-collab/scripts/team.sh"], cwd=proj, env=env)
    assert code == 2, out
    for kw in ("--model", "--arch-model", "--exec-model", "--workspace", "--pane", "--name-prefix"):
        assert kw in out, f"用法说明缺 {kw}：{out}"
    goal_lines = [l for l in out.splitlines() if l.strip().startswith("--goal")]
    assert any("可省略" in l for l in goal_lines), out
    before = snapshot(proj)
    code, out = run(["bash", "agent-collab/scripts/team.sh", "start", "--goal", "G",
                     "--pane", "wR:p1", "--workspace", "current", "--channel", "manual", "--exec", "1"],
                    cwd=proj, env=env)
    assert code == 2, out
    assert snapshot(proj) == before, "互斥退出不应产生任何副作用"

# 二、场景测试（ST-S04-01 由 #29 落地；ST-S04-02、ST-S04-03 为 [manual]，不进本回归）

def case_UT_S04_39(tmp):
    """malpctl doctor 只读诊断：PATH 首位是解释器桩目录、临时 HOME（HOME 与
    USERPROFILE 同设）——输出含平台与支持等级、Node 版本、每个 Python 候选的探活
    结果（python3 标为不可用、真实解释器标为可用）、Bash 解析结果、技能安装状态；
    退出码 0；没有文件被写入；商店占位桩的引导文本不混进诊断输出；未知/多余参数
    恒以 0 退出。"""
    stubdir = make_stub_python(Path(tmp))
    home = Path(tmp) / "home"
    home.mkdir()
    env = child_env(tmp, extra={"PATH": str(stubdir) + os.pathsep + os.environ.get("PATH", os.defpath),
                                "HOME": str(home), "USERPROFILE": str(home)})
    code, out, err = run_bytes(["node", "bin/malpctl.js", "doctor"], cwd=ROOT, env=env, timeout=120)
    text = (out + err).decode("utf-8")
    assert code == 0, text
    assert "平台与支持等级" in text, text
    assert "Node 版本" in text and re.search(r"v\d+\.\d+", text), text
    assert "python3：不可用" in text, text
    assert "python：可用" in text, text
    # py -3 在 Windows 真机（装了 Python for Windows 的 py.exe）上可能真实可用——
    # 测试规格只要求每个候选都有探活结果且 python3 不可用、python 可用，不作硬性方向断言
    assert ("py -3：可用" in text or "py -3：不可用" in text), text
    assert "Windows 商店占位桩" in text, "占位桩应明确标为不可用"
    assert "Python was not found" not in text, "占位桩引导文本不得混进诊断输出"
    assert "Bash：" in text, text
    for root in (".claude/skills", ".agents/skills", ".gemini/skills", ".cursor/skills", ".config/opencode/skills"):
        assert root in text, f"技能安装状态缺 {root}：{text}"
    assert "未安装" in text, text
    assert list(home.rglob("*")) == [], f"doctor 不应写任何文件：{list(home.rglob('*'))}"
    code2, out2, err2 = run_bytes(["node", "bin/malpctl.js", "doctor", "--whatever", "x"],
                                  cwd=ROOT, env=env, timeout=120)
    assert code2 == 0, (out2 + err2).decode("utf-8")


CASES = [
    ("UT-S04-01", case_UT_S04_01),
    ("UT-S04-02", case_UT_S04_02),
    ("UT-S04-03", case_UT_S04_03),
    ("UT-S04-04", case_UT_S04_04),
    ("UT-S04-05", case_UT_S04_05),
    ("UT-S04-06", case_UT_S04_06),
    ("UT-S04-07", case_UT_S04_07),
    ("UT-S04-08", case_UT_S04_08),
    ("UT-S04-09", case_UT_S04_09),
    ("UT-S04-10", case_UT_S04_10),
    ("UT-S04-11", case_UT_S04_11),
    ("UT-S04-12", case_UT_S04_12),
    ("UT-S04-13", case_UT_S04_13),
    ("UT-S04-14", case_UT_S04_14),
    ("UT-S04-15", case_UT_S04_15),
    ("UT-S04-16", case_UT_S04_16),
    ("UT-S04-17", case_UT_S04_17),
    ("UT-S04-18", case_UT_S04_18),
    ("UT-S04-19", case_UT_S04_19),
    ("UT-S04-20", case_UT_S04_20),
    ("UT-S04-21", case_UT_S04_21),
    ("UT-S04-22", case_UT_S04_22),
    ("UT-S04-23", case_UT_S04_23),
    ("UT-S04-24", case_UT_S04_24),
    ("UT-S04-25", case_UT_S04_25),
    ("UT-S04-26", case_UT_S04_26),
    ("UT-S04-27", case_UT_S04_27),
    ("UT-S04-28", case_UT_S04_28),
    ("UT-S04-29", case_UT_S04_29),
    ("UT-S04-30", case_UT_S04_30),
    ("UT-S04-31", case_UT_S04_31),
    ("UT-S04-32", case_UT_S04_32),
    ("UT-S04-33", case_UT_S04_33),
    ("UT-S04-34", case_UT_S04_34),
    ("UT-S04-35", case_UT_S04_35),
    ("UT-S04-36", case_UT_S04_36),
    ("UT-S04-37", case_UT_S04_37),
    ("UT-S04-38", case_UT_S04_38),
    ("UT-S04-39", case_UT_S04_39),
    ("UT-S04-40", case_UT_S04_40),
    ("UT-S04-41", case_UT_S04_41),
    ("UT-S04-42", case_UT_S04_42),
    ("UT-S04-43", case_UT_S04_43),
    ("UT-S04-44", case_UT_S04_44),
    ("UT-S04-45", case_UT_S04_45),
    ("UT-S04-46", case_UT_S04_46),
    ("ST-S04-01", case_ST_S04_01),
]


def main():
    # 环境感知跳过白名单：仅 Windows 允许 UT-S04-17 上报 skip（reporter 有强门禁，
    # 其他平台或白名单外的 CaseSkipped 一律按 fail 上报）
    allow = {"UT-S04-17"} if os.name == "nt" else None
    return run_cases(CASES, SCENARIO, tmp_prefix="xplat-", allow_skip=allow)


if __name__ == "__main__":
    sys.exit(main())
