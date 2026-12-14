#!/usr/bin/env node
// malpctl——npm 包 @dorname/multiagent-loop-protocol 的命令行入口（详细设计第 12 节）。
// 零依赖：只用 Node 内置模块。代码注释用中文。
// 子命令：
//   init <项目目录> [init.sh 其余参数…] / sync <项目目录> [sync.sh 其余参数…]
//       转发给包内的 init.sh / sync.sh（经定位到的 Bash 执行，路径相对包根解析、
//       不依赖当前目录；Bash 定位顺序见 locateBash；找不到以 1 退出并给指引）。
//   install [--agent <名字[,名字...]>|--all] [--force] [--dry-run]
//       把包内技能目录拷贝到各 agent 的个人技能目录并写入溯源标记（--dry-run 只打印零落盘；
//       目标已有目录但无本渠道标记时拒绝，--force 才先整体备份再覆盖）。
//   uninstall [--agent ...]
//       只删除带本渠道溯源标记的技能目录。
//   doctor
//       只读诊断：依次输出平台与支持等级（详细设计第 1 节的等级表）、Node 版本、Git 与
//       各 CLI 是否可用、Bash 的解析结果（Windows 上不是 Git Bash 时给出设置建议）、
//       python3 / python / py -3 逐个真实执行的探活（带子进程超时；商店占位桩的引导文本
//       不进诊断输出，明确标为不可用）、各技能目录的安装状态。恒以 0 退出，全程不写
//       任何文件；未知/多余参数忽略。
//   version / help / --help / -h
//       打印版本 / 用法；无参数时同样打印用法（退出码与 help 相同，为 0）；
//       未知子命令打印用法并以 2 退出。无参数不会隐式安装。
"use strict";

const { spawnSync } = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");

const PKG_ROOT = path.resolve(__dirname, "..");   // 包根：bin/ 的上级，相对解析不依赖当前目录

function readVersion() {
  // 读包版本（经 fs 读 JSON，不经 require——保持 require 清单只含内置模块）
  const pkg = JSON.parse(fs.readFileSync(path.join(PKG_ROOT, "package.json"), "utf-8"));
  return pkg.version;
}

function usage() {
  return [
    "用法：malpctl <子命令> [参数...]",
    "  init <项目目录> [init.sh 参数...]   铺设项目（转发包内 init.sh，经 Bash 执行）",
    "  sync <项目目录> [sync.sh 参数...]   同步已铺设项目（转发包内 sync.sh，经 Bash 执行）",
    "  team status|stop|restart|start [参数...]   代理执行目标项目 team.sh 生命周期命令（需在当前协议项目内运行）",
    "  install [--agent 名字[,名字...]|--all] [--force] [--dry-run]",
    "                                      安装技能到各 agent 的个人技能目录并写溯源标记",
    "                                      （缺省按本机已有目录推断；已有无标记目录须 --force 整体备份后覆盖）",
    "  uninstall [--agent 名字[,名字...]]  卸载本渠道安装的技能目录（缺省按全部渠道查找）",
    "  doctor                              只读诊断（平台、Node、Git/CLI/Bash/Python 探活、安装状态）",
    "  version                             打印版本",
    "  help / --help                       打印本用法（无参数时同样打印）",
  ].join("\n");
}

// —— Bash 定位（详细设计第 12 节）：MALP_BASH → CLAUDE_CODE_GIT_BASH_PATH → EXEPATH →
//    由 PATH 上的 Git 推导 → 常见安装位置；排除 WSL 启动器（System32 下的 bash.exe）。 ——

function isWsLauncher(p) {
  // WSL 启动器：Windows\System32\bash.exe——调用的是 WSL 而不是 Git Bash，一律排除
  const n = path.win32.basename(p).toLowerCase();
  return n === "bash.exe" && /system32/i.test(p);
}

function usable(p) {
  // 候选可用：是文件、可执行、且不是 WSL 启动器
  try {
    return fs.statSync(p).isFile() && fs.accessSync(p, fs.constants.X_OK) === undefined && !isWsLauncher(p);
  } catch {
    return false;
  }
}

function gitFromPath() {
  // 在 PATH 上找 Git 的可执行文件；只认 Git for Windows 的 git.exe 形态——
  // 返回 PATH 上**全部** git.exe（不遇首个就停）：真实 Git Bash 进程里 PATH 上首首个
  // 是 mingw64\bin\git.exe，系统级安装的 cmd\git.exe 排在后面——每个都可能推导出正确的 Git 目录。
  const dirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  const found = [];
  for (const d of dirs) {
    const cand = path.join(d, "git.exe");
    try {
      if (fs.statSync(cand).isFile() && !found.includes(cand)) found.push(cand);
    } catch { /* 该目录没有，继续 */ }
  }
  return found;
}

function gitDerivedCandidates(gitExes) {
  // 对 PATH 上每个 git.exe 向上逐级（1～3 级父目录）推导 bin/bash.exe 与
  // usr/bin/bash.exe——覆盖 cmd\git.exe（1 级上：bin、usr\bin）、bin\git.exe、
  // mingw64\bin\git.exe（2 级上：usr\bin）、usr\bin\git.exe 等真实安装形态
  const out = [];
  for (const git of gitExes) {
    let dir = path.dirname(git);
    for (let up = 1; up <= 3; up++) {
      dir = path.dirname(dir);
      out.push(path.win32.join(dir, "bin", "bash.exe"));
      out.push(path.win32.join(dir, "usr", "bin", "bash.exe"));
    }
  }
  return out;
}

function pathBashExes() {
  // PATH 上所有目录的 bash.exe 候选——真实 Git Bash 进程里 usr\bin\bash.exe 直接在
  // PATH 上（常见安装位置之前就该试到）；System32 的 WSL 启动器由 usable() 统一排除
  const dirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  return dirs.map((d) => path.win32.join(d, "bash.exe"));
}

function locateBash() {
  const candidates = [];
  // 两个显式来源：所有平台都优先尝试（行为不变）
  if (process.env.MALP_BASH) candidates.push(process.env.MALP_BASH);
  if (process.env.CLAUDE_CODE_GIT_BASH_PATH) candidates.push(process.env.CLAUDE_CODE_GIT_BASH_PATH);
  if (process.platform === "win32") {
    // Windows 导向的来源只在 Windows 上尝试——详细设计第 12 节的定位顺序：
    // MALP_BASH → CLAUDE_CODE_GIT_BASH_PATH → EXEPATH → PATH 上的 Git 推导 →
    // PATH 上非 System32 的 bash.exe → 常见安装位置（全部经 usable() 统一过滤）。
    // 真实 Windows Git Bash 进程取证（MSYSTEM=MINGW64）：EXEPATH 本身已是 bin 目录
    // （如 D:\develop_app\Git\bin）、PATH 上首个 git.exe 是 mingw64\bin\git.exe、
    // usr\bin\bash.exe 直接在 PATH 上——下面三种来源都要覆盖这些形态。
    if (process.env.EXEPATH) {
      // EXEPATH 依次尝试自身（已是 bin 目录）、bin、usr/bin 与上级目录的对应形态
      const parent = path.dirname(process.env.EXEPATH);
      candidates.push(
        path.join(process.env.EXEPATH, "bash.exe"),
        path.join(process.env.EXEPATH, "bin", "bash.exe"),
        path.join(process.env.EXEPATH, "usr", "bin", "bash.exe"),
        path.win32.join(parent, "bin", "bash.exe"),
        path.win32.join(parent, "usr", "bin", "bash.exe"),
      );
    }
    candidates.push(...gitDerivedCandidates(gitFromPath()));
    candidates.push(...pathBashExes());
    const programRoots = [
      process.env.ProgramFiles || "C:\\Program Files",
      process.env["ProgramFiles(x86)"] || "C:\\Program Files (x86)",
    ];
    // 从环境推导常见安装位置：正常 Windows 保留系统目录兜底，测试可用空临时目录隔离。
    for (const root of programRoots) {
      for (const sub of ["bin", "usr\\bin"]) {
        candidates.push(path.win32.join(root, "Git", sub, "bash.exe"));
      }
    }
  } else {
    // Linux 与 macOS（含 WSL）：bash 就在 PATH 上，不需要 Git Bash 定位。
    // 这个分支不能放到末尾兜底——WSL 常挂着 Windows 盘的 Git（PATH 上有 git.exe），
    // 按原顺序会推导出 Windows 的 bash.exe 并选中它，而它看不到 POSIX 路径的脚本
    // （实测退出 127），所以 Windows 来源限定 win32，非 Windows 直接用 PATH 上的 bash。
    for (const d of (process.env.PATH || "").split(path.delimiter).filter(Boolean)) {
      candidates.push(path.join(d, "bash"));
    }
  }
  return candidates.find(usable) || null;
}

function failNoBash() {
  // 找不到 Bash：给出可操作的指引（提及两个环境变量），以 1 退出
  process.stderr.write(
    "[malpctl] 未找到可用的 Bash（Windows 上的 Git Bash）——可设置 MALP_BASH 或 " +
    "CLAUDE_CODE_GIT_BASH_PATH 指向 bash.exe 后重试；WSL 启动器（System32 下的 bash.exe）会被排除。\n");
  process.exit(1);
}

function runScript(script, args) {
  // 经定位到的 Bash 执行包内脚本：路径相对包根解析，不依赖当前目录；退出码透传
  const bash = locateBash();
  if (!bash) failNoBash();
  const r = spawnSync(bash, [path.join(PKG_ROOT, script), ...args], { stdio: "inherit" });
  process.exit(r.status === null ? 1 : r.status);
}

// —— install / uninstall（详细设计第 12 节）：把包内技能拷到各 agent 的个人技能目录，
//    写本渠道溯源标记（文件名不用 install.sh 的 .malp-install.json，两种标记互不相认）。 ——

const SKILL_NAME = "multiagent-loop-protocol";        // 包内技能目录名（=安装后的目录名）
const MARKER = ".malpctl-install.json";               // 本渠道溯源标记（包名、版本、安装时间、文件哈希清单）

function resolveHome() {
  // 跨平台 HOME 解析：Windows 上 Node 的 os.homedir() 忽略 HOME 只看 USERPROFILE，
  // 而 Git Bash 与跨平台测试覆盖 HOME 时须优先认 HOME——无 HOME 再回退 USERPROFILE 与 os.homedir()
  return process.env.HOME || process.env.USERPROFILE || os.homedir();
}

function pathExists(p) {
  // 存在性判断用 lstatSync：悬空软链也算「已存在」（existsSync 会把断链当不存在，
  // 导致覆盖悬空软链时 EEXIST 崩溃，而不是走安全拒绝）
  try {
    fs.lstatSync(p);
    return true;
  } catch {
    return false;
  }
}

function readOwnMarker(markerPath) {
  // 读本渠道溯源标记：JSON 可解析、是对象且 channel === "malpctl" 才算合法；
  // 损坏的 JSON 或别的渠道写的标记返回 null——按无本渠道标记处理：
  // install 安全拒绝（--force 才备份覆盖）、uninstall 保留不动（渠道互认归后续条目）
  try {
    const meta = JSON.parse(fs.readFileSync(markerPath, "utf-8"));
    if (meta && typeof meta === "object" && meta.channel === "malpctl") return meta;
  } catch { /* 损坏或读不了：按无本渠道标记处理 */ }
  return null;
}

const OTHER_MARKER = ".malp-install.json";   // 另一渠道（install.sh --mode copy）的溯源标记文件名

function readOtherMarker(markerPath) {
  // 读另一渠道（install.sh）的溯源标记：JSON 可解析且 skill 名匹配才算——两个渠道互不
  // 认领对方的安装（详细设计第 12 节「两个安装渠道的关系」）；损坏的 JSON 按无标记处理
  // （走「无本渠道有效标记」的一般拒绝路径，不冒认）
  try {
    const meta = JSON.parse(fs.readFileSync(markerPath, "utf-8"));
    if (meta && typeof meta === "object" && meta.skill === SKILL_NAME) return meta;
  } catch { /* 损坏或读不了：按无标记处理 */ }
  return null;
}

function parseAgentList(value, cmd) {
  // --agent 取值：逗号拆分去空后不得为空（--agent=""、--agent=",,," 一律报错以 2 退出）
  const list = value.split(",").filter(Boolean);
  if (list.length === 0) {
    process.stderr.write(`[malpctl] ${cmd} 的 --agent 取值为空。\n`);
    process.exit(2);
  }
  return list;
}
const AGENT_ROOTS = {
  // agent 名 → HOME 下的技能根目录（operator 2026-12-11 的查证记录）
  "claude-code": ".claude/skills",
  "codex": ".agents/skills",
  "agents": ".agents/skills",                          // 与 codex 同一目录，只装一份
  "gemini-cli": ".gemini/skills",
  "cursor": ".cursor/skills",
  "opencode": ".config/opencode/skills",
};

function sha256(p) {
  return crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
}

function hashTree(root, exclude) {
  // 目录的文件哈希清单：相对路径（/ 分隔）→ sha256；exclude 为需跳过的文件名
  const out = {};
  const walk = (dir) => {
    for (const name of fs.readdirSync(dir).sort()) {
      const p = path.join(dir, name);
      if (fs.statSync(p).isDirectory()) walk(p);
      else if (name !== exclude) out[path.relative(root, p).split(path.sep).join("/")] = sha256(p);
    }
  };
  walk(root);
  return out;
}

function copyTree(src, dst) {
  // 递归复制：字节与可执行位都不变（复制后按源 mode 显式对齐，不依赖平台默认）
  fs.mkdirSync(dst, { recursive: true });
  for (const name of fs.readdirSync(src).sort()) {
    const s = path.join(src, name);
    const d = path.join(dst, name);
    const st = fs.statSync(s);
    if (st.isDirectory()) copyTree(s, d);
    else {
      fs.copyFileSync(s, d);
      fs.chmodSync(d, st.mode & 0o777);
    }
  }
}

function checkAgentNames(agents) {
  for (const n of agents) {
    if (!AGENT_ROOTS[n]) {
      process.stderr.write(`[malpctl] 未知 --agent 取值：${n}（可用：${Object.keys(AGENT_ROOTS).join("、")}）\n`);
      process.exit(2);
    }
  }
}

function targetDirs(agents) {
  // agent 名 → 去重后的目标目录列表（codex 与 agents 同目录只装一份，标注归属名字）
  const dirs = [];
  for (const n of agents) {
    const root = AGENT_ROOTS[n];
    const hit = dirs.find((t) => t.root === root);
    if (hit) hit.names.push(n);
    else dirs.push({ root, names: [n] });
  }
  return dirs;
}

const CHANNEL_ROOTS = {
  // 渠道根目录：缺省推断看它——安装前技能根（…/skills）本来就不存在，不能拿它推断
  "claude-code": ".claude",
  "codex": ".agents",
  "agents": ".agents",
  "gemini-cli": ".gemini",
  "cursor": ".cursor",
  "opencode": ".config/opencode",
};

function inferAgents(home) {
  // 缺省按本机已有的渠道根目录推断：有哪个渠道的根目录就装哪个；
  // 什么都没有时装 claude-code 与 codex（详细设计第 12 节）
  const present = [];
  for (const [name, root] of Object.entries(CHANNEL_ROOTS)) {
    if (fs.existsSync(path.join(home, root)) && !present.includes(name)) present.push(name);
  }
  if (present.length === 0) return ["claude-code", "codex"];
  return present;
}

function cmdInstall(args) {
  let force = false;
  let dry = false;
  let agents = null;
  let hasAgentFlag = false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === "--force") force = true;
    else if (a === "--dry-run") dry = true;
    else if (a === "--all") {
      agents = Object.keys(AGENT_ROOTS);
      hasAgentFlag = true;
    } else if (a === "--agent") {
      const v = args[i + 1];
      if (v === undefined) {
        process.stderr.write("[malpctl] --agent 缺取值。\n");
        process.exit(2);
      }
      agents = parseAgentList(v, "install");
      hasAgentFlag = true;
      i++;   // 取值已消费
    } else if (a.startsWith("--agent=")) {
      agents = parseAgentList(a.slice(8), "install");
      hasAgentFlag = true;
    } else {
      process.stderr.write(`[malpctl] install 未知参数：${a}\n`);
      process.exit(2);
    }
  }
  const home = resolveHome();
  if (!hasAgentFlag) agents = inferAgents(home);
  checkAgentNames(agents);
  const srcDir = path.join(PKG_ROOT, "skills", SKILL_NAME);
  const version = readVersion();
  let exitCode = 0;
  for (const t of targetDirs(agents)) {
    const dst = path.join(home, t.root, SKILL_NAME);
    const label = `${t.root}/${SKILL_NAME}（${t.names.join(" / ")}）`;
    const markerPath = path.join(dst, MARKER);
    const writeMarker = () => {
      const meta = {
        channel: "malpctl",
        name: "@dorname/multiagent-loop-protocol",
        version,
        installed_at: new Date().toISOString(),
        files: hashTree(dst, MARKER),
      };
      fs.writeFileSync(markerPath, JSON.stringify(meta, null, 2) + "\n");
    };
    if (dry) {
      const other = pathExists(path.join(dst, OTHER_MARKER)) && readOtherMarker(path.join(dst, OTHER_MARKER));
      const action = !pathExists(dst) ? "将安装"
        : readOwnMarker(markerPath) ? "将更新（本渠道已安装）"
        : other ? "将拒绝——这是另一渠道装的，切换渠道请先在原渠道卸载再重装"
        : `将拒绝（已存在目录但无本渠道有效标记${force ? "，--force 将整体备份后覆盖" : ""}）`;
      process.stdout.write(`[malpctl] ${label}：${action}（--dry-run，零落盘）\n`);
      continue;
    }
    if (!pathExists(dst)) {
      copyTree(srcDir, dst);
      writeMarker();
      process.stdout.write(`[malpctl] ${label}：已安装 ${version}\n`);
      continue;
    }
    const own = readOwnMarker(markerPath);
    if (own) {
      // 本渠道已安装：版本与文件内容都一致 → 已是最新；否则按本渠道安装更新（重装覆盖）
      const same = own.version === version &&
        JSON.stringify(hashTree(dst, MARKER)) === JSON.stringify(hashTree(srcDir));
      if (same) {
        process.stdout.write(`[malpctl] ${label}：已是最新（${version}）\n`);
        continue;
      }
      fs.rmSync(dst, { recursive: true, force: true });
      copyTree(srcDir, dst);
      writeMarker();
      process.stdout.write(`[malpctl] ${label}：已更新到 ${version}\n`);
      continue;
    }
    const otherPath = path.join(dst, OTHER_MARKER);
    const other = pathExists(otherPath) ? readOtherMarker(otherPath) : null;
    if (other && !force) {
      // 另一渠道（install.sh）写的有效标记：互不认领——安装与卸载都拒绝（详细设计第 12 节）
      process.stderr.write(`[malpctl] ${label}：这是另一渠道装的（install.sh），切换渠道请先在原渠道卸载再重装；` +
        "确认覆盖请带 --force（会先如实报出对方标记再整体备份）。\n");
      exitCode = 1;
      continue;
    }
    if (other && force) {
      // --force 覆盖之前：先把对方的标记如实报出来，再整体备份
      process.stdout.write(`[malpctl] ${label}：检测到另一渠道（install.sh）的溯源标记，覆盖前如实报出：\n` +
        fs.readFileSync(otherPath, "utf-8"));
    }
    if (!force) {
      // 目标已存在但没有本渠道有效标记（无标记、损坏 JSON）：拒绝不碰它，
      // 带 --force 才整体备份后覆盖
      process.stderr.write(`[malpctl] ${label}：目录已存在但没有本渠道有效标记——` +
        "请人工核对；确认覆盖请带 --force（会先整体备份再覆盖）。\n");
      exitCode = 1;
      continue;
    }
    // 整体备份（不是删除）：同秒连跑可能撞名，bak 已存在时追加 -1、-2… 递增后缀
    let bak = `${dst}.bak-${Math.floor(Date.now() / 1000)}`;
    for (let n = 1; pathExists(bak); n++) bak = `${dst}.bak-${Math.floor(Date.now() / 1000)}-${n}`;
    fs.renameSync(dst, bak);   // 原内容（含悬空软链形态）整体移进备份
    copyTree(srcDir, dst);
    writeMarker();
    process.stdout.write(`[malpctl] ${label}：原目录无有效标记，已整体备份到 ${bak} 后覆盖安装 ${version}\n`);
  }
  process.exitCode = exitCode;
}

function cmdUninstall(args) {
  // 严格校验：只接受 --agent <值> / --agent=<值>；未知参数或位置参数（如漏写 --agent 的
  // "uninstall claude-code"）一律以 2 退出且零删除——静默全渠道卸载是数据安全事故
  let agents = null;
  let hasAgentFlag = false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === "--agent") {
      const v = args[i + 1];
      if (v === undefined) {
        process.stderr.write("[malpctl] --agent 缺取值。\n");
        process.exit(2);
      }
      agents = parseAgentList(v, "uninstall");
      hasAgentFlag = true;
      i++;   // 取值已消费
    } else if (a.startsWith("--agent=")) {
      agents = parseAgentList(a.slice(8), "uninstall");
      hasAgentFlag = true;
    } else {
      process.stderr.write(`[malpctl] uninstall 未知参数：${a}` +
        "（须用 --agent <名字[,名字...]> 指定渠道；不指定渠道的全量卸载请直接运行 malpctl uninstall）\n");
      process.exit(2);
    }
  }
  const home = resolveHome();
  const names = hasAgentFlag ? agents : Object.keys(AGENT_ROOTS);
  checkAgentNames(names);
  let exitCode = 0;
  for (const t of targetDirs(names)) {
    const dst = path.join(home, t.root, SKILL_NAME);
    if (!pathExists(dst)) continue;
    if (readOwnMarker(path.join(dst, MARKER))) {
      fs.rmSync(dst, { recursive: true, force: true });
      process.stdout.write(`[malpctl] ${t.root}/${SKILL_NAME}：已卸载\n`);
    } else if (readOtherMarker(path.join(dst, ".malp-install.json"))) {
      // 另一渠道（install.sh）写的有效标记：互不认领——卸载拒绝、目录与标记字节不变
      //（区别于普通无标记目录的「保留不动」）
      process.stderr.write(`[malpctl] ${t.root}/${SKILL_NAME}：这是另一渠道装的（install.sh），` +
        "切换渠道请先在原渠道卸载再重装。\n");
      exitCode = 1;
    } else {
      process.stdout.write(`[malpctl] ${t.root}/${SKILL_NAME}：无本渠道有效溯源标记，保留不动\n`);
    }
  }
  process.exitCode = exitCode;
}

function platformSupport() {
  // 平台与支持等级（详细设计第 1 节的等级表；不写契约之外的行）
  if (process.platform === "linux") {
    let wsl = false;
    try {
      wsl = fs.readFileSync("/proc/version", "utf-8").toLowerCase().includes("microsoft");
    } catch { /* 读不到 /proc/version：按原生 Linux 处理 */ }
    return wsl ? "WSL（完整支持）" : "Linux（完整支持）";
  }
  if (process.platform === "darwin") return "macOS（支持）";
  if (process.platform === "win32") {
    const bash = locateBash();
    const gitBash = bash !== null && /git/i.test(bash);
    return gitBash ? "Windows 原生 + Git Bash（有条件支持）"
                   : "Windows 原生，无 Git for Windows（不支持）";
  }
  return `${process.platform}（未知平台）`;
}

function probeCmd(argv, timeoutMs) {
  // 真实执行一次探活，带子进程超时；stdout/stderr 一律捕获不透传——占位桩的引导文本
  // 不得混进诊断输出。Windows 经 cmd.exe /d /s /c 启动，让 PATHEXT 中的 .cmd 与
  // 无扩展名可执行命令走系统同一解析规则；参数仍由 spawnSync 逐项转义，不拼用户输入。
  const windows = process.platform === "win32";
  const executable = windows ? (process.env.ComSpec || process.env.COMSPEC || "cmd.exe") : argv[0];
  const args = windows ? ["/d", "/s", "/c", argv[0], ...argv.slice(1)] : argv.slice(1);
  const r = spawnSync(executable, args, {
    timeout: timeoutMs || 10000,
    encoding: "utf-8",
    stdio: ["ignore", "pipe", "pipe"],   // stdin 接空（对齐 malp_find_python 的 </dev/null），
  });                                    // 防止被测外部 CLI 尝试读 stdin 而阻塞到超时
  // 占位桩退出码在 cmd 层为 9009、经 Bash 时可能被截断为 49，故同时识别引导文本；
  // 文本只用于判定，不混进 doctor 输出。
  if (r.error) return { ok: false, stub: false };
  if (r.status === 0) return { ok: true, stub: false };
  const text = `${r.stdout || ""}\n${r.stderr || ""}`;
  const stub = r.status === 9009 || /Python was not found|Microsoft Store/i.test(text);
  return { ok: false, stub };
}

function cmdDoctor(args) {
  // 只读诊断（详细设计第 1、12 节）：恒以 0 退出，全程不写任何文件；未知/多余参数忽略
  void args;
  const out = [];
  out.push(`[malpctl] 平台与支持等级：${platformSupport()}`);
  out.push(`[malpctl] Node 版本：${process.version}`);
  // Git 与各 CLI 是否可用：真实执行一次 --version，退出码为准
  const cli = [];
  for (const [name, argv] of [["Git", ["git", "--version"]],
                              ["claude", ["claude", "--version"]],
                              ["codex", ["codex", "--version"]],
                              ["gemini", ["gemini", "--version"]]]) {
    cli.push(`${name}：${probeCmd(argv).ok ? "可用" : "不可用"}`);
  }
  out.push(`[malpctl] Git 与各 CLI：${cli.join("；")}`);
  // Bash 的解析结果（复用 locateBash 的定位顺序）；Windows 上不是 Git Bash 时给设置建议
  const bash = locateBash();
  if (bash === null) {
    out.push("[malpctl] Bash：未找到——可设置 MALP_BASH 或 CLAUDE_CODE_GIT_BASH_PATH 指向 bash（Windows 为 bash.exe）");
  } else if (process.platform === "win32" && !/git/i.test(bash)) {
    out.push(`[malpctl] Bash：${bash}（不是 Git Bash——建议设置 CLAUDE_CODE_GIT_BASH_PATH 指向 Git Bash 的 bash.exe）`);
  } else {
    out.push(`[malpctl] Bash：${bash}`);
  }
  // Python 探活：python3、python、py -3 逐个真实执行；占位桩明确标为不可用
  const py = [];
  for (const argv of [["python3", "-c", "import sys"],
                      ["python", "-c", "import sys"],
                      ["py", "-3", "-c", "import sys"]]) {
    const r = probeCmd(argv);
    const label = argv[0] === "py" ? "py -3" : argv[0];
    py.push(r.ok ? `${label}：可用` : `${label}：不可用${r.stub ? "（Windows 商店占位桩）" : ""}`);
  }
  out.push(`[malpctl] Python 探活：${py.join("；")}`);
  // 各技能目录的安装状态（复用 targetDirs：codex 与 agents 同目录只报一份，标注两个名字）
  const home = resolveHome();
  for (const t of targetDirs(Object.keys(AGENT_ROOTS))) {
    const dst = path.join(home, t.root, SKILL_NAME);
    let state;
    if (!pathExists(dst)) state = "未安装";
    else if (readOwnMarker(path.join(dst, MARKER))) state = "已安装（本渠道）";
    else if (readOtherMarker(path.join(dst, ".malp-install.json"))) state = "另一渠道（install.sh）已安装";
    else state = "已存在目录但无本渠道有效标记";
    out.push(`[malpctl] 技能目录 ${t.root}/${SKILL_NAME}（${t.names.join(" / ")}）：${state}`);
  }
  process.stdout.write(out.join("\n") + "\n");
  // 恒以 0 退出：不设置非零 exitCode，全程只读零落盘
}

function findProjectDir(cwd) {
  // 从 cwd 向上查找 agent-collab/ 目录，返回项目根（与 team.sh 同法）
  let dir = path.resolve(cwd);
  while (true) {
    if (fs.existsSync(path.join(dir, "agent-collab"))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return null;
}

function cmdTeam(args) {
  // 代理执行目标项目 agent-collab/scripts/team.sh 的生命周期命令（ai-manage-team-lifecycle）
  const sub = args[0];
  if (!sub) {
    process.stderr.write("[malpctl] team 缺子命令（status/stop/restart/start）。\n");
    process.exit(2);
  }
  if (!["status", "stop", "restart", "start"].includes(sub)) {
    process.stderr.write(`[malpctl] team 未知子命令：${sub}\n`);
    process.exit(2);
  }
  const proj = findProjectDir(process.cwd());
  if (!proj) {
    process.stderr.write("[malpctl] 未找到 agent-collab/（请在协议项目内运行）\n");
    process.exit(2);
  }
  const bash = locateBash();
  if (!bash) failNoBash();
  const script = path.join(proj, "agent-collab", "scripts", "team.sh");
  const r = spawnSync(bash, [script, sub, ...args.slice(1)], { stdio: "inherit" });
  process.exit(r.status === null ? 1 : r.status);
}

function main(argv) {
  const cmd = argv[0];
  if (!cmd) {
    process.stdout.write(usage() + "\n");
    return;                                   // 无参数：只打印用法，退出码 0，不隐式安装
  }
  switch (cmd) {
    case "init":
    case "sync": {
      if (!argv[1]) {
        process.stderr.write(`[malpctl] ${cmd} 缺项目目录参数。\n用法：malpctl ${cmd} <项目目录> [${cmd}.sh 其余参数...]\n`);
        process.exit(2);
      }
      if (cmd === "sync") {
        // sync.sh 只接受 --project <目录>：把用法里的 <项目目录> 转成 --project 形式，
        // 其余参数原样跟在后面（malpctl sync <目录> --dry-run → sync.sh --project <目录> --dry-run）
        const [project, ...rest] = argv.slice(1);
        runScript("skills/multiagent-loop-protocol/scripts/sync.sh", ["--project", project, ...rest]);
      } else {
        // init.sh 接受位置参数：<项目目录> 原样透传
        runScript("skills/multiagent-loop-protocol/scripts/init.sh", argv.slice(1));
      }
      break;
    }
    case "install":
      cmdInstall(argv.slice(1));
      break;
    case "uninstall":
      cmdUninstall(argv.slice(1));
      break;
    case "team":
      cmdTeam(argv.slice(1));
      break;
    case "doctor":
      cmdDoctor(argv.slice(1));
      break;
    case "version":
      process.stdout.write(`malpctl ${readVersion()}\n`);
      break;
    case "help":
    case "--help":
    case "-h":
      process.stdout.write(usage() + "\n");
      break;
    default:
      process.stderr.write(`[malpctl] 未知子命令：${cmd}\n${usage()}\n`);
      process.exit(2);
  }
}

main(process.argv.slice(2));
