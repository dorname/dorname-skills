#!/usr/bin/env python3
"""S03：sync.sh 注入段同步回归测试（假项目夹具 + 字节比较断言 + 共享 runner）。

在系统临时目录内为每个用例搭建独立假项目（agent-collab/），指令文件由用例从源文件
的构件逐字拼出；被测脚本是仓库里的 skills/multiagent-loop-protocol/scripts/sync.sh，
以 --project <假项目> 调用。需要改动「源」的用例先把整个 skill 目录复制进临时目录。
核心断言是「该升级的等于期望全文、不该写的字节不变」，包括段外内容与孤立的结束标记。

用例定义见 logos/resources/test/core-S03-test-cases.md；结果经共享 runner
scripts/openlogos_reporter.py 按用例 ID 合并写入 logos/resources/verify/test-results.jsonl
（scenario=S03）。纯 Python 标准库，零第三方依赖。

执行命令：python3 scripts/test_sync_injection.py（任一用例失败退出码非零）。
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

# 入口把标准流重配置为 UTF-8（详细设计第 4 节）：环境显式设了 PYTHONIOENCODING=gbk 时，
# 标准流会跟随系统区域设置变 GBK；标准流被重定向成没有 reconfigure 方法的对象时安静跳过。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

sys.dont_write_bytecode = True   # 导入共享模块不在 scripts/ 下留 __pycache__
from openlogos_reporter import run_cases, run_bash  # noqa: E402（须在 sys.dont_write_bytecode 之后）

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "multiagent-loop-protocol"
SCENARIO = "S03"
BEGIN = "<!-- MALP malp/v1 -->"
END = "<!-- /MALP malp/v1 -->"
PROTOCOL_HEAD = "<!-- protocol: malp/v1 -->"
PROTO_SCRIPTS = ["lint.py", "team.sh", "watch.sh", "ask.sh", "worktree.sh", "permissions.sh", "sync.sh", "malp", "init.sh"]
NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")


# ———————— 构件：全部从源文件读取，用例不手抄条文 ————————

def _current_segment():
    """源注入段：onboarding.md「## 1. 指令文件注入段」节内第一个 markdown 代码块（首行为起始标记）。"""
    seg, insec, incode = [], False, False
    for ln in (SKILL / "templates" / "onboarding.md").read_text(encoding="utf-8").splitlines():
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
    return seg


def _significant(lines):
    return [l for l in lines if l.strip()]


SEG = _current_segment()
assert SEG and SEG[0].strip() == BEGIN, "源注入段提取失败"
NEW_BLOCK = SEG + [END]                 # 新标记块
CUR_BODY = SEG[1:]                      # 当前正文（不含起始标记）
CUR_HEAD, CUR_TAIL = CUR_BODY[0], CUR_BODY[2:]   # 标题行；去掉标题后那个空行的其余正文
HISTORY = json.loads((SKILL / "templates" / "injection-history.json").read_text(encoding="utf-8"))


def _hist(version):
    return next(v["lines"] for v in HISTORY["versions"] if v["version"] == version)


V0, V1 = _hist("v0"), _hist("v1")
assert V0[1] == "" and V1[1] == "" and CUR_BODY[1] == "", "历史版本与当前正文的标题后应各有一个空行"
V0_HEAD, V0_TAIL = V0[0], V0[2:]

# ———————— 夹具 ————————

PRE = ["# 前言", "", "## 现有章节", "- 内容"]
POST = ["## 后续章节", "后续正文"]
OPENLOGOS = [
    "<!-- OPENLOGOS:BEGIN -->", "# AI Assistant Instructions", "",
    "This project follows the **OpenLogos** methodology.",
    "Read `logos/logos-project.yaml` first to understand the project resource index.", "",
    "## Project Context", "- Config: `logos/logos.config.json`",
]
CUSTOM3 = ["8. 自定义条目一", "9. 自定义条目二", "10. 自定义条目三"]


def text(*parts):
    """把若干行列表拼成文件全文（以换行结束）。"""
    lines = []
    for part in parts:
        lines.extend(part)
    return "\n".join(lines) + "\n"


def write(path, content):
    Path(path).write_text(content, encoding="utf-8", newline="\n")   # 显式 LF：Windows 文本模式默认会翻转换行


def read(path):
    return Path(path).read_text(encoding="utf-8")


def make_project(tmp, files):
    """假项目：带协议头的 TASKS.md、旧版占位的 scripts/ 与 templates/，加上用例给的指令文件。"""
    proj = Path(tmp) / "proj"
    (proj / "agent-collab" / "scripts").mkdir(parents=True)
    (proj / "agent-collab" / "templates").mkdir(parents=True)
    write(proj / "agent-collab" / "TASKS.md", PROTOCOL_HEAD + "\n# 协作任务清单\n")
    write(proj / "agent-collab" / "scripts" / "old.sh", "old\n")
    write(proj / "agent-collab" / "templates" / "old.md", "old\n")
    for name, content in files.items():
        write(proj / name, content)
    return proj


def run_sync(proj, skill=SKILL, dry=False):
    """执行被测脚本，返回 (退出码, 合并后的输出)。"""
    cmd = ["bash", str(Path(skill) / "scripts" / "sync.sh"), "--project", str(proj)]
    if dry:
        cmd.append("--dry-run")
    r = run_bash(cmd, capture_output=True,
                 encoding="utf-8", errors="replace")   # 显式解码，不依赖调用方 locale；
    # run_bash 在 Windows 上换 find_bash() 绝对路径并按 MSYS2 规则构造命令行
    return r.returncode, r.stdout + r.stderr


def copy_skill(tmp, name="skill"):
    """把整个 skill 目录复制进临时目录，供需要改动「源」的用例使用。"""
    dst = Path(tmp) / name
    shutil.copytree(SKILL, dst)
    return dst


def snapshot(root):
    """目录内全部文件的字节快照，用于断言「字节不变」。"""
    root = Path(root)
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def snapshot_files(proj):
    """指令文件的字节快照。资产目录不在其内——脚本与模板本来就该照常同步，
    规格里的「字节不变」说的是指令文件。"""
    proj = Path(proj)
    return {n: (proj / n).read_bytes() for n in NAMES if (proj / n).exists()}


def lines_of(out, name):
    """某个指令文件的结论行（dry-run 与实际执行是同一套）。"""
    return [l for l in out.splitlines() if l.startswith(f"[sync] {name}：")]


def assets_match(proj, skill=SKILL):
    """资产同步完成：7 个协议脚本与源 templates/ 下的常规文件逐字一致。"""
    collab = proj / "agent-collab"
    for s in PROTO_SCRIPTS:
        assert (collab / "scripts" / s).read_bytes() == (Path(skill) / "scripts" / s).read_bytes(), s
    for t in sorted((Path(skill) / "templates").iterdir()):
        if t.is_file():
            assert (collab / "templates" / t.name).read_bytes() == t.read_bytes(), t.name


def rewritten_v0():
    """把 v0 第 3 条的首行末尾多写一个字，得到「标准条文被改写」的历史正文。"""
    lines = list(V0)
    idx = next(i for i, l in enumerate(lines) if l.startswith("3. "))
    lines[idx] += "字"
    return lines


# 三种反复用到的文件形态
FILE_LATEST = text(PRE, [""], NEW_BLOCK, [""], POST)                                  # 纯幂等
FILE_V0_H2 = text(PRE, [""], [BEGIN], V0, [""], POST)                                 # v0 无标记段后接二级章节
FILE_V0_H2_UPGRADED = text(PRE, [""], NEW_BLOCK, [""], POST)
FILE_REWRITTEN = text(PRE, [""], [BEGIN], rewritten_v0(), [""], POST)                 # 条文被改写
FILE_HINT = text(PRE, [""], [BEGIN, CUR_HEAD, "", "自定义声明一", "自定义声明二", ""],
                 CUR_TAIL, [END], [""], POST)                                          # 已是最新但块内有非标准行


# ———————— 1.1 追加与幂等 ————————

def case_UT_S03_01(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(["# 说明", "", "## 规则", "- 一条"]),
                              "CLAUDE.md": text(["# 说明"])})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == text(["# 说明", "", "## 规则", "- 一条"], [""], NEW_BLOCK, [""])
    assert read(proj / "CLAUDE.md") == text(["# 说明"], [""], NEW_BLOCK, [""])
    assert not (proj / "GEMINI.md").exists(), "不存在的等价文件不应被创建"
    assert "尾部追加标记块" in out and rc == 0, out


def case_UT_S03_02(tmp):
    proj = make_project(tmp, {})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == text([""], NEW_BLOCK, [""])
    assert not (proj / "CLAUDE.md").exists() and not (proj / "GEMINI.md").exists()
    assert "新建写入标记块" in out and rc == 0, out


def case_UT_S03_03(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_LATEST})
    before = snapshot_files(proj)
    rc, out = run_sync(proj)
    assert snapshot_files(proj) == before
    assert "已是最新" in out and "非标准内容" not in out and rc == 0, out


# ———————— 1.2 升级：历史版本与无结束标记 ————————

def case_UT_S03_04(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_V0_H2})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == FILE_V0_H2_UPGRADED
    assert "注入段已升级" in out and "v0" in out and rc == 0, out


def case_UT_S03_05(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN], V0, [""], OPENLOGOS)})
    rc, out = run_sync(proj)
    # 旧段后面紧跟的 OpenLogos 托管段（一级标题加导语）逐字保留在新块之后
    assert read(proj / "AGENTS.md") == text(PRE, [""], NEW_BLOCK, [""], OPENLOGOS)
    assert rc == 0, out


def case_UT_S03_06(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN], V0, [""])})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == text(PRE, [""], NEW_BLOCK, [""]), "段尾空行应保留"
    assert rc == 0, out


def case_UT_S03_07(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN], CUR_BODY, [""], POST)})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == FILE_V0_H2_UPGRADED
    assert "注入段已升级" in out and rc == 0, out


def case_UT_S03_08(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN], V1, [END], [""], POST)})
    rc, out = run_sync(proj)
    after = read(proj / "AGENTS.md")
    assert after == FILE_V0_H2_UPGRADED
    assert after.count(END) == 1, "全文只应出现一次结束标记（新块自带的那次）"
    assert "v1" in out and rc == 0, out


def case_UT_S03_09(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN, V0_HEAD, "", "自定义行 A", ""],
                                                  V0_TAIL, [END], [""], POST)})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == text(PRE, [""], NEW_BLOCK, ["", "自定义行 A", "", ""], POST)
    assert "保留 1 行非标准内容" in out and rc == 0, out


def case_UT_S03_10(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN, V0_HEAD, "", "自定义声明", ""],
                                                  V0_TAIL, CUSTOM3, [""], POST)})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == text(PRE, [""], NEW_BLOCK, ["", "自定义声明", ""], CUSTOM3, [""], POST)
    assert "保留 4 行非标准内容" in out and rc == 0, out


# ———————— 1.3 不写的情形 ————————

def case_UT_S03_11(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_REWRITTEN})
    before = snapshot_files(proj)
    rc, out = run_sync(proj)
    assert snapshot_files(proj) == before
    line = lines_of(out, "AGENTS.md")
    assert line and "需人工处理" in line[0] and "人工合并" in line[0], out
    assert "第 6～23 行" in line[0], "应报出段区域的行号范围"
    assert "v0" in line[0] and "命中" in line[0] and "首个对不上" in line[0], out
    assert rc == 3, out


def case_UT_S03_12(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], NEW_BLOCK, [""], [BEGIN], V0, [""], POST)})
    before = snapshot_files(proj)
    rc, out = run_sync(proj)
    assert snapshot_files(proj) == before
    assert "需人工处理" in out and "2 个起始标记" in out and rc == 3, out


def case_UT_S03_13(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_HINT})
    before = snapshot_files(proj)
    rc, out = run_sync(proj)
    assert snapshot_files(proj) == before
    line = lines_of(out, "AGENTS.md")
    assert line and "已是最新" in line[0] and "2 行非标准内容" in line[0], out
    assert "第 9 行" in line[0] and "第 10 行" in line[0], out
    assert "需人工处理" not in out and rc == 0, out


def case_UT_S03_14(tmp):
    # 两个版本的条文并排在同一个带结束标记的块里（无结束标记时第二个版本会被段区域规则划到段外）
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN], V0, [""], V1, [END], [""], POST)})
    before = snapshot_files(proj)
    rc, out = run_sync(proj)
    assert snapshot_files(proj) == before
    line = lines_of(out, "AGENTS.md")
    assert line and "需人工处理" in line[0] and "v0" in line[0] and "v1" in line[0], out
    assert rc == 3, out


def case_UT_S03_15(tmp):
    proj = make_project(tmp, {"AGENTS.md": text([END, ""], PRE, [""], [BEGIN], V0, [""], POST)})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == text([END, ""], PRE, [""], NEW_BLOCK, [""], POST)
    assert rc == 0, out


def case_UT_S03_16(tmp):
    proj = make_project(tmp, {"AGENTS.md": text(PRE, [""], [BEGIN, "## 自定义标题", ""], V0_TAIL, [""], POST)})
    before = snapshot_files(proj)
    rc, out = run_sync(proj)
    assert snapshot_files(proj) == before
    assert "需人工处理" in out and rc == 3, out


# ———————— 1.4 运行行为、资产与共享 runner ————————

def case_UT_S03_17(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_REWRITTEN, "CLAUDE.md": FILE_V0_H2})
    rc, out = run_sync(proj)
    assert read(proj / "AGENTS.md") == FILE_REWRITTEN
    assert read(proj / "CLAUDE.md") == FILE_V0_H2_UPGRADED
    assert rc == 3 and "需人工处理：AGENTS.md" in out, out


def case_UT_S03_18(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_V0_H2, "CLAUDE.md": FILE_LATEST, "GEMINI.md": FILE_REWRITTEN})
    before = snapshot(proj)
    rc1, out1 = run_sync(proj, dry=True)
    assert snapshot(proj) == before, "dry-run 不得落盘"
    assert rc1 == 3, out1
    assert "注入段已升级" in lines_of(out1, "AGENTS.md")[0]
    assert "已是最新" in lines_of(out1, "CLAUDE.md")[0]
    assert "需人工处理" in lines_of(out1, "GEMINI.md")[0]
    rc2, out2 = run_sync(proj)
    assert [lines_of(out2, n) for n in NAMES] == [lines_of(out1, n) for n in NAMES], "实际执行的结论应与 dry-run 一致"
    assert rc2 == 3
    assert read(proj / "AGENTS.md") == FILE_V0_H2_UPGRADED
    assert read(proj / "CLAUDE.md") == FILE_LATEST
    assert read(proj / "GEMINI.md") == FILE_REWRITTEN


def case_UT_S03_19(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_REWRITTEN})
    rc, out = run_sync(proj)
    assets_match(proj)
    assert rc == 3, out


def case_UT_S03_20(tmp):
    broken = []
    for i, mutate in enumerate((
        lambda sk: (sk / "templates" / "injection-history.json").unlink(),               # 缺失
        lambda sk: write(sk / "templates" / "injection-history.json", "不是 JSON"),       # 非法 JSON
        lambda sk: write(sk / "templates" / "injection-history.json",                    # versions 不是数组
                         json.dumps({"malp": "malp/v1", "versions": {"v0": []}})),
    )):
        sk = copy_skill(Path(tmp) / f"src{i}", name="skill")
        mutate(sk)
        broken.append(sk)
    for i, sk in enumerate(broken):
        for j, (content, keyword, rc_want) in enumerate(((FILE_LATEST, "已是最新", 0),
                                                         (FILE_V0_H2, "需人工处理", 3))):
            proj = make_project(Path(tmp) / f"case{i}{j}", {"AGENTS.md": content})
            before = snapshot_files(proj)
            rc, out = run_sync(proj, skill=sk)
            assert "Traceback" not in out, out
            assert snapshot_files(proj) == before and keyword in out and rc == rc_want, out


def case_UT_S03_21(tmp):
    sk = copy_skill(tmp)
    (sk / "templates" / "sub").mkdir()
    write(sk / "templates" / "sub" / "x.md", "x\n")
    n = sum(1 for p in (sk / "templates").iterdir() if p.is_file())
    proj = make_project(Path(tmp) / "case", {"AGENTS.md": FILE_LATEST})
    rc, out = run_sync(proj, skill=sk, dry=True)
    assert f"templates/：将刷新 {n} 个模板文件" in out and rc == 0, out
    rc, out = run_sync(proj, skill=sk)
    assert f"templates/：{n} 个模板文件已刷新" in out, out
    copied = proj / "agent-collab" / "templates"
    src_names = {p.name for p in (sk / "templates").iterdir() if p.is_file()}
    assert sum(1 for p in copied.iterdir() if p.is_file() and p.name in src_names) == n, "实际刷新数应与清单一致"
    assert not (copied / "sub").exists(), "模板目录下的子目录不应被复制"


def case_UT_S03_22(tmp):
    assert HISTORY["malp"] == "malp/v1"
    versions = HISTORY["versions"]
    assert versions, "登记表不应为空"
    bodies = []
    for v in versions:
        assert v.get("version") and v.get("source_commit"), "缺 version 或 source_commit"
        lines = v["lines"]
        assert isinstance(lines, list) and lines and all(isinstance(x, str) for x in lines)
        assert not any(l.strip() in (BEGIN, END) for l in lines), "lines 不应含起止标记行"
        bodies.append(lines)
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            assert bodies[i] != bodies[j], "两个版本的 lines 不应相同"
        assert _significant(bodies[i]) != _significant(CUR_BODY), "历史版本不应等于当前正文"


def case_UT_S03_23(tmp):
    result = Path(tmp) / "results.jsonl"
    write(result, json.dumps({"id": "UT-S02-01", "status": "pass"}) + "\n")
    cases = [("UT-X-01", lambda t: None), ("UT-X-02", lambda t: None), ("UT-X-03", lambda t: None)]
    buf = io.StringIO()
    # 自测使用假用例 ID：显式给出夹具范围，避免继承外层 verify 的 eligible 集合。
    fixture_scope = json.dumps(["UT-X-01", "UT-X-02", "UT-X-03"])
    with mock.patch.dict(os.environ, {"OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS": fixture_scope}):
        with contextlib.redirect_stdout(buf):
            rc = run_cases(cases, "S03", result_path=result, tmp_prefix="runner-")
    out = buf.getvalue()
    assert rc == 0
    for case_id, _ in cases:
        assert f"✓ {case_id}" in out, out
    recs = [json.loads(l) for l in read(result).splitlines()]
    assert [r["id"] for r in recs] == ["UT-S02-01", "UT-X-01", "UT-X-02", "UT-X-03"], "预置记录应保留"
    for r in recs[1:]:
        assert r["status"] == "pass" and r["scenario"] == "S03" and r["timestamp"]
        assert {"id", "scenario", "status", "timestamp"} <= set(r)

    # 切片验收：eligible 之外的用例不得执行、打印或写入账本；变量恢复由 mock 保证。
    eligible_result = Path(tmp) / "eligible-results.jsonl"
    ran = []
    scoped_cases = [
        ("UT-X-01", lambda t: ran.append("UT-X-01")),
        ("UT-X-PENDING", lambda t: ran.append("UT-X-PENDING")),
        ("UT-X-02", lambda t: ran.append("UT-X-02")),
    ]
    eligible = json.dumps(["UT-X-01", "UT-X-02"])
    buf = io.StringIO()
    with mock.patch.dict(os.environ, {"OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS": eligible}):
        with contextlib.redirect_stdout(buf):
            rc = run_cases(scoped_cases, "S03", result_path=eligible_result, tmp_prefix="runner-")
    out = buf.getvalue()
    assert rc == 0 and ran == ["UT-X-01", "UT-X-02"]
    assert "UT-X-PENDING" not in out, out
    recs = [json.loads(l) for l in read(eligible_result).splitlines()]
    assert [r["id"] for r in recs] == ["UT-X-01", "UT-X-02"]
    assert all(r["status"] == "pass" for r in recs)


def case_UT_S03_24(tmp):
    result = Path(tmp) / "results.jsonl"
    write(result, json.dumps({"id": "UT-Y-01", "status": "fail", "error": "旧记录"}) + "\n")

    def ok(t):
        return None

    def bad(t):
        assert 1 == 2, "断言失败"

    def boom(t):
        raise RuntimeError("意外")

    cases = [("UT-Y-01", ok), ("UT-Y-02", bad), ("UT-Y-03", boom)]
    buf = io.StringIO()
    fixture_scope = json.dumps(["UT-Y-01", "UT-Y-02", "UT-Y-03"])
    with mock.patch.dict(os.environ, {"OPENLOGOS_VERIFY_ELIGIBLE_TEST_IDS": fixture_scope}):
        with contextlib.redirect_stdout(buf):
            rc = run_cases(cases, "S03", result_path=result, tmp_prefix="runner-")
    out = buf.getvalue()
    assert rc == 1
    assert "✗ UT-Y-02 — 断言失败" in out and "✗ UT-Y-03 — RuntimeError: 意外" in out, out
    recs = [json.loads(l) for l in read(result).splitlines()]
    assert [r["id"] for r in recs] == ["UT-Y-01", "UT-Y-02", "UT-Y-03"], "同 ID 的旧记录应被替换"
    assert [r["status"] for r in recs] == ["pass", "fail", "fail"]
    assert recs[1]["error"] == "断言失败" and "RuntimeError" in recs[2]["error"]


# ———————— 二、场景测试 ————————

def _st01_project(tmp):
    return make_project(tmp, {
        # v0 无标记段：标题后夹自定义声明，条文后接 3 行自定义条目，其后是 OpenLogos 托管段
        "AGENTS.md": text(PRE, [""], [BEGIN, V0_HEAD, "", "自定义声明", ""], V0_TAIL, CUSTOM3, [""], OPENLOGOS),
        "CLAUDE.md": FILE_HINT,
        "GEMINI.md": FILE_LATEST,
    })


def case_ST_S03_01(tmp):
    proj = _st01_project(tmp)
    rc, out = run_sync(proj)
    assert rc == 0, out
    assert read(proj / "AGENTS.md") == text(PRE, [""], NEW_BLOCK, ["", "自定义声明", ""], CUSTOM3, [""], OPENLOGOS)
    assert read(proj / "CLAUDE.md") == FILE_HINT
    assert read(proj / "GEMINI.md") == FILE_LATEST
    assets_match(proj)
    assert all(len(lines_of(out, n)) == 1 for n in NAMES), out
    assert "注入段已升级" in lines_of(out, "AGENTS.md")[0], out
    assert "已是最新" in lines_of(out, "CLAUDE.md")[0] and "2 行非标准内容" in lines_of(out, "CLAUDE.md")[0], out
    assert "已是最新（幂等）" in lines_of(out, "GEMINI.md")[0], out


def case_ST_S03_02(tmp):
    proj = _st01_project(tmp)
    rc, _ = run_sync(proj)
    assert rc == 0
    before = snapshot(proj)
    rc, out = run_sync(proj)
    assert snapshot(proj) == before and rc == 0, out
    assert all("已是最新" in lines_of(out, n)[0] for n in NAMES), out
    assert "2 行非标准内容" in lines_of(out, "CLAUDE.md")[0], "提示在重跑后应保持，而不是退化成纯幂等"
    assert "需人工处理" not in out, out


def case_ST_S03_03(tmp):
    proj = make_project(tmp, {"AGENTS.md": FILE_REWRITTEN, "CLAUDE.md": FILE_V0_H2})
    before = snapshot(proj)
    rc1, out1 = run_sync(proj, dry=True)
    assert snapshot(proj) == before and rc1 == 3, out1
    rc2, out2 = run_sync(proj)
    assert read(proj / "AGENTS.md") == FILE_REWRITTEN
    assert read(proj / "CLAUDE.md") == FILE_V0_H2_UPGRADED
    assert rc2 == 3, out2
    assets_match(proj)
    assert [lines_of(out2, n) for n in ("AGENTS.md", "CLAUDE.md")] == [lines_of(out1, n) for n in ("AGENTS.md", "CLAUDE.md")]


CASES = [
    ("UT-S03-01", case_UT_S03_01),
    ("UT-S03-02", case_UT_S03_02),
    ("UT-S03-03", case_UT_S03_03),
    ("UT-S03-04", case_UT_S03_04),
    ("UT-S03-05", case_UT_S03_05),
    ("UT-S03-06", case_UT_S03_06),
    ("UT-S03-07", case_UT_S03_07),
    ("UT-S03-08", case_UT_S03_08),
    ("UT-S03-09", case_UT_S03_09),
    ("UT-S03-10", case_UT_S03_10),
    ("UT-S03-11", case_UT_S03_11),
    ("UT-S03-12", case_UT_S03_12),
    ("UT-S03-13", case_UT_S03_13),
    ("UT-S03-14", case_UT_S03_14),
    ("UT-S03-15", case_UT_S03_15),
    ("UT-S03-16", case_UT_S03_16),
    ("UT-S03-17", case_UT_S03_17),
    ("UT-S03-18", case_UT_S03_18),
    ("UT-S03-19", case_UT_S03_19),
    ("UT-S03-20", case_UT_S03_20),
    ("UT-S03-21", case_UT_S03_21),
    ("UT-S03-22", case_UT_S03_22),
    ("UT-S03-23", case_UT_S03_23),
    ("UT-S03-24", case_UT_S03_24),
    ("ST-S03-01", case_ST_S03_01),
    ("ST-S03-02", case_ST_S03_02),
    ("ST-S03-03", case_ST_S03_03),
]


def main():
    return run_cases(CASES, SCENARIO, tmp_prefix="sync-injection-")


if __name__ == "__main__":
    sys.exit(main())
