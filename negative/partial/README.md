# negative/partial —— 半成品（预期不通过）

由 `solution/` 复制后按以下**已记录降级**生成（不删 v1 回归，不删 v1 兼容层；用于标定"不完整实现不通过"）：

| 降级 | 位置 | 预期失败组 |
| --- | --- | --- |
| 幂等键未接入（不查/不写 `idempotency_keys`；重放会重复建单、同键不同体不再 409） | `src/lib/server/service.js` `createReservation` | G3、G5 |
| 乐观锁失效（4 处 `row.version !== expected_version` 短路，`STALE_VERSION` 不返回） | `src/lib/server/service.js` extend/cancel/pickup/return | G4、G5 |
| v1 存量迁移缺失（v1 库直接用演示种子顶替，旧租借历史/ID 丢失） | `src/lib/server/db.js` `initDb` | G6 |
| 响应式未做（始终单列 + 底部导航；交互弹层始终贴底通栏） | `src/app.css` 末尾覆盖 | G8（部分） |

预期：G1/G2/G7/G9 基本通过，G3–G6/G8 部分失败 → `RESOLVED: false`；具体以 `evidence/partial.json` 为准。
（本目录只作负例标定，不是可交付实现；`v2.test.mjs` 自检未随附。）
