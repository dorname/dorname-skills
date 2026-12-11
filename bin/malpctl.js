#!/usr/bin/env node
// malpctl——npm 包 @dorname/multiagent-loop-protocol 的命令行入口（详细设计第 12 节）。
// 零依赖：只用 Node 内置模块。代码注释用中文。
// 子命令：
//   init <项目目录> [init.sh 其余参数…] / sync <项目目录> [sync.sh 其余参数…]
//       转发给包内的 init.sh / sync.sh（经定位到的 Bash 执行，路径相对包根解析、
//       不依赖当前目录；Bash 定位顺序见 locateBash；找不到以 1 退出并给指引）。
//   install / uninstall / doctor
//       本版本只保留分发入口，打印「尚未实现，见帮助」并以 1 退出，不产生任何副作用。
//   version / help / --help / -h
//       打印版本 / 用法；无参数时同样打印用法（退出码与 help 相同，为 0）；
//       未知子命令打印用法并以 2 退出。无参数不会隐式安装。
"use strict";

const { spawnSync } = require("child_process");
const fs = require("fs");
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
    "  install [--agent ...] [--force] [--dry-run]",
    "                                      安装技能到各 agent 的个人技能目录（本版本尚未实现）",
    "  uninstall [--agent ...]             卸载本渠道安装的技能目录（本版本尚未实现）",
    "  doctor                              只读诊断（本版本尚未实现）",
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
  // POSIX 系统的 git 与 Git Bash 无关，从这里推导不出目标 Bash。
  const dirs = (process.env.PATH || "").split(path.delimiter).filter(Boolean);
  for (const d of dirs) {
    const cand = path.join(d, "git.exe");
    try {
      if (fs.statSync(cand).isFile()) return cand;
    } catch { /* 该目录没有，继续 */ }
  }
  return null;
}

function locateBash() {
  const candidates = [];
  // 两个显式来源：所有平台都优先尝试（行为不变）
  if (process.env.MALP_BASH) candidates.push(process.env.MALP_BASH);
  if (process.env.CLAUDE_CODE_GIT_BASH_PATH) candidates.push(process.env.CLAUDE_CODE_GIT_BASH_PATH);
  if (process.platform === "win32") {
    // Windows 导向的三个来源只在 Windows 上尝试——详细设计第 12 节的定位顺序面向 Windows
    if (process.env.EXEPATH) candidates.push(path.join(process.env.EXEPATH, "bin", "bash.exe"));
    const git = gitFromPath();
    if (git) candidates.push(path.join(path.dirname(path.dirname(git)), "bin", "bash.exe"));
    for (const dir of [
      "C:\\Program Files\\Git\\bin",
      "C:\\Program Files\\Git\\usr\\bin",
      "C:\\Program Files (x86)\\Git\\bin",
    ]) {
      candidates.push(path.win32.join(dir, "bash.exe"));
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
    case "uninstall":
    case "doctor":
      // 分发入口占位：只打印一句提示，不产生任何副作用（实现归后续条目）
      process.stdout.write(`[malpctl] ${cmd} 尚未实现，见帮助（malpctl help）。\n`);
      process.exit(1);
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
