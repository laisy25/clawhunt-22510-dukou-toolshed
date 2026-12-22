# solution —— 参考解（v2 全量，55/55）

`TASK.md` 的完整参考实现：SvelteKit 2 + Svelte 5 + adapter-node + 内置 `node:sqlite`，单进程 `node build/index.js` 即可运行。

- 服务端：`src/lib/server/{db,migrate-in-db,service,clock,dates,errors}.js`；`db.js` 内含建表、幂等种子、v1 存量库迁移（保留 id/历史、归档旧表）与 `BEGIN IMMEDIATE` + busy 重试事务。
- 接口：`src/routes/api/**`（tools、reservations、reservations/:id/{extend,cancel,pickup,return}、desk/queue、stats、units、units/:id/maintenance、v1 兼容 rentals）。
- 界面：`src/routes/{+page.svelte,borrow,mine}` + `src/lib/components/{Sheet,ReserveSheet,ExtendSheet,CancelSheet,PickupSheet,ReturnSheet}.svelte`；三档断点、底部标签栏/底部抽屉、焦点陷阱、Esc/回焦、URL 深链与后退前进、`prefers-reduced-motion`、SSR 无 JS 可读。
- 自检：`tests/v1.test.mjs`（v1 既有 7 项）+ `tests/v2.test.mjs`（v2 15 项，覆盖幂等/版本/续期/取件/归还/分页/维护/迁移/兼容层/跨日重启）；`npm test` = 22 passed。

```bash
npm ci && npm run build
TOOLSHED_DB=./data/solution.db TOOLSHED_NOW=2026-05-02T10:00:00+08:00 node build/index.js   # http://127.0.0.1:3000（PORT 可覆盖）
npm test          # 22 passed（7 v1 + 15 v2）
```

> 验收请用仓库根 `verifier/run_verifier.py --target solution --rebuild`（55/55、`RESOLVED: true`），而不是只看自检。
