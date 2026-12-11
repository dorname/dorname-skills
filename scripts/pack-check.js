#!/usr/bin/env node
// pack-check——npm 打包内容检查（详细设计第 12 节）。零依赖：只用 Node 内置模块。
// 用法：node scripts/pack-check.js [--self-test]
//   缺省：经 npm pack --dry-run --json 取打包清单（零 tarball 落盘、不联网、不执行
//   npm publish 含 dry-run），对清单逐条断言——只含白名单路径、全部为 LF、脚本与命令
//   行保留可执行位、SKILL.md 元数据符合 Agent Skills 规范、不含本机绝对路径与疑似
//   凭据、bin 映射目标存在且可执行、清单实际覆盖命令行文件与 LICENSE、包内协议脚本
//   目录完整（10 个脚本与全部模板）。
//   任一断言不过：打印是哪一条、涉及哪些文件，退出码非 0；全过打印摘要，退出码 0。
//   --self-test：在系统临时目录（os.tmpdir()）的包副本上逐个制造 8 种违规，断言每一
//   种都被同一套检查函数查出（不另写一份判定），finally 清理全部临时副本。
"use strict";

const { spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const PKG_ROOT = path.resolve(__dirname, "..");
const SKILL_DIR = "skills/multiagent-loop-protocol";
const SKILL_MD = `${SKILL_DIR}/SKILL.md`;
const BIN_TARGET = "bin/malpctl.js";
// 协议脚本清单（与 sync.sh/init.sh 的 PROTO_SCRIPTS 一致，含 install.sh 共 10 个）
const SCRIPTS = ["ask.sh", "init.sh", "install.sh", "lint.py", "malp", "permissions.sh",
  "sync.sh", "team.sh", "watch.sh", "worktree.sh"];
// 白名单：package.json files 的四条目展开 + npm 隐式包含的 package.json 自身
const ALLOWED_EXACT = ["LICENSE", "README.md", "package.json"];
const ALLOWED_PREFIXES = ["bin/", `${SKILL_DIR}/`];
// 必需模板：显式列出（不能靠 readdir 动态收集——包内删掉一个模板时那样会查不出缺失）
const TEMPLATES = ["ARCHIVE.md", "GOAL.md", "NOTIFY.md", "OWNERS.md", "TASKS.md",
  "injection-history.json", "onboarding.md", "result.md"];

// 「本机绝对路径」检测：开发者个人主目录形态（/home/、/Users/、/root/、C:\Users\）——
// 不含 /usr/bin/bash、/proc/version、C:\Program Files\Git\... 这类合法通用路径
const ABS_PATH_RE = /\/home\/|\/Users\/|\/root\/|C:\\Users\\/i;
// 「疑似凭据」检测：高置信凭据模式（私有密钥头与常见云/服务令牌前缀），避免误杀文档
const CREDENTIAL_RES = [
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /AKIA[0-9A-Z]{16}/,                 // AWS Access Key
  /ghp_[A-Za-z0-9]{36}/,              // GitHub personal access token
  /npm_[A-Za-z0-9]{36}/,              // npm token
  /sk-[A-Za-z0-9_-]{20,}/,            // OpenAI 风格密钥
];

function isExecutablePath(p) {
  // 脚本与命令行：协议脚本目录与 bin/ 之下的文件必须保留可执行位
  return p.startsWith(`${SKILL_DIR}/scripts/`) || p.startsWith("bin/");
}

function checkAll(root, files, pkg, modeOf) {
  // 打包内容的核心检查（缺省流程与 --self-test 共用这一份判定）：
  // root=包根目录，files=打包清单的相对路径数组，pkg=package.json 解析对象，
  // modeOf(rel)=可选的可执行位来源——Windows NTFS 的 fs.statSync 恒无 0o111 位，
  // 由调用方经 git ls-files -s 读取 Git 索引 POSIX 模式传入（Windows 上 git 索引
  // 精确保留 100755/100644）；缺省（Linux/macOS）读 fs.statSync(p).mode 并以
  // fs.accessSync(p, X_OK) 校验，行为与原实现一致。
  // 返回违规数组：[{ rule, detail }]，为空即全部通过。
  if (typeof modeOf !== "function") {
    modeOf = (rel) => {
      const p = path.join(root, rel);
      let mode = fs.statSync(p).mode;
      try {
        fs.accessSync(p, fs.constants.X_OK);
      } catch {
        mode &= ~0o111;   // accessSync 不通过：按不可执行（与原 ⑤ 的判定一致）
      }
      return mode;
    };
  }
  const problems = [];
  const fail = (rule, detail) => problems.push({ rule, detail });

  // ① 白名单：打包清单只含 package.json files 白名单展开的路径
  const inWhitelist = (p) =>
    ALLOWED_EXACT.includes(p) || ALLOWED_PREFIXES.some((pre) => p.startsWith(pre));
  const extra = files.filter((p) => !inWhitelist(p));
  if (extra.length) fail("白名单", `打包清单含白名单之外的路径：${extra.join("、")}`);

  // ② 覆盖完整性：命令行文件、LICENSE 与包内协议脚本目录（10 个脚本 + 全部模板）必须都在清单里
  const templatesDir = path.join(root, SKILL_DIR, "templates");
  const present = fs.existsSync(templatesDir)
    ? fs.readdirSync(templatesDir).filter((n) => fs.statSync(path.join(templatesDir, n)).isFile())
    : [];
  // 必需模板用显式常量（包内删模板也查得出缺失），目录里多出的现有文件取并集一并覆盖
  const templates = [...new Set([...TEMPLATES, ...present])];
  const required = ["LICENSE", BIN_TARGET,
    ...SCRIPTS.map((s) => `${SKILL_DIR}/scripts/${s}`),
    ...templates.map((t) => `${SKILL_DIR}/templates/${t}`)];
  const missing = required.filter((p) => !files.includes(p));
  if (missing.length) fail("覆盖完整性", `清单未覆盖必需文件：${missing.join("、")}`);

  // ③ 逐文件：全 LF、可执行位、本机绝对路径、疑似凭据
  const lfBad = [];
  const execBad = [];
  const absBad = [];
  const credBad = [];
  for (const rel of files) {
    const p = path.join(root, rel);
    let data;
    try {
      data = fs.readFileSync(p);
    } catch (e) {
      lfBad.push(`${rel}（读不了：${e.code}）`);
      continue;
    }
    if (data.includes(0x0d)) lfBad.push(rel);   // CRLF 或裸 CR 都算 LF 违规
    if (isExecutablePath(rel) && !((modeOf(rel) || 0) & 0o111)) execBad.push(rel);
    const text = data.toString("utf-8");
    if (ABS_PATH_RE.test(text)) absBad.push(rel);   // 两个独立 if：同文件同含两类问题时都报
    if (CREDENTIAL_RES.some((re) => re.test(text))) credBad.push(rel);
  }
  if (lfBad.length) fail("全 LF", `以下文件含 CR（应为 LF）：${lfBad.slice(0, 8).join("、")}${lfBad.length > 8 ? "…" : ""}`);
  if (execBad.length) fail("可执行位", `脚本/命令行文件丢失可执行位：${execBad.slice(0, 8).join("、")}`);
  if (absBad.length) fail("本机绝对路径", `以下文件含开发者主目录形态的绝对路径：${absBad.slice(0, 8).join("、")}`);
  if (credBad.length) fail("疑似凭据", `以下文件命中高置信凭据模式：${credBad.slice(0, 8).join("、")}`);

  // ④ SKILL.md 元数据符合 Agent Skills 规范（name/description 必填，compatibility 可选）
  const fm = frontmatterOf(path.join(root, SKILL_MD));
  if (!fm) {
    fail("SKILL.md 元数据", "读不到 frontmatter");
  } else {
    const name = fm.name || "";
    if (!(name.length <= 64 && /^[a-z0-9-]+$/.test(name))) {
      fail("SKILL.md 元数据", `name 不合规（≤64 字符、小写字母数字连字符）：${name}`);
    }
    if (name !== "multiagent-loop-protocol") {
      fail("SKILL.md 元数据", `name 应与技能目录同名：${name || "（缺）"}`);
    }
    const desc = fm.description || "";
    if (!desc || desc.length > 1024) {
      fail("SKILL.md 元数据", `description 须非空且 ≤1024 字符（现为 ${desc.length}）`);
    }
    if ("compatibility" in fm && (fm.compatibility || "").length > 500) {
      fail("SKILL.md 元数据", `compatibility ≤500 字符（现为 ${(fm.compatibility || "").length}）`);
    }
  }

  // ⑤ bin 映射目标存在且可执行（可执行判定统一走 modeOf：Windows 走 Git 索引 POSIX 模式）
  const binMap = (pkg && pkg.bin) || {};
  for (const [binName, rel] of Object.entries(binMap)) {
    const p = path.join(root, rel);
    let exec = false;
    try {
      exec = fs.statSync(p).isFile() && Boolean((modeOf(rel) || 0) & 0o111);
    } catch { /* 不存在即不可执行 */ }
    if (!exec) fail("bin 映射", `${binName} → ${rel} 不存在或不可执行`);
  }
  return problems;
}

function frontmatterOf(file) {
  // 解析 SKILL.md 的 YAML frontmatter（--- … ---）为键值对象；读不到返回 null
  try {
    const text = fs.readFileSync(file, "utf-8");
    const m = text.match(/^---\s*\n([\s\S]*?)\n---\s*\n/);
    if (!m) return null;
    const meta = {};
    let lastKey = null;
    for (const line of m[1].split("\n")) {
      if (/^\s/.test(line) && lastKey) {
        // YAML 多行缩进续行 / 块标量（| 或 >）：并入上一键的取值，避免截断
        meta[lastKey] += "\n" + line.trim();
        continue;
      }
      const kv = line.match(/^([A-Za-z_][\w-]*):\s*(.*)$/);
      if (kv) {
        lastKey = kv[1];
        meta[lastKey] = kv[2].trim();
      }
    }
    return meta;
  } catch {
    return null;
  }
}

function npmManifest() {
  // 经 npm pack --dry-run --json 取打包清单（零 tarball 落盘；不联网、不执行 npm
  // publish 含 dry-run）。跨平台调用 npm：Windows 上是 npm.cmd（需经 shell 启动）。
  const npmCmd = process.platform === "win32" ? "npm.cmd" : "npm";
  const r = spawnSync(npmCmd, ["pack", "--dry-run", "--json"], {
    cwd: PKG_ROOT, encoding: "utf-8", timeout: 120000, maxBuffer: 32 * 1024 * 1024,
    shell: process.platform === "win32",
  });
  if (r.status !== 0 || r.error) {
    process.stderr.write(`[pack-check] npm pack --dry-run --json 失败：${r.stderr || r.error}\n`);
    process.exit(1);
  }
  const data = JSON.parse(r.stdout);
  const entry = Array.isArray(data) ? data[0] : data;
  return (entry.files || []).map((f) => f.path);
}

// —— --self-test：同一套 checkAll，逐个制造违规并断言被查出 ——

function copyTree(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const name of fs.readdirSync(src).sort()) {
    const s = path.join(src, name);
    const d = path.join(dst, name);
    if (fs.statSync(s).isDirectory()) copyTree(s, d);
    else {
      fs.copyFileSync(s, d);
      fs.chmodSync(d, fs.statSync(s).mode & 0o777);
    }
  }
}

function buildPackageCopy(dst) {
  // 在 dst 构造一份干净的包副本：白名单内容 + package.json；返回其 pkg 对象。
  // 只复制 SKILL_DIR 本身——复制整个 skills/ 会把白名单外的目录（如 skills/_template/）
  // 带进干净副本，基线自带违规会让自检假绿
  fs.mkdirSync(path.join(dst, "bin"), { recursive: true });
  copyTree(path.join(PKG_ROOT, SKILL_DIR), path.join(dst, SKILL_DIR));
  fs.copyFileSync(path.join(PKG_ROOT, BIN_TARGET), path.join(dst, BIN_TARGET));
  fs.chmodSync(path.join(dst, BIN_TARGET), fs.statSync(path.join(PKG_ROOT, BIN_TARGET)).mode & 0o777);
  for (const f of ["LICENSE", "README.md"]) {
    fs.copyFileSync(path.join(PKG_ROOT, f), path.join(dst, f));
  }
  const pkg = JSON.parse(fs.readFileSync(path.join(PKG_ROOT, "package.json"), "utf-8"));
  fs.writeFileSync(path.join(dst, "package.json"), JSON.stringify(pkg, null, 2) + "\n");
  return pkg;
}

function enumerate(root) {
  // 副本的文件清单（等价于 npm 清单的相对路径形态）；跳过 .git——--self-test 在
  // Windows 副本里会建最小 Git 索引，.git 目录不能进清单
  const out = [];
  const walk = (dir, rel) => {
    for (const name of fs.readdirSync(dir).sort()) {
      if (dir === root && name === ".git") continue;
      const p = path.join(dir, name);
      const r = rel ? `${rel}/${name}` : name;
      if (fs.statSync(p).isDirectory()) walk(p, r);
      else out.push(r);
    }
  };
  walk(root, "");
  return out;
}

function gitIndexModeOf(root) {
  // Windows：经 git ls-files -s 读取 root 的 Git 索引 POSIX 模式映射（rel → 八进制
  // mode 解析为数字）——NTFS 的 fs.statSync 恒 0o100666 无 0o111 位，而 git 索引
  // 精确保留 100755/100644。索引读不到（如 root 非 git 仓库）返回 null，调用方回退
  // fs.statSync 缺省判定。
  const r = spawnSync("git", ["-c", "core.quotePath=false", "ls-files", "-s"], {
    cwd: root, encoding: "utf-8", timeout: 60000, maxBuffer: 32 * 1024 * 1024,
  });
  if (r.status !== 0) return null;
  const map = {};
  // 行格式：<mode> <hash> <stage>\t<path>，mode 为八进制文本
  for (const line of r.stdout.split("\n")) {
    const m = line.match(/^(\d+) [0-9a-f]+ (\d+)\t(.+)$/);
    if (m) map[m[3]] = parseInt(m[1], 8);
  }
  return (rel) => (map[rel] !== undefined ? map[rel] : 0);
}

function seedGitIndex(dst, execRel) {
  // Windows 副本的最小 Git 索引：init + add -A + 对可执行路径 update-index --chmod=+x；
  // execRel 为 null 时是「丢失可执行位」变异——对该路径 update-index --chmod=-x
  if (process.platform !== "win32") return;   // POSIX 照旧用 fs.chmod，不需要索引
  const git = (gitArgs) => {
    const r = spawnSync("git", gitArgs, { cwd: dst, encoding: "utf-8", timeout: 60000, maxBuffer: 32 * 1024 * 1024 });
    if (r.status !== 0) throw new Error(`git ${gitArgs.join(" ")} 失败：${r.stderr}`);
  };
  git(["init", "-q"]);
  git(["add", "-A"]);
  for (const rel of enumerate(dst)) {
    if (isExecutablePath(rel)) git(["update-index", "--chmod=+x", rel]);
  }
  if (execRel) git(["update-index", "--chmod=-x", execRel]);
}

function selfTest() {
  // 8 种违规：每一种构造一个临时包副本，用与主流程同一套 checkAll 断言「被查出」
  // 且命中的是预期的那条规则；全部临时副本落 os.tmpdir() 并在 finally 清理。
  const longCompat = `x`.repeat(501);
  const cases = [
    ["多出的文件", (dst, pkg) => {
      fs.writeFileSync(path.join(dst, "extra.txt"), "白名单外的文件\n");
      pkg.files.push("extra.txt");
    }, "白名单"],
    ["CRLF", (dst) => {
      const p = path.join(dst, SKILL_MD);
      fs.writeFileSync(p, fs.readFileSync(p, "utf-8").replace(/\n/g, "\r\n"));
    }, "全 LF"],
    ["丢失可执行位", (dst) => {
      // Windows NTFS 无 POSIX 位：经 Git 索引把 bin 目标标为不可执行（modeOf 从索引读取）；
      // POSIX 照旧 fs.chmod
      if (process.platform === "win32") {
        seedGitIndex(dst, BIN_TARGET);
      } else {
        fs.chmodSync(path.join(dst, BIN_TARGET), 0o644);
      }
    }, "可执行位"],
    ["超长的 compatibility", (dst) => {
      const p = path.join(dst, SKILL_MD);
      // 先移除 frontmatter 里已有的 compatibility 键行与其多行缩进续行——#40 落地后
      // SKILL.md 会有正常的 compatibility 字段，YAML 同键后行覆盖前行，不移除会使
      // 超长取值失效、自检与 UT-S04-43 假红
      const lines = fs.readFileSync(p, "utf-8").split("\n");
      let inFm = false, seenEnd = false, skipping = false;
      const kept = [];
      for (const line of lines) {
        if (!seenEnd && line.trim() === "---") {
          if (!inFm) inFm = true;
          else seenEnd = true;
          kept.push(line);
          continue;
        }
        if (inFm && !seenEnd) {
          if (/^compatibility:/.test(line)) { skipping = true; continue; }   // 键行移除
          if (skipping && /^\s/.test(line)) continue;                        // 缩进续行移除
          skipping = false;
        }
        kept.push(line);
      }
      fs.writeFileSync(p, kept.join("\n").replace("\n---\n", `\ncompatibility: ${longCompat}\n---\n`));
    }, "SKILL.md 元数据"],
    ["本机绝对路径", (dst) => {
      const p = path.join(dst, "README.md");
      fs.writeFileSync(p, fs.readFileSync(p, "utf-8") + "\n示例：安装到 /home/alice/work/demo。\n");
    }, "本机绝对路径"],
    ["疑似凭据", (dst) => {
      const p = path.join(dst, "README.md");
      fs.writeFileSync(p, fs.readFileSync(p, "utf-8") +
        "\n示例令牌：ghp_0123456789abcdefghijklmnopqrstuvwxyzABC\n");
    }, "疑似凭据"],
    ["缺 LICENSE", (dst) => {
      fs.rmSync(path.join(dst, "LICENSE"), { force: true });
    }, "覆盖完整性"],
    ["bin 映射的目标缺失", (dst) => {
      fs.rmSync(path.join(dst, BIN_TARGET), { force: true });
    }, "bin 映射"],
  ];

  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "pack-check-self-"));
  let ok = true;
  try {
    // Windows 上 modeOf 走 Git 索引 POSIX 模式；Linux/macOS 为 undefined（fs.statSync 缺省）
    const win = process.platform === "win32";
    // 先对一份未变异的干净副本跑同一套检查：基线必须 0 违规——否则副本被白名单外
    // 内容污染，各项「命中」都是假绿，自检直接报错退出 1
    const baseline = path.join(tmp, "baseline");
    const basePkg = buildPackageCopy(baseline);
    seedGitIndex(baseline, null);
    const baselineModeOf = win ? gitIndexModeOf(baseline) : undefined;
    const baselineProblems = checkAll(baseline, enumerate(baseline), basePkg, baselineModeOf);
    if (baselineProblems.length) {
      process.stderr.write("[pack-check] --self-test 干净副本基线自带违规（自检会假绿）：" +
        baselineProblems.map((p) => `${p.rule}：${p.detail}`).join(" | ") + "\n");
      process.exit(1);
    }
    let i = 0;
    for (const [name, mutate, expectedRule] of cases) {
      const dst = path.join(tmp, `case-${i++}`);
      const pkg = buildPackageCopy(dst);
      seedGitIndex(dst, null);
      mutate(dst, pkg);
      const problems = checkAll(dst, enumerate(dst), pkg,
        win ? gitIndexModeOf(dst) : undefined);
      const hit = problems.some((p) => p.rule === expectedRule);
      if (hit) {
        process.stdout.write(`✓ 自检命中：${name}（规则：${expectedRule}）\n`);
      } else {
        ok = false;
        process.stdout.write(`✗ 自检未命中：${name}（期望规则：${expectedRule}；查出：` +
          `${problems.map((p) => p.rule).join("、") || "无"})\n`);
      }
    }
  } finally {
    // Windows 的 .git/objects 可能含只读文件：放宽写位 + 重试，避免 EPERM 残留
    for (const name of fs.readdirSync(tmp)) {
      try {
        fs.chmodSync(path.join(tmp, name), 0o755);
      } catch { /* 清理兜底失败不掩盖主流程结果 */ }
    }
    fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  }
  if (!ok) {
    process.stderr.write("[pack-check] --self-test 存在未命中的违规场景\n");
    process.exit(1);
  }
  process.stdout.write("[pack-check] --self-test：8 种违规全部被同一套检查查出\n");
}

function main(argv) {
  if (argv[0] === "--self-test") {
    selfTest();
    return;
  }
  const files = npmManifest();
  const pkg = JSON.parse(fs.readFileSync(path.join(PKG_ROOT, "package.json"), "utf-8"));
  // Windows：可执行位经 Git 索引 POSIX 模式（NTFS 无 0o111 位）；索引读不到回退 statSync
  const modeOf = process.platform === "win32" ? gitIndexModeOf(PKG_ROOT) : undefined;
  const problems = checkAll(PKG_ROOT, files, pkg, modeOf);
  if (problems.length) {
    for (const p of problems) {
      process.stderr.write(`[pack-check] 违规（${p.rule}）：${p.detail}\n`);
    }
    process.stderr.write(`[pack-check] 打包检查未通过：${problems.length} 条违规（清单 ${files.length} 个文件）\n`);
    process.exit(1);
  }
  process.stdout.write(`[pack-check] 打包检查通过：清单 ${files.length} 个文件，白名单/LF/可执行位/元数据/凭据/完整性全部符合\n`);
}

main(process.argv.slice(2));
