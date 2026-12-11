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
import shutil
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
    with result_path.open("w", encoding="utf-8") as f:
        for line in kept:
            f.write(line + "\n")
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def run_cases(cases, scenario, *, result_path=None, tmp_prefix="case-", label="回归"):
    """逐条执行用例并上报。

    cases：[(用例 ID, fn)]；fn(临时目录) 正常返回即通过，抛出任何异常即失败
    （AssertionError 记其消息，其他异常记「类型: 消息」，不让 runner 中断）。
    每条用例独占一个系统临时目录，跑完即删。
    result_path 缺省为仓库的结果文件；测试本模块自身时可指向临时文件。
    返回退出码：0 全部通过，1 至少一条失败。
    """
    result_path = Path(result_path) if result_path is not None else DEFAULT_RESULT_PATH
    results = []
    any_fail = False
    for case_id, fn in cases:
        tmp = Path(tempfile.mkdtemp(prefix=tmp_prefix))
        started = time.monotonic()
        err = None
        try:
            fn(tmp)
        except AssertionError as e:
            err = str(e)
        except Exception as e:   # 意外异常同样按用例失败上报，不让 runner 中断
            err = f"{type(e).__name__}: {e}"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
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
