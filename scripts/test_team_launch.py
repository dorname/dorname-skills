#!/usr/bin/env python3
"""S02：team.sh 拉起能力回归测试（fake herdr 桩 + 假项目夹具 + OpenLogos reporter）。

在系统临时目录内为每个用例搭建独立假项目（agent-collab/）与 fake herdr 可执行桩
（PATH 前置），被测脚本 skills/multiagent-loop-protocol/scripts/team.sh 只在夹具内
运行，绝不触碰真实 herdr。子进程环境由本脚本显式构造（剔除全部 HERDR_*，附着类
用例再显式注入，不继承调用方环境）。

用例定义见 logos/resources/test/core-S02-test-cases.md；结果按用例 ID 合并写入
logos/resources/verify/test-results.jsonl（scenario=S02，保留其他脚本的记录），
写法沿用 scripts/lint_skills.py 先例。纯 Python 标准库，零第三方依赖。

执行命令：python3 scripts/test_team_launch.py（任一用例失败退出码非零）。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEAM_SH_SRC = ROOT / "skills" / "multiagent-loop-protocol" / "scripts" / "team.sh"
ONBOARDING_SRC = ROOT / "skills" / "multiagent-loop-protocol" / "templates" / "onboarding.md"
RESULT_PATH = ROOT / "logos" / "resources" / "verify" / "test-results.jsonl"
SCENARIO = "S02"

# 「创建类调用」四类（测试规格「零、测试夹具与约定」）
CREATING_SUBS = (("workspace", "create"), ("pane", "split"),
                 ("tab", "create"), ("agent", "start"))

# —— fake herdr 桩源码：写入 <临时目录>/bin/herdr（可执行），经 FAKEHERDR_LOG /
#    FAKEHERDR_CFG 定位输入输出；计数器与运行态落在 <日志>.state ——
FAKEHERDR_SOURCE = r'''#!/usr/bin/env python3
# fake herdr 桩（仅测试夹具内使用）：行为由 FAKEHERDR_CFG 配置，
# 每次调用的完整 argv 逐条追加到 FAKEHERDR_LOG。
import json
import os
import sys


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def main():
    argv = sys.argv[1:]
    log_path = os.environ["FAKEHERDR_LOG"]
    cfg_path = os.environ["FAKEHERDR_CFG"]
    state_path = log_path + ".state"

    # 调用日志：argv 首项归一为 herdr，子命令与全部参数逐字保序
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": ["herdr"] + argv}) + "\n")

    cfg = read_json(cfg_path, {})
    st = read_json(state_path, {})

    def save():
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(st, f)

    def die(msg):
        # 照常记入日志（已写），标准错误输出 JSON 错误并 exit 1，不抛异常栈
        save()
        print(json.dumps({"error": msg}), file=sys.stderr)
        sys.exit(1)

    if len(argv) < 2:
        die("参数不全")
    sub = argv[0] + " " + argv[1]

    # 故障注入：{"<子命令>": <第几次调用>}，命中的那一次失败（其余成功）；
    # 计数含全部调用、跨调用累计
    counts = st.setdefault("counts", {})
    counts[sub] = counts.get(sub, 0) + 1
    st["counts"] = counts
    fail = cfg.get("fail") or {}
    if sub in fail and counts[sub] == fail[sub]:
        save()
        die("故障注入命中：" + sub)

    def agent_list():
        # 存活名单 = 预置 live_agents + 本次会话 agent start 登记的名字
        raw = cfg.get("live_agents") or []
        agents = []
        for a in raw:
            if isinstance(a, str):
                agents.append({"name": a, "pane": ""})
            else:
                agents.append({"name": a.get("name", ""), "pane": a.get("pane", "")})
        agents += st.get("started", [])
        return agents

    def ws_of(pane):
        return pane.split(":")[0] if ":" in pane else ""

    def counter(key, cfg_key):
        n = st.get(key)
        return cfg.get(cfg_key, 1) if n is None else n

    save()

    if sub == "status server":
        if cfg.get("server", "running") == "running":
            print("status: running")
            sys.exit(0)
        print("status: stopped")
        sys.exit(1)

    if sub == "workspace create":
        n = counter("ws_no", "next_workspace_no")
        m = counter("pane_no", "next_pane_no")
        wid = "w%d" % n
        rid = "%s:p%d" % (wid, m)
        label = ""
        if "--label" in argv:
            label = argv[argv.index("--label") + 1]
        st.setdefault("created_ws", []).append({"workspace_id": wid, "label": label})
        st.setdefault("known_panes", []).append(rid)
        st["ws_no"] = n + 1
        st["pane_no"] = m + 1
        save()
        print(json.dumps({"result": {"workspace": {"workspace_id": wid},
                                     "root_pane": {"pane_id": rid}}}))
        sys.exit(0)

    if sub == "workspace list":
        items = [{"workspace_id": w.get("workspace_id", ""), "label": w.get("label", "")}
                 for w in (cfg.get("workspaces") or [])]
        items += [{"workspace_id": w["workspace_id"], "label": w.get("label", "")}
                  for w in st.get("created_ws", [])]
        print(json.dumps({"result": {"workspaces": items}}))
        sys.exit(0)

    if sub == "workspace close":
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        wid = argv[2]
        known = [w.get("workspace_id", "") for w in (cfg.get("workspaces") or [])] + \
                [w["workspace_id"] for w in st.get("created_ws", [])]
        if wid not in known:
            die("workspace 不存在")
        st["created_ws"] = [w for w in st.get("created_ws", []) if w["workspace_id"] != wid]
        # 驻留其上的 agent 从存活名单移除（按 pane 前缀归属工作区）
        st["started"] = [a for a in st.get("started", []) if ws_of(a.get("pane", "")) != wid]
        save()
        sys.exit(0)

    if sub == "pane split":
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        m = counter("pane_no", "next_pane_no")
        new_pane = "%s:p%d" % (argv[2].split(":")[0], m)
        st.setdefault("known_panes", []).append(new_pane)
        st["pane_no"] = m + 1
        save()
        print(json.dumps({"result": {"pane": {"pane_id": new_pane}}}))
        sys.exit(0)

    if sub == "pane get":
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        pid = argv[2]
        mapping = cfg.get("pane_workspace") or {}
        if pid not in mapping:
            die("pane 不存在")
        print(json.dumps({"result": {"pane": {"pane_id": pid,
                                              "workspace_id": mapping[pid]}}}))
        sys.exit(0)

    if sub == "pane close":
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        pid = argv[2]
        known = st.get("known_panes", []) + list((cfg.get("pane_workspace") or {}).keys())
        if pid not in known:
            die("pane 不存在")
        st["started"] = [a for a in st.get("started", []) if a.get("pane") != pid]
        save()
        sys.exit(0)

    if sub == "tab create":
        if "--workspace" not in argv:
            die("参数不全")
        wid = argv[argv.index("--workspace") + 1]
        n = counter("tab_no", "next_tab_no")
        m = counter("pane_no", "next_pane_no")
        tid = "%s:t%d" % (wid, n)
        rid = "%s:p%d" % (wid, m)
        st.setdefault("created_tabs", []).append({"tab_id": tid, "root_pane": rid})
        st.setdefault("known_panes", []).append(rid)
        st["tab_no"] = n + 1
        st["pane_no"] = m + 1
        save()
        print(json.dumps({"result": {"tab": {"tab_id": tid},
                                     "root_pane": {"pane_id": rid}}}))
        sys.exit(0)

    if sub == "tab close":
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        tid = argv[2]
        keep = []
        for t in st.get("created_tabs", []):
            if t["tab_id"] == tid:
                # 驻留该标签页 root pane 的 agent 从存活名单移除
                st["started"] = [a for a in st.get("started", [])
                                 if a.get("pane") != t["root_pane"]]
            else:
                keep.append(t)
        st["created_tabs"] = keep
        save()
        sys.exit(0)

    if sub == "agent list":
        agents = [{"name": a["name"], "pane_id": a.get("pane", ""),
                   "workspace_id": ws_of(a.get("pane", ""))} for a in agent_list()]
        print(json.dumps({"result": {"agents": agents}}))
        sys.exit(0)

    if sub == "agent start":
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        pane = ""
        if "--pane" in argv:
            pane = argv[argv.index("--pane") + 1]
        st.setdefault("started", []).append({"name": argv[2], "pane": pane})
        save()
        sys.exit(0)

    if sub in ("agent get", "agent read", "agent prompt", "agent send-keys"):
        if len(argv) < 3 or not argv[2]:
            die("参数不全")
        if argv[2] not in [a["name"] for a in agent_list()]:
            # 从未成功 agent start 且不在 live_agents → 对齐真实 herdr 的 agent_not_found
            die("agent_not_found")
        if sub == "agent get":
            print(json.dumps({"result": {"agent": {"interactive_ready": True,
                                                   "agent_status": "idle"}}}))
        sys.exit(0)

    die("未支持的子命令：" + sub)


main()
'''


# ———————— 夹具 ————————

def make_stub(tmp):
    """fake herdr 桩：<临时目录>/bin/herdr（可执行），PATH 将前置该目录。"""
    bindir = tmp / "bin"
    bindir.mkdir()
    stub = bindir / "herdr"
    stub.write_text(FAKEHERDR_SOURCE, encoding="utf-8")
    stub.chmod(0o755)
    return bindir


def make_project(tmp, name="proj"):
    """假项目：agent-collab/templates/onboarding.md（仓库模板原文件）+
    agent-collab/scripts/team.sh（被测脚本副本），每个用例独立一份。"""
    proj = tmp / name
    collab = proj / "agent-collab"
    (collab / "templates").mkdir(parents=True)
    (collab / "scripts").mkdir()
    shutil.copyfile(ONBOARDING_SRC, collab / "templates" / "onboarding.md")
    shutil.copyfile(TEAM_SH_SRC, collab / "scripts" / "team.sh")
    return proj


def write_cfg(tmp, fields):
    """写桩配置文件（FAKEHERDR_CFG 指向 <临时目录>/herdr.json）。"""
    (tmp / "herdr.json").write_text(json.dumps(fields, ensure_ascii=False),
                                    encoding="utf-8")


def make_env(tmp, bindir, attach=None):
    """子进程环境显式构造：剔除全部 HERDR_*（构造式环境天然不含），PATH 前置
    桩目录，不继承调用方的其余环境变量；附着类用例经 attach 显式注入。"""
    env = {
        "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", os.defpath),
        "HOME": str(tmp),
        "LANG": "C.UTF-8",
        "FAKEHERDR_LOG": str(tmp / "herdr.log"),
        "FAKEHERDR_CFG": str(tmp / "herdr.json"),
    }
    if attach:
        env.update(attach)
    return env


def setup(tmp, name="proj", cfg=None, attach=None):
    """一键搭建夹具，返回 (假项目路径, 子进程环境)。"""
    bindir = make_stub(tmp)
    proj = make_project(tmp, name)
    write_cfg(tmp, cfg or {})
    return proj, make_env(tmp, bindir, attach)


def run_team(proj, env, args):
    """在假项目根目录执行被测脚本：argv 列表直接调用（不经 shell 字符串拼接），
    保证 --model ""、it's 这类取值原样到达。"""
    return subprocess.run(
        ["bash", "agent-collab/scripts/team.sh"] + args,
        cwd=str(proj), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace",   # 显式解码，不依赖调用方 locale
        timeout=120,
    )


# ———————— 调用日志读取与断言辅助 ————————

def load_log(tmp):
    """读取桩调用日志，返回每次调用的 argv 列表（首项为 herdr）。"""
    path = tmp / "herdr.log"
    out = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line)["argv"])
    return out


def creating_calls(log):
    """「创建类调用」：workspace create / pane split / tab create / agent start。"""
    return [a for a in log if len(a) >= 3 and tuple(a[1:3]) in CREATING_SUBS]


def calls_of(log, *sub):
    """按 argv 的子命令（两词）逐项比对，返回匹配的调用列表。"""
    return [a for a in log if len(a) >= 3 and tuple(a[1:3]) == sub]


def agent_start_argv(log):
    return calls_of(log, "agent", "start")


# ———————— 用例（每条用例一个函数、对应一个用例 ID） ————————

def case_UT_S02_04(tmp):
    """模型取值校验先于副作用：五种非法取值均 exit 2，GOAL/状态文件/桩无副作用。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    goal = proj / "agent-collab" / "GOAL.md"
    goal.write_text("GOAL-OLD", encoding="utf-8")
    base = ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"]
    bad_inputs = [["--model", ""], ["--model", "a b"], ["--model", "-x"],
                  ["--exec-model", "A,,B"], ["--exec-model", "A,-B"]]
    for extra in bad_inputs:
        r = run_team(proj, env, base + extra)
        assert r.returncode == 2, f"预期 exit 2，实得 {r.returncode}（输入：{extra}）"
        assert goal.read_text(encoding="utf-8") == "GOAL-OLD", \
            f"预期 GOAL.md 内容仍为 GOAL-OLD（校验先于写 GOAL.md），实际被改写（输入：{extra}）"
        assert not (proj / "agent-collab" / ".team-state.json").exists(), \
            f"预期状态文件不存在，实际出现（输入：{extra}）"
        assert creating_calls(load_log(tmp)) == [], \
            f"预期桩日志无创建类调用，实际出现（输入：{extra}）"


def case_UT_S02_25(tmp):
    """参数互斥与非法取值：三组输入均 exit 2、无创建类调用、无状态文件。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    base = ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"]
    bad_inputs = [["--pane", "wR:p1", "--workspace", "new"],
                  ["--workspace", "current", "--channel", "manual"],
                  ["--workspace", "foo"]]
    for extra in bad_inputs:
        r = run_team(proj, env, base + extra)
        assert r.returncode == 2, f"预期 exit 2，实得 {r.returncode}（输入：{extra}）"
        assert creating_calls(load_log(tmp)) == [], \
            f"预期桩日志无创建类调用，实际出现（输入：{extra}）"
        assert not (proj / "agent-collab" / ".team-state.json").exists(), \
            f"预期状态文件不存在，实际出现（输入：{extra}）"


def case_UT_S02_26(tmp):
    """auto 信道因 herdr 不可用降级手动清单且 --workspace current 时，输出附着提示。"""
    proj, env = setup(tmp, cfg={"server": "stopped"})   # 无 HERDR_*（构造式环境天然剔除）
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "auto",
                             "--workspace", "current", "--exec", "1"])
    assert r.returncode == 0, f"预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    assert "手动启动命令清单" in r.stdout, "预期标准输出含「手动启动命令清单」"
    assert "附着参数在手动清单下不生效" in r.stdout, "预期标准输出含「附着参数在手动清单下不生效」"
    assert creating_calls(load_log(tmp)) == [], "预期桩日志无创建类调用，实际出现"


CASES = [
    ("UT-S02-04", case_UT_S02_04),
    ("UT-S02-25", case_UT_S02_25),
    ("UT-S02-26", case_UT_S02_26),
]


# ———————— OpenLogos reporter（沿用 lint_skills.py 先例；按用例 ID 合并写入） ————————

def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_report(results):
    """运行结束时一次性合并：读现有文件 → 剔除自身 ID 的旧记录 → 追加本次记录 →
    原地覆写，保留其他脚本的记录。"""
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ours = {r["id"] for r in results}
    kept = []
    if RESULT_PATH.exists():
        for line in RESULT_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                kept.append(line)   # 损坏行原样保留
                continue
            if rec.get("id") not in ours:
                kept.append(line)
    with RESULT_PATH.open("w", encoding="utf-8") as f:
        for line in kept:
            f.write(line + "\n")
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    results = []
    any_fail = False
    for case_id, fn in CASES:
        tmp = Path(tempfile.mkdtemp(prefix="team-launch-"))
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
        rec = {"id": case_id, "scenario": SCENARIO, "status": "pass" if err is None else "fail",
               "duration_ms": round((time.monotonic() - started) * 1000), "timestamp": now()}
        if err is not None:
            rec["error"] = err
        results.append(rec)
        mark = "✓" if err is None else "✗"
        print(f"{mark} {case_id}" + (f" — {err}" if err else ""))
        any_fail = any_fail or err is not None
    write_report(results)
    print(f"回归 {len(CASES)} 条用例，结果已合并写入 {RESULT_PATH.relative_to(ROOT)}")
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
