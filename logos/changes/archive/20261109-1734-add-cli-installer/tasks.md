# 实现任务

## [code] 代码实现

- [x] scripts/install.sh 新增 — 纯 bash：--cli claude|codex|agents|both（缺省 both）/ --mode link|copy（缺省 link）/ --force / --uninstall；HOME 用脚本内 ${HOME}（不依赖调用方 ~ 展开）；源定位经 BASH_SOURCE 校验 SKILL.md 存在；link=软链 git pull 即更新，copy=cp -R + .malp-install.json 溯源标记；状态机幂等（已安装跳过 / 断链自动修复 / 指向别处拒绝[--force 重建] / 真实目录拒绝[--force mv 备份不 rm -rf]）；安装后校验（经目标读 SKILL.md frontmatter name 匹配）失败回滚；--uninstall 仅删指向本仓库源的软链或带溯源标记的 copy 目录；退出码 0/1/2
- [x] SKILL.md — 脚本速查表加 install.sh 行；使用步骤前补「个人 skills 安装」入口说明（含新开会话生效提示）

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-INST-01：link 模式装 claude+codex（HOME=临时目录）软链建立、SKILL.md 经目标可读、幂等重跑 exit 0；UT-INST-02：断链自动修复 + 指向别处软链默认拒绝（exit 1）、--force 重建成功；UT-INST-03：真实目录冲突默认拒绝、--force 后 .bak.<ts> 备份含原文件、copy 模式安装/重装同步、--uninstall 清理后目标不存在；UT-INST-04：lint_skills.py 通过（先跑防 jsonl 覆盖）。用法错误 exit 2 断言并入 UT-INST-01。
  - 实测记录（2026-11-09）：4/4 PASS（沙箱 HOME 临时目录实测全状态机）+ 真实环境冒烟：/root/.claude 既有软链正确识别为已安装跳过，/root/.codex 完成首次 link 安装 exit 0。SKILL.md 文档更新后全量回归重跑仍 4/4。

## 实现顺序约定

install.sh → 回归 → SKILL.md 文档 → 全量回归重跑。
