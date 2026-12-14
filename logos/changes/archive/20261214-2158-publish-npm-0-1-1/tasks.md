# 实现任务

## [delta] 规格变更

- [x] 在 `proposal.md`「部署影响」中声明部署方案依据：沿用 `add-cross-platform-npm` 提案已合并的 npm 发布流程与 `pack:check` 预检；本次无新增部署规格 delta。

## [code] 代码实现

- [x] 单切片：将 package.json 版本从 0.1.0 bump 到 0.1.1，执行 npm publish 发布新版本，并确认 registry 可安装（复用 UT-S04-34~38/40~43、ST-S04-01 已有回归覆盖）。