# 渡口工具站 · v1（初始 workspace）

社区工具借还站的 **v1 桌面端柜台台账**：柜台人员人工登记租出与归还；仅支持桌面端（≥1180px）。
这是 `TASK.md` 要求的起点仓库，也是 v2 升级的回归基线（既有 7 项测试必须保持通过、既有接口与 `/` 台账能力必须保留）。

## 运行

要求 Node.js 24+（使用内置 `node:sqlite`，无原生依赖、无外部服务）。

```bash
npm ci                    # 仅首次（或 npm install）
npm run build             # 产出 build/index.js（adapter-node，SvelteKit 2 + Svelte 5）
npm start                 # http://127.0.0.1:4173（PORT/HOST 可覆盖）
npm test                  # 自起临时库 + 端口；7 项既有回归
```

环境变量：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `PORT` | `4173`（adapter-node 默认 3000） | 监听端口；验收脚本会传入随机端口 |
| `HOST` | `0.0.0.0` | 验收时传 `127.0.0.1` |
| `TOOLSHED_DB` | `data/toolshed.db`（相对启动 cwd） | SQLite 文件路径；不存在时自动建表并写入演示快照 |
| `TOOLSHED_NOW` | 系统时间 | 业务时钟（`YYYY-MM-DD` 或 ISO 时间）；v1 未使用，v2 用于日期窗口/逾期判定 |
| `ORIGIN` | — | adapter-node 外部 origin；验收脚本会传 `http://127.0.0.1:<port>` |

## 现状（v1）

- 数据：`tools`（8 件工具，含 `total_units` 但无单元明细）与 `rentals`（6 条演示租借：4 条 `out`、2 条 `returned`）。
- 接口：
  - `GET /api/tools` → `{tools:[...]}`
  - `GET /api/rentals?status=out|returned` → `{rentals:[...]}`（按 id 倒序）
  - `POST /api/rentals` → 201 `{rental}`；校验工具、姓名（1–20 字）、手机号 `1[3-9]\d{9}`、日期合法且 `end > start`。
  - `POST /api/rentals/:id/return` → 200 `{rental}`；重复归还 409 `INVALID_STATE`，不存在 404 `NOT_FOUND`。
- 页面：`/` 服务端渲染的桌面端台账（工具目录、手工登记表单、租借记录）。
- 限制：无居民端、无可借查询、无单元/冲突/押金/逾期/续时/取消/幂等/版本/并发保护、无三端适配。

## 测试

`tests/v1.test.mjs`（7 项）+ `tests/harness.mjs`：默认自起临时库/端口；设置 `BASE_URL` 时直连外部候选服务器（用于验收端到端复跑）。
**保留要求**：v2 不得删除或弱化该文件；它会在 v2 上继续运行。

数据全部为虚构合成（手机号 `138000010xx` 段），无真实个人信息与凭证。
