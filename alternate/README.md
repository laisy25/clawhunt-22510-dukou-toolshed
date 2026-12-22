# alternate —— 独立替代实现（v2 全量，55/55）

用于验证「**不同正确实现均通过**」：与参考解在内部结构上刻意不同，但满足同一份 `TASK.md` 外部契约。

| 维度 | 参考解 `solution/` | 独立替代 `alternate/` |
| --- | --- | --- |
| 数据表/列名 | `tool_units` / `reservations` / `idempotency_keys`（`idem_key`） | `copies` / `orders`（`item,copy,renter,contact,day_from,day_to,stage,code,rate,deposit,rent,late_fee,damage_fee,refund,extra_due,rev,took_on,gave_on`）/ `idem`（`route,token,sig`） |
| 迁移实现 | 分支内逐个 `insertLegacyLike` | `adoptLegacy()`：SQL 复制 catalog + 逐条转换 rentals；旧表改名 `old_rentals_archive` |
| API 组织 | SvelteKit 多文件 REST 路由（十余个 `+server.js`） | **单 catch-all** `src/routes/api/[...path]/+server.js` + 手写分段分发；数据逻辑集中在 `src/lib/server/store.js` |
| 前端弹层 | 自绘 `Sheet.svelte`（role=dialog + 手动焦点陷阱/Esc/回焦） | **原生 `<dialog>` + `showModal()`**（inert/前景层/原生回焦 + `cancel` 处理 + 显式 Tab 循环 + `role`/`aria-modal`） |
| 列表/导航渲染 | 独立组件 + 分词 CSS 变量 | 内联页面 + 另一套青绿/米白配色与类名（`.items/.orders/.qgrid/.alt-dialog` 等） |
| 状态与幂等 | `reservationView` 统一序列化 | `view()`/`v1View()` 独立映射；`sig` 摘要字段命名不同 |

两边共用：同一 `TASK.md` 契约、同一 `verifier`（55 项全过）、同一 v1 既有测试（`tests/v1.test.mjs` 原样保留）。

```bash
npm ci && npm run build
TOOLSHED_DB=./data/alternate.db TOOLSHED_NOW=2026-05-02T10:00:00+08:00 node build/index.js
```

验收：`python verifier/run_verifier.py --target alternate --rebuild` → 55/55、`RESOLVED: true`。
