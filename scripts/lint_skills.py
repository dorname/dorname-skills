#!/usr/bin/env python3
"""SKILL.md 结构规范校验（OpenLogos verify 预跑命令）。

遍历 skills/ 下的 skill 目录（跳过 `_` 前缀，如 _template），校验 SKILL.md
frontmatter，并将每个用例的结果按 OpenLogos JSONL 格式写入
logos/resources/verify/test-results.jsonl，供 `openlogos verify` 读取验收。

用例定义见 logos/resources/test/S01-test-cases.md。
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# 入口把标准流重配置为 UTF-8（详细设计第 4 节）：环境显式设了 PYTHONIOENCODING=gbk 时，
# 标准流会跟随系统区域设置变 GBK；标准流被重定向成没有 reconfigure 方法的对象时安静跳过。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
RESULT_PATH = ROOT / "logos" / "resources" / "verify" / "test-results.jsonl"

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_DESC_LEN = 1024


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_frontmatter(text):
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None
    meta = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if kv:
            meta[kv.group(1)] = kv.group(2).strip().strip("\"'")
    return meta


def skill_dirs():
    if not SKILLS_DIR.is_dir():
        return []
    return sorted(
        d for d in SKILLS_DIR.iterdir()
        if d.is_dir() and not d.name.startswith("_")
    )


def record(case_id, ok, error=None):
    rec = {"id": case_id, "status": "pass" if ok else "fail", "timestamp": now()}
    if not ok:
        rec["error"] = error or "校验失败"
    return rec


def main():
    dirs = skill_dirs()
    metas = {}
    for d in dirs:
        skill_md = d / "SKILL.md"
        if skill_md.is_file():
            metas[d.name] = parse_frontmatter(skill_md.read_text(encoding="utf-8"))

    results = []

    # UT-S01-01 每个 skill 目录包含 SKILL.md
    missing = [d.name for d in dirs if not (d / "SKILL.md").is_file()]
    results.append(record("UT-S01-01", not missing,
                          f"缺少 SKILL.md: {', '.join(missing)}" if missing else None))

    # UT-S01-02 name 为 kebab-case 且与目录名一致
    bad_name = []
    for dirname, meta in metas.items():
        name = (meta or {}).get("name", "")
        if not name or not NAME_RE.match(name) or name != dirname:
            bad_name.append(f"{dirname}(name={name or '缺失'})")
    results.append(record("UT-S01-02", not bad_name,
                          f"name 非法或与目录不符: {'; '.join(bad_name)}" if bad_name else None))

    # UT-S01-03 description 非空且不超过 1024 字符
    bad_desc = []
    for dirname, meta in metas.items():
        desc = (meta or {}).get("description", "")
        if not desc:
            bad_desc.append(f"{dirname}(description 缺失)")
        elif len(desc) > MAX_DESC_LEN:
            bad_desc.append(f"{dirname}({len(desc)} 字符)")
    results.append(record("UT-S01-03", not bad_desc,
                          f"description 非法: {'; '.join(bad_desc)}" if bad_desc else None))

    # UT-S01-04 name 值全局唯一
    seen, dup = set(), set()
    for meta in metas.values():
        name = (meta or {}).get("name", "")
        if name:
            (dup if name in seen else seen).add(name)
    results.append(record("UT-S01-04", not dup,
                          f"name 重复: {', '.join(sorted(dup))}" if dup else None))

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with RESULT_PATH.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    for r in results:
        mark = "✓" if r["status"] == "pass" else "✗"
        print(f"{mark} {r['id']}" + (f" — {r['error']}" if r["status"] == "fail" else ""))
    print(f"校验 {len(dirs)} 个 skill，结果已写入 {RESULT_PATH.relative_to(ROOT)}")
    return 1 if any(r["status"] == "fail" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
