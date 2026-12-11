#!/usr/bin/env python3
"""S04：跨平台运行层与 npm 分发回归测试（git 假项目夹具 + 字节比较断言 + 共享 runner）。

在系统临时目录内为每个用例搭建独立假项目：git init 并提交首个版本，agent-collab/
全部 tracked（隔离区可 checkout 出实体），被测脚本从仓库的
skills/multiagent-loop-protocol/scripts/ 拷进假项目的 agent-collab/scripts/ 再执行
（同 S02 的做法）；git 配置不依赖全局与系统（GIT_CONFIG_NOSYSTEM=1，
GIT_CONFIG_GLOBAL 指向临时目录里的空文件）。子进程环境显式构造，输出按字节捕获
后显式按 UTF-8 解码；「字节不变」「逐字一致」按字节比较。用例平台无关：解释器取
sys.executable，路径用 pathlib，需要符号链接的场景按被测脚本的既有规则（Windows
上建不出原生符号链接的形态无法在本机验证）。

文件固定分三段：夹具区、用例区（按测试规格的小节 1.1～1.9 与二排布）、CASES 表
（按用例 ID 顺序登记）。

用例定义见 logos/resources/test/core-S04-test-cases.md（含「零、测试夹具与约定」，
动笔前重读）；结果经共享 runner scripts/openlogos_reporter.py 按用例 ID 合并写入
logos/resources/verify/test-results.jsonl（scenario=S04）。纯 Python 标准库，
零第三方依赖。

执行命令：python3 scripts/test_xplat.py（预跑命令的第四段，排在 lint_skills、
test_team_launch、test_sync_injection 之后；任一用例失败退出码非零）。
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # 导入共享模块不在 scripts/ 下留 __pycache__
from openlogos_reporter import run_cases  # noqa: E402（须在 sys.dont_write_bytecode 之后）

ROOT = Path(__file__).resolve().parent.parent
SKILL_SCRIPTS = ROOT / "skills" / "multiagent-loop-protocol" / "scripts"
SCENARIO = "S04"
PROTOCOL_HEAD = "<!-- protocol: malp/v1 -->"
RUNTIME_FIVE = ("TASKS.md", "OWNERS.md", "NOTIFY.md", "questions", "answers")   # 运行态五件套


# ———————— 夹具区 ————————
# 「零」节的其余夹具（解释器桩目录、链接桩目录、精简 PATH、假 Bash、临时 HOME、
# 假 herdr 桩）由用到它们的条目各自补进本区——本条目只交付 UT-S04-17 用到的
# 夹具与通用辅助。

def child_env(tmp, extra=None):
    """子进程环境显式构造：只给 PATH、HOME、LANG 与 git 配置隔离变量，不继承
    调用方的其余环境变量；GIT_CONFIG_NOSYSTEM=1、GIT_CONFIG_GLOBAL 指向临时
    目录里的空文件（make_git_project 已写），git 不读系统与全局配置。"""
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(tmp),
        "LANG": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": str(Path(tmp) / "gitconfig-empty"),
    }
    if extra:
        env.update(extra)
    return env


def run(argv, cwd, env, timeout=120):
    """通用子进程辅助：argv 列表直接调用（不经 shell 字符串拼接），捕获字节后
    显式按 UTF-8 解码，带超时；返回 (退出码, 合并后的 stdout+stderr 文本)。"""
    p = subprocess.run(argv, cwd=str(cwd), env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout)
    return (p.returncode,
            p.stdout.decode("utf-8", errors="replace") + p.stderr.decode("utf-8", errors="replace"))


def read_bytes(path):
    """读文件字节（「逐字一致」按字节比较）。"""
    return Path(path).read_bytes()


def snapshot(root):
    """目录内实体文件的字节快照（符号链接条目不算），供「字节不变」断言。"""
    root = Path(root)
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}


def make_git_project(tmp, name="proj", scripts=("worktree.sh",)):
    """git 假项目：git init 并提交首个版本；仓库内自带 user.name/user.email 并
    关闭提交签名；「已铺设」= 含带协议头的 agent-collab/TASKS.md 与被测脚本副本
    （scripts 列出的文件从协议脚本目录拷进 agent-collab/scripts/，同 S02 的做法）。
    agent-collab/ 全部 tracked，隔离区可 checkout 出实体。"""
    proj = Path(tmp) / name
    collab = proj / "agent-collab"
    (collab / "scripts").mkdir(parents=True)
    (collab / "templates").mkdir()
    (collab / "TASKS.md").write_text(PROTOCOL_HEAD + "\n# 协作任务清单\n", encoding="utf-8")
    (collab / "OWNERS.md").write_text(PROTOCOL_HEAD + "\n# 主审登记\n", encoding="utf-8")
    (collab / "NOTIFY.md").write_text(PROTOCOL_HEAD + "\n# 通知板\n", encoding="utf-8")
    (collab / "ARCHIVE.md").write_text(PROTOCOL_HEAD + "\n# 归档\n", encoding="utf-8")
    (collab / "questions").mkdir()
    (collab / "answers").mkdir()
    (collab / "templates" / "old.md").write_text("old\n", encoding="utf-8")
    # 已铺设项目的真实形态：agent-collab/ 下只 ARCHIVE.md、scripts/、templates/ 入库，
    # 运行态五件套被忽略——否则隔离区里的软链算 untracked，remove 的干净路径会翻车
    (proj / ".gitignore").write_text(
        "agent-collab/*\n!agent-collab/ARCHIVE.md\n!agent-collab/scripts/\n!agent-collab/templates/\n",
        encoding="utf-8")
    for s in scripts:
        shutil.copyfile(SKILL_SCRIPTS / s, collab / "scripts" / s)
    (Path(tmp) / "gitconfig-empty").write_text("", encoding="utf-8")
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


# ———————— 用例区（按测试规格的小节排布） ————————

# 1.1 解释器发现（用例由 #28 落地）

# 1.2 标准流编码 / 1.3 换行（用例由 #19～#22 落地）

# 1.4 符号链接完整性

def case_UT_S04_17(tmp):
    """正常路径回归：依次 create、enter、remove——五项都是指向主树的真符号链接；
    输出与现行一致（固定文案逐字，路径部分不比）；remove 后隔离区目录与分支被
    清理，用例结束不残留（隔离区按 worktree.sh 既有规则建在假项目所在临时目录内）。"""
    proj = make_git_project(tmp)
    env = child_env(tmp)
    wtdir = Path(tmp) / ".proj-worktrees" / "7-demo"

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


# 1.5 账本互斥锁（用例由 #19 落地）

# 1.6 统一入口与铺设脚本 / 1.7 注入段升级 / 1.8 npm 命令行与打包 / 1.9 小瑕疵
# （用例分别由 #28～#39 落地）

# 二、场景测试（ST-S04-01 由 #29 落地；ST-S04-02、ST-S04-03 为 [manual]，不进本回归）

CASES = [
    ("UT-S04-17", case_UT_S04_17),
]


def main():
    return run_cases(CASES, SCENARIO, tmp_prefix="xplat-")


if __name__ == "__main__":
    sys.exit(main())
