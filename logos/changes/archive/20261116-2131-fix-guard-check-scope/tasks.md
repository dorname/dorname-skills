# 实现任务

## [code] 代码实现

- [x] guard-check 项目外放行（Edit/Write）— is_whitelisted_path 前增加项目外判定：relpath 以 ../ 开头（含绝对路径解析后落项目外）→ 放行
- [x] guard-check Bash 写目标解析 — python3 提取器：rm/mkdir/touch/chmod/chown=所有非 flag 参数；cp/mv/ln=最后参数；>/>>/tee/sed -i=目标 token；全部目标项目外 → 放行；任一项目内非白名单 → 拦；无目标 → 保守拦；ln 加入 WRITE_PATTERNS
- [x] guard-check heredoc 一致化 — SAFE 增 python3/node 的 << 变体（与 -c/-e 同级）
- [x] guard-check 复合命令拆分 — 含 &&/;///|| 时逐子命令判定：任一命中 WRITE 即走目标解析；全安全才整条放行（修 cd x && rm y 漏洞）
- [x] guard-check block stderr — 拦截理由写 stderr（Claude Code exit 2 展示通道），stdout JSON 保留

## [test] 回归验证

- [x] 回归验证（OpenLogos reporter 写入 test-results.jsonl）— UT-GUARD-01：/tmp 最小骨架项目（logos.config.json + launched logos-project.yaml、无 guard）下，Edit/Write 项目外路径（/tmp/x、/root/.claude/…）exit 0，项目内非白名单（src/a.py）exit 2 且 stderr 非空，白名单（logos/changes/x、CLAUDE.md）exit 0；UT-GUARD-02：Bash 项目外写放行（rm /tmp/a /tmp/b、cp x /tmp/b、mkdir /tmp/d、touch /tmp/f、ln -s t /tmp/l、echo x > /tmp/g）；UT-GUARD-03：Bash 项目内写仍拦（rm src/x、echo x > src/y、cp /tmp/a src/b、sed -i s/a/b/ src/c、cd p && rm src/x 复合）+ 白名单重定向豁免（> logos/changes/n.md 放行）+ 混合目标 cp src/a /tmp/b 放行；UT-GUARD-04：heredoc 放行（python3 - <<'PY' 写 /tmp 文件）+ guard 文件存在时 rm src/x 亦放行 + lint_skills.py 通过。先跑 lint_skills.py 防 jsonl 覆盖。

## 实现顺序约定

guard-check 五项改造 → 回归 → 全量回归重跑。
