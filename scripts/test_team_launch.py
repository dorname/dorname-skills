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
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# 入口把标准流重配置为 UTF-8（详细设计第 4 节）：环境显式设了 PYTHONIOENCODING=gbk 时，
# 标准流会跟随系统区域设置变 GBK；标准流被重定向成没有 reconfigure 方法的对象时安静跳过。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

ROOT = Path(__file__).resolve().parent.parent
TEAM_SH_SRC = ROOT / "skills" / "multiagent-loop-protocol" / "scripts" / "team.sh"
MALP_SRC = ROOT / "skills" / "multiagent-loop-protocol" / "scripts" / "malp"
ONBOARDING_SRC = ROOT / "skills" / "multiagent-loop-protocol" / "templates" / "onboarding.md"
SCENARIO = "S02"

# 「创建类调用」四类（测试规格「零、测试夹具与约定」）
CREATING_SUBS = (("workspace", "create"), ("pane", "split"),
                 ("tab", "create"), ("agent", "start"))

# —— fake herdr 桩源码：写入 <临时目录>/bin/herdr（可执行），经 FAKEHERDR_LOG /
#    FAKEHERDR_CFG 定位输入输出；计数器与运行态落在 <日志>.state ——
FAKEHERDR_SOURCE = r'''
# fake herdr 桩（仅测试夹具内使用）：行为由 FAKEHERDR_CFG 配置，
# 每次调用的完整 argv 逐条追加到 FAKEHERDR_LOG。
# 落盘为 herdr.py，经同目录的 bash 包装脚本 herdr 调起（Windows 上裸 #!/usr/bin/env python3
# 会落入商店占位桩；包装脚本以绝对路径调真实解释器，跨平台一致）。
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
    """fake herdr 桩：<临时目录>/bin/herdr（可执行 bash 包装脚本）+ 同目录 herdr.py
    （桩实现本体），PATH 将前置该目录。包装脚本以绝对路径调真实解释器——Windows 上
    裸 #!/usr/bin/env python3 会落入商店占位桩，路径经 to_posix_path 转 Git Bash 形态。"""
    bindir = tmp / "bin"
    bindir.mkdir()
    herdr_py = bindir / "herdr.py"
    herdr_py.write_text(FAKEHERDR_SOURCE, encoding="utf-8", newline="\n")
    py_posix = to_posix_path(sys.executable)
    src_posix = to_posix_path(herdr_py)
    stub = bindir / "herdr"
    stub.write_text(f"#!/usr/bin/env bash\nexec '{py_posix}' '{src_posix}' \"$@\"\n",
                    encoding="utf-8", newline="\n")
    stub.chmod(0o755)
    if os.name == "nt":
        # Windows 上 team.sh 的内嵌 Python 经 shutil.which("herdr")（按 PATHEXT）调桩——
        # 落 herdr.cmd 转发到 herdr.py（cmd 脚本须 CRLF；路径用 Windows 原生形态双引号包裹）
        cmd = bindir / "herdr.cmd"
        cmd.write_text(f'@echo off\r\n"{sys.executable}" "{herdr_py}" %*\r\n',
                       encoding="utf-8", newline="\r\n")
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
    env.update(win_base_env(tmp))   # Windows 上补 TEMP/TMP 与系统基础变量（POSIX 为空）
    if attach:
        env.update(attach)
    return env


def setup(tmp, name="proj", cfg=None, attach=None, goal=None, state=None):
    """一键搭建夹具，返回 (假项目路径, 子进程环境)。

    goal：预置 agent-collab/GOAL.md 内容；state：预置 agent-collab/.team-state.json
    （dict，按提案第 4 节 schema 构造）。"""
    bindir = make_stub(tmp)
    proj = make_project(tmp, name)
    write_cfg(tmp, cfg or {})
    if goal is not None:
        (proj / "agent-collab" / "GOAL.md").write_text(goal, encoding="utf-8")
    if state is not None:
        (proj / "agent-collab" / ".team-state.json").write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
    return proj, make_env(tmp, bindir, attach)


def run_team(proj, env, args):
    """在假项目根目录执行被测脚本：argv 列表直接调用（不经 shell 字符串拼接），
    保证 --model ""、it's 这类取值原样到达。"""
    return run_bash(
        ["bash", "agent-collab/scripts/team.sh"] + args,
        cwd=str(proj), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace",   # 显式解码，不依赖调用方 locale
        timeout=120,
    )   # run_bash 在 Windows 上换 find_bash() 绝对路径并按 MSYS2 规则构造命令行


def run_malp(proj, env, args):
    """在假项目根目录执行统一入口 malp team <args>：malp 按自身路径定位同目录 team.sh，
    cwd 为假项目根，不依赖假项目内存在 malp 副本。"""
    return run_bash(
        ["bash", str(MALP_SRC), "team"] + args,
        cwd=str(proj), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace",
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


def agent_names(log):
    """桩日志中每次 agent start 登记的名字（herdr agent start <名> … 的 argv[3]）。"""
    return [a[3] for a in agent_start_argv(log)]


def workspace_labels(log):
    """workspace create 调用的 --label 参数值列表。"""
    out = []
    for a in calls_of(log, "workspace", "create"):
        out.append(a[a.index("--label") + 1])
    return out


# herdr agent 名命名规则（提案第 6 节）
HERDR_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")

# 附着环境（测试规格「零」节）：HERDR_ENV=1、HERDR_WORKSPACE_ID=wR、HERDR_PANE_ID=wR:p1
ATTACH_ENV = {"HERDR_ENV": "1", "HERDR_WORKSPACE_ID": "wR", "HERDR_PANE_ID": "wR:p1"}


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


def _state_file(proj):
    return proj / "agent-collab" / ".team-state.json"


def case_UT_S02_11(tmp):
    """项目级命名派生与净化：三个目录名的项目段派生、截断与最终名字校验。"""
    cases = [
        ("Dorname.Skills",
         ["malp-dorname-skills-arch", "malp-dorname-skills-exec-1", "malp-dorname-skills-exec-2"]),
        ("2026proj",
         ["malp-p2026proj-arch", "malp-p2026proj-exec-1", "malp-p2026proj-exec-2"]),
        ("abcdefghijklmnopqrstuvwxyz0123",
         ["malp-abcdefghijklmnopqr-arch", "malp-abcdefghijklmnopqr-exec-1",
          "malp-abcdefghijklmnopqr-exec-2"]),
    ]
    for dirname, expected in cases:
        t = Path(tempfile.mkdtemp(prefix="team-launch-"))
        try:
            proj, env = setup(t, name=dirname, cfg={"server": "running"})
            r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "2"])
            assert r.returncode == 0, \
                f"预期 exit 0，实得 {r.returncode}（目录 {dirname}）；stderr：{r.stderr!r}"
            names = agent_names(load_log(t))
            assert names == expected, \
                f"预期 agent start 名字依次为 {expected}，实得 {names}（目录 {dirname}）"
            for n in names:
                assert HERDR_NAME_RE.match(n), \
                    f"预期名字 {n} 匹配 ^[a-z][a-z0-9_-]{{0,31}}$（目录 {dirname}）"
        finally:
            shutil.rmtree(t, ignore_errors=True)


def case_UT_S02_12(tmp):
    """--name-prefix 覆盖命名与净化判空（空串取 proj 之前判定）、工作区 label 不随前缀。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    # ① 前缀覆盖：名字用净化后的前缀段，工作区 label 仍为 malp-proj
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--name-prefix", "My_Team", "--exec", "1"])
    assert r.returncode == 0, f"预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    names = agent_names(load_log(tmp))
    assert names == ["malp-my_team-arch", "malp-my_team-exec-1"], \
        f"预期名字依次为 malp-my_team-arch、malp-my_team-exec-1，实得 {names}"
    assert workspace_labels(load_log(tmp)) == ["malp-proj"], \
        "预期工作区 label 仍为 malp-proj（不随 --name-prefix 变化）"
    # ② 前缀净化后为空：exit 2、无创建类调用
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={"server": "running"})
        r2 = run_team(proj2, env2, ["start", "--goal", "G", "--channel", "herdr",
                                    "--name-prefix", "***", "--exec", "1"])
        assert r2.returncode == 2, f"预期 exit 2，实得 {r2.returncode}；stderr：{r2.stderr!r}"
        assert creating_calls(load_log(t2)) == [], "预期桩日志无创建类调用（前缀净化后为空）"
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    # ③ 首字符非字母的前缀前置 p
    t3 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj3, env3 = setup(t3, cfg={"server": "running"})
        r3 = run_team(proj3, env3, ["start", "--goal", "G", "--channel", "herdr",
                                    "--name-prefix", "9x", "--exec", "1"])
        assert r3.returncode == 0, f"预期 exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
        assert agent_names(load_log(t3)) == ["malp-p9x-arch", "malp-p9x-exec-1"], \
            f"预期名字为 malp-p9x-arch、malp-p9x-exec-1，实得 {agent_names(load_log(t3))}"
    finally:
        shutil.rmtree(t3, ignore_errors=True)


def case_UT_S02_13(tmp):
    """撞名规则 2：目标名被其他团队占用——列出占用者与 pane，提示换前缀，无创建类调用。"""
    proj, env = setup(tmp, cfg={"server": "running",
                                "live_agents": [{"name": "malp-proj-arch", "pane": "wT:p1"}]})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
    assert r.returncode != 0, f"预期 exit 非 0，实得 {r.returncode}；stdout：{r.stdout!r}"
    assert "malp-proj-arch" in r.stderr, "预期标准错误含占用者名 malp-proj-arch"
    assert "wT:p1" in r.stderr, "预期标准错误含占用 pane wT:p1"
    assert "--name-prefix" in r.stderr, "预期标准错误含 --name-prefix 提示"
    assert creating_calls(load_log(tmp)) == [], "预期桩日志无创建类调用"


def case_UT_S02_14(tmp):
    """撞名规则 1：本仓库团队仍在运行（不比较目标名，换前缀同样拦截）。"""
    state = {
        "malp": "malp/v1", "mode": "attached", "project": "proj",
        "workspace_id": None, "anchor_pane": "wR:p1",
        "panes": ["wR:p2"], "tabs": [],
        "agents": [{"name": "malp-proj-arch", "role": "arch", "cli": "claude",
                    "model": None, "pane": "wR:p2"}],
        "started_at": "2026-12-09T00:00:00Z",
    }
    proj, env = setup(tmp, cfg={"server": "running",
                                "live_agents": [{"name": "malp-proj-arch", "pane": "wR:p2"}]},
                      state=state)
    state_path = _state_file(proj)
    before = state_path.read_bytes()
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--name-prefix", "other", "--exec", "1"])
    assert r.returncode != 0, f"预期 exit 非 0，实得 {r.returncode}；stdout：{r.stdout!r}"
    assert "malp-proj-arch" in r.stderr, "预期标准错误含状态文件记录的存活 agent 名"
    assert "wR:p2" in r.stderr, "预期标准错误含该 agent 的 pane"
    assert "team.sh stop" in r.stderr, "预期标准错误含 team.sh stop 提示"
    assert creating_calls(load_log(tmp)) == [], "预期桩日志无创建类调用"
    assert state_path.read_bytes() == before, "预期状态文件字节不变"


def case_UT_S02_15(tmp):
    """撞名规则 3：过期状态拒绝启动——列出残留 pane，提示先 stop，不自动关闭。"""
    state = {
        "malp": "malp/v1", "mode": "attached", "project": "proj",
        "workspace_id": None, "anchor_pane": "wR:p1",
        "panes": ["wR:p2", "wR:p3"], "tabs": [],
        "agents": [
            {"name": "malp-proj-arch", "role": "arch", "cli": "claude",
             "model": None, "pane": "wR:p2"},
            {"name": "malp-proj-exec-1", "role": "exec", "cli": "claude",
             "model": None, "pane": "wR:p3"},
        ],
        "started_at": "2026-12-09T00:00:00Z",
    }
    proj, env = setup(tmp, cfg={"server": "running", "live_agents": []}, state=state)
    state_path = _state_file(proj)
    before = state_path.read_bytes()
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
    assert r.returncode != 0, f"预期 exit 非 0，实得 {r.returncode}；stdout：{r.stdout!r}"
    assert "wR:p2" in r.stderr, "预期标准错误列出残留 pane wR:p2"
    assert "wR:p3" in r.stderr, "预期标准错误列出残留 pane wR:p3"
    assert "team.sh stop" in r.stderr, "预期标准错误含 team.sh stop 提示"
    log = load_log(tmp)
    assert creating_calls(log) == [], "预期桩日志无创建类调用"
    assert calls_of(log, "pane", "close") == [], "预期桩日志无 pane close（不自动关闭残留）"
    assert state_path.read_bytes() == before, "预期状态文件字节不变"


def case_UT_S02_16(tmp):
    """撞名规则 4：取存活名单失败时保守退出，无创建类调用。"""
    proj, env = setup(tmp, cfg={"server": "running", "fail": {"agent list": 1}})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
    assert r.returncode != 0, f"预期 exit 非 0，实得 {r.returncode}；stdout：{r.stdout!r}"
    assert creating_calls(load_log(tmp)) == [], "预期桩日志无创建类调用"


def case_UT_S02_19(tmp):
    """owned 模式启动与 stop：状态文件 schema 逐字段与关闭目标（现状回归）。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    log = load_log(tmp)
    creates = calls_of(log, "workspace", "create")
    assert len(creates) == 1, f"①预期 workspace create 恰 1 次，实得 {len(creates)} 次"
    assert creates[0][creates[0].index("--label") + 1] == "malp-proj", \
        f"①预期 workspace create 含 --label malp-proj，实得 {creates[0]}"
    state = json.loads(_state_file(proj).read_text(encoding="utf-8"))
    assert state["mode"] == "owned", f"①预期状态文件 mode 为 owned，实得 {state.get('mode')!r}"
    assert state["workspace_id"] == "w1", \
        f"①预期 workspace_id 等于创建返回值 w1，实得 {state.get('workspace_id')!r}"
    assert "anchor_pane" not in state or state["anchor_pane"] == "", \
        f"①预期 anchor_pane 缺省或为空，实得 {state.get('anchor_pane')!r}"
    assert len(state["agents"]) == 2, f"①预期 agents 含 2 项，实得 {len(state.get('agents', []))}"
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"②预期 stop exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    closes = calls_of(load_log(tmp), "workspace", "close")
    assert len(closes) == 1 and closes[0][3] == "w1", \
        f"②预期 workspace close 恰 1 次且目标为该 workspace_id w1，实得 {closes}"
    assert not _state_file(proj).exists(), "②预期状态文件已删除"


def case_UT_S02_21(tmp):
    """无状态文件时 stop 回退按 label 查找（现状回归）。"""
    proj, env = setup(tmp, cfg={"server": "running",
                                "workspaces": [{"workspace_id": "w9", "label": "malp-proj"}]})
    r = run_team(proj, env, ["stop"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    closes = calls_of(load_log(tmp), "workspace", "close")
    assert len(closes) == 1 and closes[0][3] == "w9", \
        f"①预期 workspace close w9 恰 1 次，实得 {closes}"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={"server": "running", "workspaces": []})
        r2 = run_team(proj2, env2, ["stop"])
        assert r2.returncode == 0, f"②预期 exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
        assert calls_of(load_log(t2), "workspace", "close") == [], "②预期无 workspace close"
    finally:
        shutil.rmtree(t2, ignore_errors=True)


def case_UT_S02_23(tmp):
    """owned 模式失败回滚：按状态文件记录关闭本次工作区并删除状态文件（现状回归）。"""
    proj, env = setup(tmp, cfg={"server": "running", "fail": {"agent prompt": 2}})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
    assert r.returncode != 0, f"预期 exit 非 0，实得 {r.returncode}；stdout：{r.stdout!r}"
    closes = calls_of(load_log(tmp), "workspace", "close")
    assert len(closes) == 1 and closes[0][3] == "w1", \
        f"预期 workspace close 恰 1 次且目标为本次创建的工作区 w1，实得 {closes}"
    assert not _state_file(proj).exists(), "预期状态文件已删除"


def case_UT_S02_24(tmp):
    """GOAL 复用：--goal 省略不改写并回显提示；无文件 exit 2；显式 --goal 维持覆盖。"""
    goal_md = "# 目标\n\nGOAL-OLD\n\n# 约束\n\nGOAL-CUSTOM\n\n（x 由 team.sh 写入）\n"
    proj, env = setup(tmp, cfg={}, goal=goal_md)
    goal_path = proj / "agent-collab" / "GOAL.md"
    before = goal_path.read_bytes()
    r = run_team(proj, env, ["start", "--channel", "manual", "--exec", "1"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    assert "复用已有 GOAL.md" in r.stdout, "①预期标准输出含「复用已有 GOAL.md」"
    assert "修改目标请显式 --goal" in r.stdout, "①预期标准输出含「修改目标请显式 --goal」"
    assert "GOAL-OLD" in r.stdout, "①预期标准输出回显「# 目标」段首行 GOAL-OLD"
    assert goal_path.read_bytes() == before, "①预期 GOAL.md 字节不变"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={})
        r2 = run_team(proj2, env2, ["start", "--channel", "manual", "--exec", "1"])
        assert r2.returncode == 2, f"②预期 exit 2，实得 {r2.returncode}"
        assert not (proj2 / "agent-collab" / "GOAL.md").exists(), "②预期不产生 GOAL.md"
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    t3 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj3, env3 = setup(t3, cfg={}, goal=goal_md)
        r3 = run_team(proj3, env3, ["start", "--goal", "NEW", "--channel", "manual", "--exec", "1"])
        assert r3.returncode == 0, f"③预期 exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
        content = (proj3 / "agent-collab" / "GOAL.md").read_text(encoding="utf-8")
        assert "NEW" in content, "③预期 GOAL.md 被覆盖写入且含 NEW"
    finally:
        shutil.rmtree(t3, ignore_errors=True)


def case_ST_S02_03(tmp):
    """场景：换前缀重启被拦截，stop 后可重启（同一夹具按序多步）。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    r1 = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                              "--name-prefix", "a", "--exec", "1"])
    assert r1.returncode == 0, f"①预期 exit 0，实得 {r1.returncode}；stderr：{r1.stderr!r}"
    r2 = run_team(proj, env, ["start", "--name-prefix", "b", "--channel", "herdr", "--exec", "1"])
    assert r2.returncode != 0, f"②预期 exit 非 0，实得 {r2.returncode}；stdout：{r2.stdout!r}"
    assert "team.sh stop" in r2.stderr, "②预期标准错误含 team.sh stop"
    log = load_log(tmp)
    last_al = max(i for i, a in enumerate(log)
                  if len(a) >= 3 and tuple(a[1:3]) == ("agent", "list"))
    after = [a for i, a in enumerate(log)
             if i > last_al and len(a) >= 3 and tuple(a[1:3]) in CREATING_SUBS]
    assert after == [], "②预期最后一次 agent list 之后的创建类调用为 0"
    r3 = run_team(proj, env, ["stop"])
    assert r3.returncode == 0, f"③预期 stop exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
    closes = calls_of(load_log(tmp), "workspace", "close")
    assert len(closes) == 1, f"③预期 workspace close 恰 1 次，实得 {len(closes)} 次"
    r4 = run_team(proj, env, ["start", "--name-prefix", "b", "--channel", "herdr", "--exec", "1"])
    assert r4.returncode == 0, f"④预期 exit 0，实得 {r4.returncode}；stderr：{r4.stderr!r}"
    starts = agent_start_argv(load_log(tmp))
    assert [a[3] for a in starts[-2:]] == ["malp-b-arch", "malp-b-exec-1"], \
        f"④预期 agent start 名字为 malp-b-arch、malp-b-exec-1，实得 {[a[3] for a in starts[-2:]]}"
    labels = workspace_labels(load_log(tmp))
    assert len(labels) == 2 and labels[-1] == "malp-proj", \
        f"④预期工作区 label 仍为 malp-proj（全程共 2 次 create），实得 {labels}"


def _agent_start_tails(log):
    """每条 agent start 的末尾三项（模型透传段）与 --kind/--pane 值。"""
    out = []
    for a in agent_start_argv(log):
        kind = a[a.index("--kind") + 1] if "--kind" in a else None
        pane = a[a.index("--pane") + 1] if "--pane" in a else None
        out.append({"tail": tuple(a[-3:]), "has_ddash": "--" in a, "kind": kind, "pane": pane})
    return out


def case_UT_S02_01(tmp):
    """按角色模型透传到 herdr：arch/exec 末尾 -- --model <值>，轮流与承载 pane。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--arch-model", "A", "--exec-model", "B,C", "--exec", "3"])
    assert r.returncode == 0, f"预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    starts = agent_start_argv(load_log(tmp))
    assert len(starts) == 4, f"预期桩日志恰 4 条 agent start，实得 {len(starts)} 条"
    assert [a[3] for a in starts] == ["malp-proj-arch", "malp-proj-exec-1",
                                      "malp-proj-exec-2", "malp-proj-exec-3"], \
        f"预期 agent 名依次为 malp-proj-arch/exec-1/2/3，实得 {[a[3] for a in starts]}"
    tails = _agent_start_tails(load_log(tmp))
    expected_tails = [("--", "--model", "A"), ("--", "--model", "B"),
                      ("--", "--model", "C"), ("--", "--model", "B")]
    got_tails = [t["tail"] for t in tails]
    assert got_tails == expected_tails, \
        f"预期 4 条 agent start 末尾三项依次为 {expected_tails}，实得 {got_tails}"
    for t in tails:
        assert t["kind"] == "claude", f"预期每条均含 --kind claude，实得 {t['kind']!r}"
    got_panes = [t["pane"] for t in tails]
    assert got_panes == ["w1:p1", "w1:p2", "w1:p3", "w1:p4"], \
        f"预期 --pane 取各自的承载 pane id（w1:p1～p4），实得 {got_panes}"


def case_UT_S02_02(tmp):
    """全体缺省与按角色继承：--model 缺省、--arch-model 覆盖、不传时无 -- 段（现状回归）。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--model", "X", "--exec", "2"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    tails = [t["tail"] for t in _agent_start_tails(load_log(tmp))]
    assert tails == [("--", "--model", "X")] * 3, \
        f"①预期架构师与 2 个执行末尾三项均为 -- --model X，实得 {tails}"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={"server": "running"})
        r2 = run_team(proj2, env2, ["start", "--goal", "G", "--channel", "herdr",
                                    "--model", "X", "--arch-model", "Y", "--exec", "1"])
        assert r2.returncode == 0, f"②预期 exit 0，实得 {r2.returncode}"
        tails2 = [t["tail"] for t in _agent_start_tails(load_log(t2))]
        assert tails2 == [("--", "--model", "Y"), ("--", "--model", "X")], \
            f"②预期架构师末尾 --model Y、执行末尾 --model X，实得 {tails2}"
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    t3 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj3, env3 = setup(t3, cfg={"server": "running"})
        r3 = run_team(proj3, env3, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
        assert r3.returncode == 0, f"③预期 exit 0，实得 {r3.returncode}"
        for a in agent_start_argv(load_log(t3)):
            assert "--" not in a, \
                f"③预期不传模型时 agent start 的 argv 不含 -- 段（现状回归），实得 {a}"
    finally:
        shutil.rmtree(t3, ignore_errors=True)


def case_UT_S02_03(tmp):
    """含特殊字符的模型名单参数透传：不拆分、不二次转义。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--arch-model", "ccs-x--m[1M]", "--exec-model", "it's", "--exec", "1"])
    assert r.returncode == 0, f"预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    starts = agent_start_argv(load_log(tmp))
    assert len(starts) == 2, f"预期两条 agent start，实得 {len(starts)} 条"
    for a, expected in zip(starts, ["ccs-x--m[1M]", "it's"]):
        i = a.index("--model")
        assert len(a) - (i + 1) == 1, \
            f"预期 --model 之后恰为一项（位于命令行末尾），实得 {a[i + 1:]}"
        assert a[i + 1] == expected, \
            f"预期 --model 值逐字等于 {expected!r}（未拆分未转义），实得 {a[i + 1]!r}"


def case_UT_S02_05(tmp):
    """手动清单拼接模型参数：POSIX 单引号转义；不传模型时不含 --model（现状回归）。"""
    proj, env = setup(tmp, cfg={})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "manual",
                             "--arch-model", "glm-5.4[1M]", "--exec-model", "it's", "--exec", "1"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    assert "claude --model 'glm-5.4[1M]' " in r.stdout, \
        f"①预期架构师命令含 claude --model 'glm-5.4[1M]' ，实得 {r.stdout!r}"
    assert "--model 'it'\\''s'" in r.stdout, \
        f"①预期执行命令含 --model 'it'\\''s'（POSIX 单引号转义），实得 {r.stdout!r}"
    assert load_log(tmp) == [], "①预期整份桩日志为空（两次均无桩调用）"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={})
        r2 = run_team(proj2, env2, ["start", "--goal", "G", "--channel", "manual", "--exec", "1"])
        assert r2.returncode == 0, f"②预期 exit 0，实得 {r2.returncode}"
        assert "--model" not in r2.stdout, "②预期输出不含 --model（现状回归）"
        assert load_log(t2) == [], "②预期整份桩日志为空（两次均无桩调用）"
    finally:
        shutil.rmtree(t2, ignore_errors=True)


def case_UT_S02_06(tmp):
    """--cmd-template 的 {model} 占位：展开、空串与「模型参数未生效」提示。"""
    proj, env = setup(tmp, cfg={})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "manual",
                             "--cmd-template", 'claude {model} "{prompt}"',
                             "--arch-model", "A", "--exec", "1"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    assert "claude --model 'A' \"" in r.stdout, \
        f"①预期输出含 claude --model 'A' \"，实得 {r.stdout!r}"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={})
        r2 = run_team(proj2, env2, ["start", "--goal", "G", "--channel", "manual",
                                    "--cmd-template", 'claude {model} "{prompt}"', "--exec", "1"])
        assert r2.returncode == 0, f"②预期 exit 0，实得 {r2.returncode}"
        assert 'claude "' in r2.stdout, \
            f"②预期 {r'{model}'} 展开为空串后输出含 claude \"，实得 {r2.stdout!r}"
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    t3 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj3, env3 = setup(t3, cfg={})
        r3 = run_team(proj3, env3, ["start", "--goal", "G", "--channel", "manual",
                                    "--cmd-template", 'claude "{prompt}"',
                                    "--arch-model", "A", "--exec", "1"])
        assert r3.returncode == 0, f"③预期 exit 0，实得 {r3.returncode}"
        assert "模型参数未生效" in (r3.stdout + r3.stderr), \
            f"③预期输出含「模型参数未生效」，实得 stdout={r3.stdout!r} stderr={r3.stderr!r}"
    finally:
        shutil.rmtree(t3, ignore_errors=True)


def case_UT_S02_07(tmp):
    """附着加分屏的调用序列与锚点保护（订正后：3 次分屏，锚点永不占用）。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2}, attach=ATTACH_ENV)
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "split", "--exec", "2"])
    assert r.returncode == 0, f"预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    log = load_log(tmp)
    assert calls_of(log, "workspace", "create") == [], "预期无 workspace create"
    splits = calls_of(log, "pane", "split")
    assert len(splits) == 3, \
        f"预期 pane split 恰 3 次（架构师 1 格加执行 2 格），实得 {len(splits)} 次"
    assert [a[3] for a in splits] == ["wR:p1", "wR:p2", "wR:p3"], \
        f"预期 3 次 pane split 目标依次为 wR:p1、wR:p2、wR:p3，实得 {[a[3] for a in splits]}"
    for a in splits:
        assert a[a.index("--direction") + 1] == "down", \
            f"预期 pane split 含 --direction down，实得 {a}"
        assert "--no-focus" in a, f"预期 pane split 含 --no-focus，实得 {a}"
    panes = [a[a.index("--pane") + 1] for a in agent_start_argv(log)]
    assert panes == ["wR:p2", "wR:p3", "wR:p4"], \
        f"预期架构师 --pane wR:p2、执行依次 wR:p3、wR:p4，实得 {panes}"
    assert "wR:p1" not in panes, "预期锚点 wR:p1 从未出现在任何 --pane"


def case_UT_S02_17(tmp):
    """attached 模式 stop 只关自建 pane（订正后：3 次逆序关闭，锚点不关）。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2}, attach=ATTACH_ENV)
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "split", "--exec", "2"])
    assert r.returncode == 0, f"预期启动 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"预期 stop exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    closes = [a[3] for a in calls_of(load_log(tmp), "pane", "close")]
    assert closes == ["wR:p4", "wR:p3", "wR:p2"], \
        f"预期 pane close 恰 3 次且目标依次逆序为 wR:p4、wR:p3、wR:p2，实得 {closes}"
    assert calls_of(load_log(tmp), "workspace", "close") == [], "预期无 workspace close"
    assert "wR:p1" not in closes, "预期无任何以锚点 wR:p1 为目标的关闭"
    assert not _state_file(proj).exists(), "预期状态文件已删除"


def case_UT_S02_20(tmp):
    """stop 对已失效 pane 的容错（订正后：首个失败后其余 pane 仍逐个尝试，共 3 次）。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2}, attach=ATTACH_ENV)
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "split", "--exec", "2"])
    assert r.returncode == 0, f"预期启动 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    write_cfg(tmp, {"server": "running", "fail": {"pane close": 1}})   # 完成启动后注入首个 close 失败
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"预期 stop exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    closes = calls_of(load_log(tmp), "pane", "close")
    assert len(closes) == 3, \
        f"预期 pane close 共 3 次（首个失败后其余 pane 仍逐个尝试关闭），实得 {len(closes)} 次"
    assert "跳过" in (r2.stdout + r2.stderr), \
        f"预期标准输出或标准错误含跳过提示，实得 stdout={r2.stdout!r} stderr={r2.stderr!r}"
    assert not _state_file(proj).exists(), "预期状态文件已删除"


def case_UT_S02_08(tmp):
    """附着加标签页布局：无 workspace create / pane split，tab create 带 --no-focus，状态记录 tabs。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2, "next_tab_no": 2},
                      attach=ATTACH_ENV)
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "tab", "--exec", "1"])
    assert r.returncode == 0, f"预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    log = load_log(tmp)
    assert calls_of(log, "workspace", "create") == [], "预期无 workspace create"
    assert calls_of(log, "pane", "split") == [], "预期无 pane split"
    tabs = calls_of(log, "tab", "create")
    assert len(tabs) == 2, f"预期 tab create 恰 2 次，实得 {len(tabs)} 次"
    for a in tabs:
        assert a[a.index("--workspace") + 1] == "wR", f"预期 tab create 均含 --workspace wR，实得 {a}"
        assert "--no-focus" in a, f"预期 tab create 均含 --no-focus，实得 {a}"
    panes = [a[a.index("--pane") + 1] for a in agent_start_argv(log)]
    assert panes == ["wR:p2", "wR:p3"], \
        f"预期架构师与执行的 --pane 分别为两次返回的 root pane wR:p2、wR:p3，实得 {panes}"
    state = json.loads(_state_file(proj).read_text(encoding="utf-8"))
    assert state["mode"] == "attached", f"预期状态文件 mode 为 attached，实得 {state.get('mode')!r}"
    assert state["anchor_pane"] == "wR:p1", \
        f"预期状态文件 anchor_pane 为锚点 wR:p1，实得 {state.get('anchor_pane')!r}"
    assert state["tabs"] == ["wR:t2", "wR:t3"], \
        f"预期状态文件 tabs 依次为 wR:t2、wR:t3，实得 {state.get('tabs')!r}"


def case_UT_S02_09(tmp):
    """锚点解析顺序与拒绝回落：环境缺失 exit 2 并提示改用；显式 --pane 生效。"""
    proj, env = setup(tmp, cfg={"server": "running"})
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "split", "--exec", "1"])
    assert r.returncode == 2, f"①预期 exit 2，实得 {r.returncode}"
    assert "--pane" in r.stderr or "--workspace new" in r.stderr, \
        f"①预期标准错误含 --pane 或 --workspace new 改用提示，实得 {r.stderr!r}"
    assert creating_calls(load_log(tmp)) == [], "①预期桩日志无创建类调用"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={"server": "running"},
                            attach={"HERDR_PANE_ID": "wR:p1"})   # 无 HERDR_ENV，不算附着环境
        r2 = run_team(proj2, env2, ["start", "--goal", "G", "--channel", "herdr",
                                    "--workspace", "current", "--layout", "split", "--exec", "1"])
        assert r2.returncode == 2, f"②预期 exit 2，实得 {r2.returncode}"
        assert "--pane" in r2.stderr or "--workspace new" in r2.stderr, \
            f"②预期标准错误含改用提示，实得 {r2.stderr!r}"
        assert creating_calls(load_log(t2)) == [], "②预期桩日志无创建类调用"
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    t3 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj3, env3 = setup(t3, cfg={"server": "running"})
        r3 = run_team(proj3, env3, ["start", "--goal", "G", "--channel", "herdr",
                                    "--workspace", "current", "--pane", "wX:p9",
                                    "--layout", "split", "--exec", "1"])
        assert r3.returncode == 0, f"③预期 exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
        splits = calls_of(load_log(t3), "pane", "split")
        assert splits and splits[0][3] == "wX:p9", \
            f"③预期第 1 次 pane split 的目标为显式锚点 wX:p9，实得 {splits}"
    finally:
        shutil.rmtree(t3, ignore_errors=True)


def case_UT_S02_10(tmp):
    """附着加标签页的工作区解析：pane get 先于 tab create；解析失败 exit 2 且无资源创建。"""
    proj, env = setup(tmp, cfg={"server": "running", "pane_workspace": {"wQ:p3": "wQ"}},
                      attach={"HERDR_ENV": "1", "HERDR_PANE_ID": "wQ:p3"})   # 无 HERDR_WORKSPACE_ID
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "tab", "--exec", "1"])
    assert r.returncode == 0, f"①预期 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    log = load_log(tmp)
    pg = calls_of(log, "pane", "get")
    tc = calls_of(log, "tab", "create")
    assert pg, "①预期日志含 pane get 调用"
    assert tc, "①预期日志含 tab create 调用"
    assert pg[0][3] == "wQ:p3", f"①预期 pane get 的目标为锚点 wQ:p3，实得 {pg[0]}"
    i_pg = next(i for i, a in enumerate(log) if a[1:3] == ["pane", "get"])
    i_tc = next(i for i, a in enumerate(log) if a[1:3] == ["tab", "create"])
    assert i_pg < i_tc, "①预期日志中 pane get 先于 tab create"
    assert any(a[a.index("--workspace") + 1] == "wQ" for a in tc), \
        "①预期 tab create --workspace wQ（解析出的工作区 id）"
    t2 = Path(tempfile.mkdtemp(prefix="team-launch-"))
    try:
        proj2, env2 = setup(t2, cfg={"server": "running", "pane_workspace": {"wQ:p3": "wQ"},
                                     "fail": {"pane get": 1}},
                            attach={"HERDR_ENV": "1", "HERDR_PANE_ID": "wQ:p3"})
        r2 = run_team(proj2, env2, ["start", "--goal", "G", "--channel", "herdr",
                                    "--workspace", "current", "--layout", "tab", "--exec", "1"])
        assert r2.returncode == 2, f"②预期 exit 2，实得 {r2.returncode}"
        log2 = load_log(t2)
        assert calls_of(log2, "tab", "create") == [], "②预期无 tab create"
        assert agent_start_argv(log2) == [], "②预期无 agent start"
    finally:
        shutil.rmtree(t2, ignore_errors=True)


def case_UT_S02_22(tmp):
    """attached 模式失败回滚：逆序关闭已创建 pane，不关锚点、不关工作区、删除状态文件。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2,
                                "fail": {"agent start": 2}}, attach=ATTACH_ENV)
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "split", "--exec", "2"])
    assert r.returncode != 0, f"预期 exit 非 0，实得 {r.returncode}；stdout：{r.stdout!r}"
    log = load_log(tmp)
    targets = [a[3] for a in calls_of(log, "pane", "close")]
    assert set(targets) == {"wR:p2", "wR:p3"}, \
        f"预期失败前已创建的 pane 均被 pane close（至少含 wR:p2），实得 {targets}"
    assert calls_of(log, "workspace", "close") == [], "预期无 workspace close"
    assert "wR:p1" not in targets, "预期无以锚点 wR:p1 为目标的关闭"
    assert not _state_file(proj).exists(), "预期状态文件已删除"


def case_ST_S02_02(tmp):
    """场景：独立工作区启动后换模型附着重启（owned → stop → attached）。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2}, attach=ATTACH_ENV)
    goal_path = proj / "agent-collab" / "GOAL.md"
    r1 = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                              "--arch-model", "A1", "--exec", "1"])
    assert r1.returncode == 0, f"①预期 exit 0，实得 {r1.returncode}；stderr：{r1.stderr!r}"
    tails1 = [t["tail"] for t in _agent_start_tails(load_log(tmp))]
    assert tails1[0] == ("--", "--model", "A1"), \
        f"①预期架构师 agent start 末尾为 -- --model A1，实得 {tails1[0]}"
    after1 = goal_path.read_bytes()
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"②预期 stop exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    assert calls_of(load_log(tmp), "workspace", "close"), "②预期 owned stop 关闭工作区"
    r3 = run_team(proj, env, ["start", "--channel", "herdr", "--workspace", "current",
                              "--layout", "split", "--arch-model", "A2",
                              "--exec-model", "B", "--exec", "1"])
    assert r3.returncode == 0, f"③预期 exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
    assert "本仓库团队仍在运行" not in r3.stderr, "③预期无撞名报错"
    tails = [tuple(a[-3:]) for a in agent_start_argv(load_log(tmp))]
    assert tails[-2] == ("--", "--model", "A2"), \
        f"③预期架构师末尾为 -- --model A2，实得 {tails[-2]}"
    assert tails[-1] == ("--", "--model", "B"), \
        f"③预期执行末尾为 -- --model B，实得 {tails[-1]}"
    state = json.loads(_state_file(proj).read_text(encoding="utf-8"))
    assert state["mode"] == "attached", f"③预期状态文件 mode 为 attached，实得 {state.get('mode')!r}"
    assert goal_path.read_bytes() == after1, "③预期 GOAL.md 字节不变（--goal 复用）"


def case_UT_S02_18(tmp):
    """attached 加标签页模式 stop：逆序 tab close，零 pane close、零 workspace close。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2, "next_tab_no": 2},
                      attach=ATTACH_ENV)
    r = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                             "--workspace", "current", "--layout", "tab", "--exec", "1"])
    assert r.returncode == 0, f"预期启动 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"预期 stop exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    log = load_log(tmp)
    closes = calls_of(log, "tab", "close")
    assert [a[3] for a in closes] == ["wR:t3", "wR:t2"], \
        f"预期 tab close 恰 2 次且目标依次逆序为 wR:t3、wR:t2，实得 {[a[3] for a in closes]}"
    assert calls_of(log, "workspace", "close") == [], "预期无 workspace close"
    assert calls_of(log, "pane", "close") == [], "预期无 pane close（tab 布局）"
    assert not _state_file(proj).exists(), "预期状态文件已删除"


def case_ST_S02_01(tmp):
    """主路径：当前窗口分屏加按角色模型端到端（启动 → stop 完整链路）。"""
    goal_md = "# 目标\n\nGOAL-CUSTOM\n\n# 约束\n\n无\n\n（x 由 team.sh 写入）\n"
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2},
                      attach=ATTACH_ENV, goal=goal_md)
    goal_path = proj / "agent-collab" / "GOAL.md"
    before = goal_path.read_bytes()
    r = run_team(proj, env, ["start", "--channel", "herdr", "--workspace", "current",
                             "--layout", "split", "--arch-model", "A",
                             "--exec-model", "B,C", "--exec", "2"])
    assert r.returncode == 0, f"预期启动 exit 0，实得 {r.returncode}；stderr：{r.stderr!r}"
    log = load_log(tmp)
    # 桩日志编排序列：对整份桩日志逐项比对（条目 #15 H3 还原；显式 herdr 信道不再探查 status
    # server，首项即 agent list，与测试规格该行一致）
    seq = [(a[1], a[2]) for a in log]
    expected_seq = [("agent", "list"),
                    ("pane", "split"), ("agent", "start"), ("agent", "get"), ("agent", "prompt"),
                    ("pane", "split"), ("agent", "start"), ("agent", "get"), ("agent", "prompt"),
                    ("pane", "split"), ("agent", "start"), ("agent", "get"), ("agent", "prompt")]
    assert seq == expected_seq, f"预期桩日志编排序列 {expected_seq}，实得 {seq}"
    splits = calls_of(log, "pane", "split")
    assert [a[3] for a in splits] == ["wR:p1", "wR:p2", "wR:p3"], \
        f"预期 3 次 pane split 目标依次为锚点与上一个新建 pane，实得 {[a[3] for a in splits]}"
    starts = agent_start_argv(log)
    assert [a[a.index("--pane") + 1] for a in starts] == ["wR:p2", "wR:p3", "wR:p4"], \
        "预期架构师与执行的 --pane 依次为各自新建 pane wR:p2/p3/p4"
    assert [tuple(a[-3:]) for a in starts] == [("--", "--model", "A"),
                                               ("--", "--model", "B"),
                                               ("--", "--model", "C")], \
        "预期三条 agent start 末尾依次为 -- --model A / B / C"
    assert calls_of(log, "workspace", "create") == [], "预期全程无 workspace create"
    assert "（claude · A）" in r.stdout, "预期标准输出含（claude · A）就绪回显"
    state = json.loads(_state_file(proj).read_text(encoding="utf-8"))
    assert state["mode"] == "attached", f"预期状态文件 mode 为 attached，实得 {state.get('mode')!r}"
    assert state["anchor_pane"] == "wR:p1", \
        f"预期状态文件 anchor_pane 为 wR:p1，实得 {state.get('anchor_pane')!r}"
    assert state["panes"] == ["wR:p2", "wR:p3", "wR:p4"], \
        f"预期状态文件 panes 依次为 wR:p2、wR:p3、wR:p4，实得 {state.get('panes')!r}"
    agents = state.get("agents") or []
    assert len(agents) == 3, f"预期状态文件 agents 含 3 项，实得 {len(agents)}"
    for ag in agents:
        assert set(ag) >= {"name", "role", "cli", "model", "pane"}, \
            f"预期 agents 每项 name/role/cli/model/pane 齐全，实得 {sorted(ag)}"
    assert [ag["model"] for ag in agents] == ["A", "B", "C"], \
        f"预期 agents 的实际生效模型依次为 A、B、C，实得 {[ag.get('model') for ag in agents]}"
    assert goal_path.read_bytes() == before, "预期 GOAL.md 字节不变（--goal 省略复用）"
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"预期 stop exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    closes = [a[3] for a in calls_of(load_log(tmp), "pane", "close")]
    assert closes == ["wR:p4", "wR:p3", "wR:p2"], \
        f"预期 stop 后 pane close 恰 3 次且逆序为 wR:p4、wR:p3、wR:p2，实得 {closes}"
    assert calls_of(load_log(tmp), "workspace", "close") == [], "预期无 workspace close"
    assert not _state_file(proj).exists(), "预期状态文件已删除"


def case_UT_S02_27(tmp):
    """AI 可查询团队状态：malp team status 输出机器可解析 JSON，字段与状态文件一致。"""
    proj, env = setup(tmp, cfg={"server": "running"}, attach=ATTACH_ENV)
    r1 = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                              "--workspace", "current", "--layout", "split", "--exec", "1"])
    assert r1.returncode == 0, f"启动预期 exit 0，实得 {r1.returncode}；stderr：{r1.stderr!r}"
    r2 = run_malp(proj, env, ["status"])
    assert r2.returncode == 0, f"status 预期 exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    status = json.loads(r2.stdout)
    state = json.loads(_state_file(proj).read_text(encoding="utf-8"))
    for k in ("mode", "anchor_pane", "workspace_id", "agents"):
        assert k in status, f"status JSON 应含 {k}：{status}"
        assert status[k] == state[k], f"status.{k} 应与状态文件一致：{status[k]} != {state[k]}"
    assert len(status["agents"]) == 2, f"agents 应为 2 项：{status['agents']}"


def case_UT_S02_28(tmp):
    """AI 可停止当前团队：malp team stop 调用 team.sh stop，状态文件删除并输出关闭 agent 名。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2}, attach=ATTACH_ENV)
    r1 = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                              "--workspace", "current", "--layout", "split", "--exec", "1"])
    assert r1.returncode == 0, f"启动预期 exit 0，实得 {r1.returncode}；stderr：{r1.stderr!r}"
    r2 = run_malp(proj, env, ["stop"])
    assert r2.returncode == 0, f"stop 预期 exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    assert not _state_file(proj).exists(), "stop 后状态文件应已删除"
    assert "malp-proj-arch" in r2.stdout, f"stop 输出应含 malp-proj-arch：{r2.stdout!r}"
    assert "malp-proj-exec-1" in r2.stdout, f"stop 输出应含 malp-proj-exec-1：{r2.stdout!r}"
    closes = [a[3] for a in calls_of(load_log(tmp), "pane", "close")]
    assert closes == ["wR:p3", "wR:p2"], f"pane close 应逆序关闭自建 pane：{closes}"


def case_UT_S02_29(tmp):
    """AI 可重启当前团队：stop 后保留 .last，malp team restart 复用参数重新拉起。"""
    proj, env = setup(tmp, cfg={"server": "running"}, attach=ATTACH_ENV)
    goal_path = proj / "agent-collab" / "GOAL.md"
    r1 = run_team(proj, env, ["start", "--goal", "G", "--channel", "herdr", "--exec", "1"])
    assert r1.returncode == 0, f"①启动预期 exit 0，实得 {r1.returncode}；stderr：{r1.stderr!r}"
    before = goal_path.read_bytes()
    r2 = run_team(proj, env, ["stop"])
    assert r2.returncode == 0, f"②stop 预期 exit 0，实得 {r2.returncode}；stderr：{r2.stderr!r}"
    assert not _state_file(proj).exists(), "②状态文件应已删除"
    assert (proj / "agent-collab" / ".team-state.json.last").exists(), ".last 应存在"
    r3 = run_malp(proj, env, ["restart"])
    assert r3.returncode == 0, f"③restart 预期 exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
    assert _state_file(proj).exists(), "③状态文件应已重建"
    state = json.loads(_state_file(proj).read_text(encoding="utf-8"))
    assert state["mode"] == "owned", f"③mode 应与上次一致为 owned：{state.get('mode')!r}"
    assert state.get("anchor_pane") in (None, "", []), f"③anchor_pane 应与 owned 模式一致：{state.get('anchor_pane')!r}"
    assert len(state["agents"]) == 2, f"③agents 应为 2 项：{state.get('agents')}"
    assert [a["name"] for a in state["agents"]] == ["malp-proj-arch", "malp-proj-exec-1"], \
        f"③agent 名应与上次一致：{[a.get('name') for a in state.get('agents', [])]}"
    assert goal_path.read_bytes() == before, "③GOAL.md 应复用不写"


def case_ST_S02_05(tmp):
    """AI 代理端到端：malp team start/status/stop/status 完整释放格子。"""
    proj, env = setup(tmp, cfg={"server": "running", "next_pane_no": 2}, attach=ATTACH_ENV)
    r1 = run_malp(proj, env, ["start", "--goal", "G", "--channel", "herdr",
                              "--workspace", "current", "--layout", "split", "--exec", "1"])
    assert r1.returncode == 0, f"①start 预期 exit 0，实得 {r1.returncode}；stderr：{r1.stderr!r}"
    log_after_start = load_log(tmp)
    assert calls_of(log_after_start, "workspace", "create") == [], "①attached 模式不应创建 workspace"
    assert len(calls_of(log_after_start, "pane", "split")) == 2, "①应分屏 2 次"
    r2 = run_malp(proj, env, ["status"])
    assert r2.returncode == 0, f"②status 预期 exit 0，实得 {r2.returncode}"
    status2 = json.loads(r2.stdout)
    assert len(status2.get("agents", [])) == 2, f"②status 应含 2 个 agent：{status2}"
    r3 = run_malp(proj, env, ["stop"])
    assert r3.returncode == 0, f"③stop 预期 exit 0，实得 {r3.returncode}；stderr：{r3.stderr!r}"
    closes = [a[3] for a in calls_of(load_log(tmp), "pane", "close")]
    assert closes == ["wR:p3", "wR:p2"], f"③pane close 应恰 2 次且逆序：{closes}"
    assert not _state_file(proj).exists(), "③状态文件应已删除"
    r4 = run_malp(proj, env, ["status"])
    assert r4.returncode == 0, f"④status 预期 exit 0，实得 {r4.returncode}"
    status4 = json.loads(r4.stdout)
    assert status4.get("agents") == [], f"④再次 status 的 agents 应为空：{status4}"
    assert "无运行中团队" in status4.get("note", ""), f"④应提示无运行中团队：{status4}"


CASES = [
    ("UT-S02-01", case_UT_S02_01),
    ("UT-S02-02", case_UT_S02_02),
    ("UT-S02-03", case_UT_S02_03),
    ("UT-S02-04", case_UT_S02_04),
    ("UT-S02-05", case_UT_S02_05),
    ("UT-S02-06", case_UT_S02_06),
    ("UT-S02-07", case_UT_S02_07),
    ("UT-S02-08", case_UT_S02_08),
    ("UT-S02-09", case_UT_S02_09),
    ("UT-S02-10", case_UT_S02_10),
    ("UT-S02-11", case_UT_S02_11),
    ("UT-S02-12", case_UT_S02_12),
    ("UT-S02-13", case_UT_S02_13),
    ("UT-S02-14", case_UT_S02_14),
    ("UT-S02-15", case_UT_S02_15),
    ("UT-S02-16", case_UT_S02_16),
    ("UT-S02-17", case_UT_S02_17),
    ("UT-S02-18", case_UT_S02_18),
    ("UT-S02-19", case_UT_S02_19),
    ("UT-S02-20", case_UT_S02_20),
    ("UT-S02-21", case_UT_S02_21),
    ("UT-S02-22", case_UT_S02_22),
    ("UT-S02-23", case_UT_S02_23),
    ("UT-S02-24", case_UT_S02_24),
    ("UT-S02-25", case_UT_S02_25),
    ("UT-S02-26", case_UT_S02_26),
    ("ST-S02-01", case_ST_S02_01),
    ("ST-S02-02", case_ST_S02_02),
    ("ST-S02-03", case_ST_S02_03),
    ("UT-S02-27", case_UT_S02_27),
    ("UT-S02-28", case_UT_S02_28),
    ("UT-S02-29", case_UT_S02_29),
    ("ST-S02-05", case_ST_S02_05),
]


# ———————— 收尾：逐条执行与结果上报交给共享 runner（scripts/openlogos_reporter.py） ————————

sys.dont_write_bytecode = True   # 导入共享模块不在 scripts/ 下留 __pycache__
from openlogos_reporter import run_cases, run_bash, to_posix_path, win_base_env  # noqa: E402（须在 sys.dont_write_bytecode 之后）


def main():
    return run_cases(CASES, SCENARIO, tmp_prefix="team-launch-")


if __name__ == "__main__":
    sys.exit(main())
