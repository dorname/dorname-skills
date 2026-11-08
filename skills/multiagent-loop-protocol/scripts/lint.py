#!/usr/bin/env python3
"""MALP（malp/v1）任务清单与交付物校验器 + 回执/归档代落工具。

用法：
  lint.py [TASKS.md 路径] [result.md 路径]              校验（缺省向上查找 agent-collab/TASKS.md）
  lint.py ack <条目号> 'ACK(done): 说明' --as <名字>    代落 ACK 回执（自动补署名；--tasks 可指定路径）
  lint.py claim <条目号> --as <名字>                    代落 CLAIM 认领
  lint.py archive <条目号>                              终态归档（ARCHIVE.md + 移除条目 + malp-archive commit）

校验规则（行号级报错，退出码 0 通过 / 1 违规 / 2 用法或自检失败）：
  - 文件头含 malp/v1；存在「## 进行中」区
  - 条目编号唯一且递增；头部必含 派单（监督(x)/operator(名字)）/ 任务书 / 验收
  - 监督派单必含预算档 S/M/L；operator 直派可省（缺省 S）但必含「复验」承担者
  - CLAIM 一条目至多一行；有 ACK 必有 CLAIM
  - ACK 定式：ACK(done|wontdo|blocked): 非空说明 —— 署名；blocked 说明必含「解除条件」
  - 审查结论(通过|打回|接受wontdo) 为终态：落有终态结论的条目不得残留进行中区（必须归档）
  - result.md 六字段：slug/outcome(done|wontdo|blocked)/updated_unix/turn/verified 三级/protocol=malp/v1
启动自检：TASKS.md 为软链时校验目标存在；当前目录位于 worktree 内而 TASKS.md 为实体文件时报「疑似私建副本」。
"""
import argparse
import os
import re
import subprocess
import sys
import time

PROTOCOL = "malp/v1"
ENTRY_RE = re.compile(r"^### (\d+)\. (.+)$")
SECTION_RE = re.compile(r"^## .+$")
DISPATCH_RE = re.compile(r"^- 派单: (监督|operator)\([\w .-]+\)( .*)?$")
BUDGET_RE = re.compile(r"^- 预算档: ([SML])$")
BRIEF_RE = re.compile(r"^- 任务书: .+")
ACCEPT_RE = re.compile(r"^- 验收: .+")
REVIEWER_RE = re.compile(r"^- 复验: (operator 自担|监督\([\w .-]+\))$")
CLAIM_RE = re.compile(r"^CLAIM\(执行\([\w .-]+\)\): \d+$")
ACK_RE = re.compile(r"^ACK\((done|wontdo|blocked)\): .+ —— (监督|执行|operator)\([\w .-]+\)( [\d:TZ+-]+)?$")
VERDICT_RE = re.compile(r"^审查结论\((通过|打回|接受wontdo)\): .+ —— (监督|执行|operator)\([\w .-]+\)( [\d:TZ+-]+)?$")
RESULT_FIELDS = {
    "slug": re.compile(r"^.+$"),
    "outcome": re.compile(r"^(done|wontdo|blocked)$"),
    "updated_unix": re.compile(r"^\d+$"),
    "turn": re.compile(r"^\d+$"),
    "verified": re.compile(r"^(verified|partially-verified|unverified)$"),
    "protocol": re.compile(r"^malp/v1$"),
}


def die(msg, code=2):
    print(f"[lint] {msg}", file=sys.stderr)
    sys.exit(code)


def find_tasks_path(explicit=None):
    """显式路径优先；否则从 cwd 向上查找 agent-collab/TASKS.md。"""
    if explicit:
        if not os.path.exists(explicit):
            die(f"文件不存在：{explicit}")
        return os.path.abspath(explicit)
    d = os.getcwd()
    while True:
        cand = os.path.join(d, "agent-collab", "TASKS.md")
        if os.path.exists(cand):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            die("自检失败：从当前目录向上未找到 agent-collab/TASKS.md（请在协议项目内运行或显式传路径）")
        d = parent


def in_worktree():
    """当前目录向上遇到 .git 为文件（非目录）即认为在 git worktree 内。"""
    d = os.getcwd()
    while True:
        g = os.path.join(d, ".git")
        if os.path.isfile(g):
            return True
        if os.path.isdir(g):
            return False
        parent = os.path.dirname(d)
        if parent == d:
            return False
        d = parent


def self_check(path):
    if os.path.islink(path) and not os.path.exists(path):
        die(f"自检失败：{path} 为断裂软链（目标不存在）——先修软链或经 worktree.sh enter 重建")
    if in_worktree() and not os.path.islink(path):
        die(f"自检失败：当前位于 worktree 内而 {path} 为实体文件——疑似私建副本。"
            "运行态五件套必须经 agent-collab/ 软链访问主树唯一清单（R4），请删除副本改用软链")


def parse_entries(text):
    """解析「## 进行中」区内的条目。返回 [(num, start_line, block_lines)]，行号 1 基。"""
    lines = text.splitlines()
    entries, section_start = [], None
    for i, ln in enumerate(lines):
        if ln.strip() == "## 进行中":
            section_start = i
            break
    if section_start is None:
        return None
    cur = None
    for i in range(section_start + 1, len(lines)):
        ln = lines[i]
        m = ENTRY_RE.match(ln)
        if m:
            cur = {"num": int(m.group(1)), "start": i, "lines": []}
            entries.append(cur)
        elif SECTION_RE.match(ln):
            cur = None
        elif cur is not None:
            cur["lines"].append((i + 1, ln))
    return entries


def validate_tasks(text):
    v = []
    if PROTOCOL not in text:
        v.append((0, f"文件头缺少协议版本标识 {PROTOCOL}"))
    entries = parse_entries(text)
    if entries is None:
        v.append((0, "缺少「## 进行中」区"))
        return v
    prev = 0
    for e in entries:
        n = e["num"]
        if n <= prev:
            v.append((e["start"] + 1, f"条目 #{n} 编号未递增（前一编号 #{prev}）"))
        prev = max(prev, n)
        headers = [ln for _, ln in e["lines"] if ln.startswith("- ")]
        dispatch = [ln for ln in headers if ln.startswith("- 派单:")]
        if not dispatch:
            v.append((e["start"] + 1, f"条目 #{n} 缺少「- 派单:」行"))
        elif not DISPATCH_RE.match(dispatch[0]):
            v.append((e["start"] + 2, f"条目 #{n} 派单署名非法（应为 监督(x)/operator(名字)）：{dispatch[0]}"))
        else:
            by_op = dispatch[0].startswith("- 派单: operator(")
            budgets = [ln for ln in headers if ln.startswith("- 预算档:")]
            if by_op:
                if budgets and not BUDGET_RE.match(budgets[0]):
                    v.append((e["start"] + 2, f"条目 #{n} 预算档取值非法（S/M/L）：{budgets[0]}"))
                if not any(REVIEWER_RE.match(ln) for ln in headers):
                    v.append((e["start"] + 2, f"条目 #{n} operator 直派缺「- 复验:」承担者（operator 自担 / 监督(x)）"))
            else:
                if not budgets:
                    v.append((e["start"] + 2, f"条目 #{n} 监督派单缺「- 预算档:」（S/M/L）"))
                elif not BUDGET_RE.match(budgets[0]):
                    v.append((e["start"] + 2, f"条目 #{n} 预算档取值非法（S/M/L）：{budgets[0]}"))
        if not any(BRIEF_RE.match(ln) for ln in headers):
            v.append((e["start"] + 2, f"条目 #{n} 缺「- 任务书:」"))
        if not any(ACCEPT_RE.match(ln) for ln in headers):
            v.append((e["start"] + 2, f"条目 #{n} 缺「- 验收:」断言"))
        claims = [(no, ln) for no, ln in e["lines"] if ln.startswith("CLAIM(")]
        acks = [(no, ln) for no, ln in e["lines"] if ln.startswith("ACK(")]
        verdicts = [(no, ln) for no, ln in e["lines"] if ln.startswith("审查结论(")]
        if len(claims) > 1:
            v.append((claims[1][0], f"条目 #{n} 存在多个 CLAIM（换人须由监督作废旧 CLAIM 并留痕）"))
        for no, ln in claims:
            if not CLAIM_RE.match(ln):
                v.append((no, f"条目 #{n} CLAIM 语法非法（CLAIM(执行(名字)): unix）：{ln}"))
        for no, ln in acks:
            m = ACK_RE.match(ln)
            if not m:
                v.append((no, f"条目 #{n} ACK 语法非法（ACK(done|wontdo|blocked): 说明 —— 署名）：{ln}"))
            elif m.group(1) == "blocked" and "解除条件" not in ln:
                v.append((no, f"条目 #{n} ACK(blocked) 说明缺少「解除条件」"))
        if acks and not claims:
            v.append((acks[0][0], f"条目 #{n} 有 ACK 但无 CLAIM（先认领再动手，R8）"))
        for no, ln in verdicts:
            if not VERDICT_RE.match(ln):
                v.append((no, f"条目 #{n} 审查结论语法非法（审查结论(通过|打回|接受wontdo): 说明 —— 署名）：{ln}"))
            else:
                v.append((no, f"条目 #{n} 已落终态审查结论，必须归档（lint.py archive {n}），不得残留进行中区"))
    for no, ln in _stray_receipts(text):
        v.append((no, f"游离回执行（不属于任何条目或格式非法）：{ln}"))
    return v


def _stray_receipts(text):
    """游离回执行：顶格以回执定式开头、但不属于任何条目的行（缩进行如注释示例不算）。"""
    lines = text.splitlines()
    entries = parse_entries(text)
    owned = set()
    for e in entries or []:
        for no, ln in e["lines"]:
            owned.add(no)
    out = []
    for i, ln in enumerate(lines, 1):
        if ln.startswith(("ACK(", "CLAIM(", "审查结论(")) and i not in owned:
            out.append((i, ln))
    return out


def validate_result(text):
    v = []
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not m:
        return [(0, "缺少 YAML frontmatter")]
    meta = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*?)\s*(?:#.*)?$", line)
        if kv:
            meta[kv.group(1)] = kv.group(2)
    for field, pat in RESULT_FIELDS.items():
        if field not in meta:
            v.append((0, f"缺字段 {field}"))
        elif not pat.match(meta[field]):
            v.append((0, f"字段 {field} 取值非法：{meta[field]}"))
    return v


def run_validators(tasks_path, result_path):
    violations = []
    tasks_label = os.path.basename(tasks_path)
    text = open(tasks_path, encoding="utf-8").read()
    violations += [(tasks_label, no, msg) for no, msg in validate_tasks(text)]
    if result_path:
        result_label = os.path.basename(result_path)
        violations += [(result_label, no, msg)
                       for no, msg in validate_result(open(result_path, encoding="utf-8").read())]
    if violations:
        for label, no, msg in violations:
            loc = f"{label} 第 {no} 行：" if no else f"{label}："
            print(f"[违规] {loc}{msg}")
        print(f"[lint] 未通过：{len(violations)} 项违规")
        sys.exit(1)
    print("[lint] 通过：0 项违规")


def _atomic_write(path, lines):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


def _entry_block(lines, num):
    """返回 (start_idx, end_idx)（0 基，含头含尾）与条目文本行。end 为插入点（该条目最后一行之后）。"""
    start = None
    for i, ln in enumerate(lines):
        m = ENTRY_RE.match(ln)
        if m:
            if start is not None:
                return start, i
            if int(m.group(1)) == num:
                start = i
    if start is not None:
        return start, len(lines)
    return None, None


def insert_receipt(tasks_path, num, line):
    """受控单行插入：仅在条目块末尾插入一行回执，其余字节不动，写后复验。"""
    lines = open(tasks_path, encoding="utf-8").read().splitlines()
    start, end = _entry_block(lines, num)
    if start is None:
        die(f"条目 #{num} 不在进行中区（lint.py 校验查看现有条目）")
    lines.insert(end, line)
    _atomic_write(tasks_path, lines)


def cmd_ack(args):
    body = args.ack_line.strip()
    m = re.match(r"^ACK\((done|wontdo|blocked)\): (.+)$", body)
    if not m or not m.group(2).strip():
        die("ACK 定式非法，应为：ACK(done|wontdo|blocked): 非空说明（署名自动追加）")
    if m.group(1) == "blocked" and "解除条件" not in body:
        die("ACK(blocked) 说明必须包含「解除条件」")
    line = f"{body} —— 执行({args.as_name})"
    insert_receipt(args.tasks, args.entry, line)
    print(f"[ack] 已落回执（条目 #{args.entry}）：{line}")
    run_validators(args.tasks, None)


def cmd_claim(args):
    text = open(args.tasks, encoding="utf-8").read()
    for e in parse_entries(text) or []:
        if e["num"] != args.entry:
            continue
        valid = [ln for _, ln in e["lines"] if CLAIM_RE.match(ln)]
        illegal = [ln for _, ln in e["lines"] if ln.startswith("CLAIM(") and not CLAIM_RE.match(ln)]
        if valid:
            die(f"条目 #{args.entry} 已有 CLAIM（一时刻一条目一生效；换人由监督作废旧 CLAIM 并留痕）")
        if illegal:
            die(f"条目 #{args.entry} 存在语法非法的 CLAIM 行（{illegal[0]}）——"
                "占位判定只认合法定式，请监督 agent 按 R9 清理该行后重试 claim")
    line = f"CLAIM(执行({args.as_name})): {int(time.time())}"
    insert_receipt(args.tasks, args.entry, line)
    print(f"[claim] 已认领（条目 #{args.entry}）：{line}")
    run_validators(args.tasks, None)


def cmd_archive(args):
    tasks = args.tasks
    text = open(tasks, encoding="utf-8").read()
    lines = text.splitlines()
    start, end = _entry_block(lines, args.entry)
    if start is None:
        die(f"条目 #{args.entry} 不在进行中区")
    block = lines[start:end]
    if not any(VERDICT_RE.match(ln) for ln in block):
        die(f"条目 #{args.entry} 未落终态审查结论（通过/打回/接受wontdo），拒绝归档——先复验落结论")
    collab = os.path.dirname(os.path.abspath(tasks))
    archive = os.path.join(collab, "ARCHIVE.md")
    if not os.path.exists(archive):
        die(f"未找到 {archive}（init 应铺设；缺文件请从 skill 模板补建后再归档）")
    with open(archive, "a", encoding="utf-8") as f:
        f.write("\n" + "\n".join(block) + "\n")
    del lines[start:end]
    _atomic_write(tasks, lines)
    repo = os.path.dirname(collab)
    try:
        rel = os.path.relpath(archive, repo)
        subprocess.run(["git", "-C", repo, "add", rel], check=True, capture_output=True)
        subprocess.run(["git", "-C", repo, "commit", "-m", f"malp-archive: {args.entry}", "--", rel],
                       check=True, capture_output=True)
        print(f"[archive] 条目 #{args.entry} 已归档并 commit（不 push）：malp-archive: {args.entry}")
    except (subprocess.CalledProcessError, FileNotFoundError):
        print(f"[archive] 条目 #{args.entry} 已归档到 ARCHIVE.md（当前目录非 git 仓库或 git 不可用，跳过 commit——请手工提交）")
    run_validators(tasks, None)


def main():
    argv = sys.argv[1:]
    if argv and argv[0] in ("ack", "claim", "archive"):
        cmd = argv[0]
        ap = argparse.ArgumentParser(prog=f"lint.py {cmd}")
        ap.add_argument("entry", type=int)
        if cmd == "ack":
            ap.add_argument("ack_line")
        ap.add_argument("--as", dest="as_name", required=(cmd != "archive"),
                        help="署名名字（archive 不需要）")
        ap.add_argument("--tasks", help="TASKS.md 路径（缺省向上查找）")
        args = ap.parse_args(argv[1:])
        args.cmd = cmd
        args.tasks = find_tasks_path(args.tasks)
        self_check(args.tasks)
        {"ack": cmd_ack, "claim": cmd_claim, "archive": cmd_archive}[cmd](args)
        return
    ap = argparse.ArgumentParser(description="MALP lint / 回执代落 / 归档收口")
    ap.add_argument("tasks", nargs="?", help="TASKS.md 路径（缺省向上查找）")
    ap.add_argument("result", nargs="?", help="result.md 路径（可选）")
    args = ap.parse_args(argv)
    tasks = find_tasks_path(args.tasks)
    self_check(tasks)
    run_validators(tasks, args.result)


if __name__ == "__main__":
    main()
