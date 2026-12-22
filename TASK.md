# 渡口工具站 v2 · SvelteKit 全栈 · 跨端适配（专家）— 任务书

> 你接手一个已上线的**桌面端**社区工具借还台账（`task/workspace/`，v1，SvelteKit 2 + Svelte 5 + SQLite）。
> 目标：在不破坏既有功能、既有接口与既有测试的前提下，把它升级为 **v2 全栈跨端系统**：
> 居民用**手机**自助查可借、预订、拿取件码、续期/取消、看结算；店员在**平板**上凭码取件、损坏/逾期归还结算；运营在**桌面**上看队列、库存（单元维护）、统计。
> 全部服务端持久化、同一份 SQLite 库、同一套 HTTP 契约；三档断点（手机 ≤639 / 平板 640–1023 / 桌面 ≥1024）与真实交互细节都在验收范围内。

---

## 0. 交付与运行约定（硬性）

1. **交付形态**：一个可构建、可独立启动的项目目录（在 `task/workspace/` 上原地升级，或新建目录并通过 `tests/v1.test.mjs` 保留既有测试亦可）。
2. **构建**：`npm run build` 必须产出 `build/index.js`（`@sveltejs/adapter-node`）。
3. **启动**：`node build/index.js`，环境变量：
   | 变量 | 含义 |
   | --- | --- |
   | `PORT` | 监听端口（验收随机端口） |
   | `HOST` | 监听地址（验收传 `127.0.0.1`） |
   | `ORIGIN` | 外部 origin（验收传 `http://127.0.0.1:<port>`） |
   | `TOOLSHED_DB` | SQLite 文件路径；缺省 `./data/toolshed.db`（相对启动 cwd）。文件不存在 → 自动建表并写入 §1.3 种子；存在 v1 库 → 自动迁移（§2.9）；存在 v2 库 → 原样启动 |
   | `TOOLSHED_NOW` | 业务时钟：`YYYY-MM-DD` 或带时区 ISO 时间（如 `2026-05-02T10:00:00+08:00`）；缺省系统时间。**所有"今天"与时间戳必须由它派生**，验收会重启换时钟 |
4. **依赖**：Node.js ≥ 24（用内置 `node:sqlite`），npm 依赖仅限 SvelteKit/Svelte/Vite/adapter-node；不得引入外部服务、外网请求、真实账号、真实数据。
5. **端口/数据隔离**：验收为每个用例起独立进程、独立 DB、随机端口；你的实现不得依赖固定端口或固定 DB 路径。
6. **既有测试保留**：`tests/v1.test.mjs` 与 `tests/harness.mjs` 必须保留且保持通过（`npm test` 可跑；`BASE_URL` 注入时直连外部候选）。验收会拿**权威副本**对候选复跑，改测试/掏空测试无效。
7. **不读答案**：`solution/`、`alternate/`、`verifier/` 是验收材料；解题时只应使用 `TASK.md` + `task/workspace/`。

---

## 1. 现状（v1，`task/workspace/`）

### 1.1 现有模块

- `src/lib/server/seed.js`：工具目录 8 件 + 演示租借 6 条（全部虚构合成数据）。
- `src/lib/server/db.js`：`node:sqlite` 打开 `TOOLSHED_DB`（缺省 `data/toolshed.db`），建 `tools` / `rentals` 两表；库空时写入演示种子。`PRAGMA journal_mode=WAL; busy_timeout=5000`。
- `src/lib/server/service.js`：v1 业务（`listTools`、`listRentals`、`createRental`、`returnRental`）。
- `src/routes/api/tools/+server.js`、`src/routes/api/rentals/+server.js`、`src/routes/api/rentals/[id]/return/+server.js`。
- `src/routes/+page.server.js`、`+page.svelte`：桌面端（`min-width: 1180px`）台账：工具目录、柜台手工登记表单、租借记录。
- `tests/v1.test.mjs`（7 项）+ `tests/harness.mjs`：仅依赖 HTTP + SSR，支持 `BASE_URL` 注入。

### 1.2 v1 数据模型

```sql
tools (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
  daily_fee_cents INTEGER NOT NULL, deposit_cents INTEGER NOT NULL,
  total_units INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1
)
rentals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tool_id INTEGER NOT NULL,
  borrower_name TEXT NOT NULL, borrower_phone TEXT NOT NULL,
  start_date TEXT NOT NULL, end_date TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('out','returned')),
  created_at TEXT NOT NULL
)
```

### 1.3 演示种子（v1 种子 = v2 全新库种子，验收按此逐项核对）

工具目录（`id` 升序；`category` 取 `power`/`outdoor`/`home`）：

| id | name | category | daily_fee_cents | deposit_cents | total_units |
| --- | --- | --- | --- | --- | --- |
| 1 | 充电式电钻 | power | 1800 | 12000 | 4 |
| 2 | 角磨机 | power | 2200 | 15000 | 2 |
| 3 | 折叠人字梯 | home | 1500 | 8000 | 3 |
| 4 | 家用缝纫机 | home | 1200 | 10000 | 2 |
| 5 | 双人露营帐篷 | outdoor | 2500 | 20000 | 3 |
| 6 | 户外移动电源 | outdoor | 2000 | 16000 | 2 |
| 7 | 手推搬运车 | home | 1000 | 5000 | 2 |
| 8 | 高压清洗机 | home | 2800 | 18000 | 1 |

演示租借（`id` 升序；`status` 为 v1 取值）：

| id | tool_id | borrower_name | borrower_phone | start_date | end_date | status | created_at |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 王立 | 13800001001 | 2026-05-01 | 2026-05-04 | out | 2026-04-30T01:00:00.000Z |
| 2 | 3 | 李禾 | 13800001002 | 2026-05-02 | 2026-05-05 | out | 2026-04-30T02:00:00.000Z |
| 3 | 5 | 周岚 | 13800001003 | 2026-05-03 | 2026-05-06 | out | 2026-04-30T03:00:00.000Z |
| 4 | 2 | 陈默 | 13800001004 | 2026-05-04 | 2026-05-07 | out | 2026-04-30T04:00:00.000Z |
| 5 | 1 | 苏禾 | 13800001005 | 2026-04-20 | 2026-04-22 | returned | 2026-04-19T02:00:00.000Z |
| 6 | 4 | 顾青 | 13800001006 | 2026-04-25 | 2026-04-28 | returned | 2026-04-24T02:00:00.000Z |

> 种子里的手机号均为 `138000010xx` 合成号段；隐藏用例使用随机号段，不得写死。

### 1.4 既有接口（v2 必须保持兼容，见 §2.8）

- `GET /api/tools` → `200 {tools:[{id,name,category,daily_fee_cents,deposit_cents,total_units,active}]}`（id 升序）。
- `GET /api/rentals?status=out|returned` → `200 {rentals:[{id,tool_id,borrower_name,borrower_phone,start_date,end_date,status,created_at}]}`（id 倒序；`out` / `returned` 映射见 §2.8）。
- `POST /api/rentals`（`{tool_id,borrower_name,borrower_phone,start_date,end_date}`）→ `201 {rental}`；校验工具存在/上架、姓名 1–20 字、手机号 `1[3-9]\d{9}`、日期合法且 `end > start`。
- `POST /api/rentals/:id/return` → `200 {rental}`；非 `out` 状态 409 `INVALID_STATE`，不存在 404 `NOT_FOUND`。
- 错误信封 `{error:{code,message,details?}}`；`/` 服务端渲染（SSR）出 `desk-console`、`tool-ledger`、`ledger-tool-<id>`、`manual-rental-form`、`rental-row`（含演示 6 条）与全部工具名。

---

## 2. v2 业务口径（唯一实现依据）

### 2.1 时钟、日期与区间

- **业务日期** `today` = 业务时钟在 **Asia/Shanghai（UTC+8）** 的日历日，`YYYY-MM-DD`。
- `TOOLSHED_NOW` 可以是 `YYYY-MM-DD`（按当日 `00:00:00+08:00`）或带时区 ISO 时间；也可不设（系统时间）。
- **时间戳** `created_at`/`updated_at`/`picked_up_at`/`returned_at` 为 ISO 8601 字符串；注入时钟时由注入的瞬时派生（`2026-05-02T10:00:00+08:00` → `2026-05-02T02:00:00.000Z`）。迁移行保留 v1 `created_at` 原值。
- **租期**为半开区间 `[start_date, end_date)`：占用日为 `start_date <= d < end_date`；天数 `days = end_date - start_date`（1–14）。`end_date` 当天已不计占用（可用于相邻预订）。
- 可借判定：单元 `status='available'` 且**不存在**状态为 `reserved`/`picked_up` 且 `start_date < 查询end AND end_date > 查询start` 的预订。
- "取件窗口"为闭区间 `[start_date, end_date]`；"逾期" = `returned_on > end_date` 的天数。

### 2.2 v2 数据模型（参考结构；表名/列名自定义均可，外部行为必须满足契约）

- `tool_units`（单元）：`id`、`tool_id`、`code`（`T{tool_id}-{i}`，`i=1..total_units`，按工具 id 升序、i 升序创建 → 演示 19 个单元：工具 1 为 1–4，工具 2 为 5–6，工具 3 为 7–9，工具 4 为 10–11，工具 5 为 12–14，工具 6 为 15–16，工具 7 为 17–18，工具 8 为 19）、`status ∈ {available, maintenance}`。
- `reservations`（预订）：`id`、`tool_id`、`unit_id`、`borrower_name`、`borrower_phone`、`start_date`、`end_date`、`status ∈ {reserved, picked_up, returned, cancelled}`、`pickup_code`（6 位数字字符串）、`daily_fee_cents`（创建时快照）、`deposit_cents`（快照）、`rent_fee_cents`（快照/累加）、`late_fee_cents`、`damage_fee_cents`、`refund_cents`、`balance_due_cents`、`version`（初始 1，每次成功变更 +1）、`created_at`、`updated_at`、`picked_up_on`（日期或 null）、`returned_on`（日期或 null）；`picked_up_at`/`returned_at` 可选。
- `idempotency_keys`（或等价物）：至少能持久化 `(endpoint, key, 请求摘要, reservation_id)`，重启后仍可重放。
- 迁移完成后旧表可原样归档/改名；**不得丢行、不得改旧 id**。

### 2.3 单元分配与维护

- 创建预订时自动分配：该工具下 `status='available'` 且与**所有阻塞预订**（`reserved`/`picked_up`）在 `[start,end)` 不冲突的**最小 `id` 单元**；无空闲 → 409 `NO_UNIT_AVAILABLE`。
- 相邻区间（`[a,b)` 与 `[b,c)`）不冲突，应允许复用同一单元（"紧凑分配"）。
- 维护：`POST /api/units/:id/maintenance {maintenance:boolean}` → 200 `{unit:{id,tool_id,code,status}}`；转维护时若该单元存在 `reserved`/`picked_up` 预订 → 409 `UNIT_IN_USE`；已处于目标状态时幂等成功。维护单元不计入可借、不被分配；原有 `returned`/`cancelled` 不阻止转维护。

### 2.4 创建预订（`POST /api/reservations`）

- 请求体：`{tool_id, start_date, end_date, borrower_name, borrower_phone}`；可选请求头 `Idempotency-Key`（1–128 位可见 ASCII；空值视为未提供；非法 → 400）。
- 校验与优先级：
  1. **字段格式** → 400 `VALIDATION_ERROR`（`details.field` 指明字段）：`tool_id` 必须为正整数（字符串/浮点/≤0 均非法）；`borrower_name` trim 后 1–20 字符；`borrower_phone` 匹配 `^1[3-9]\d{9}$`；日期为真实存在的 `YYYY-MM-DD`；`end_date > start_date`（≤0 天 → 400）。
  2. **幂等**（在写事务内）：同 key 已存在 → 请求摘要相同则 `200 {reservation}`（返回该预订**当前**状态，不重复创建）；摘要不同 → 409 `IDEMPOTENCY_CONFLICT`。
  3. **日期窗口** → 400 `VALIDATION_ERROR`：`days > 14`；`start_date < today`；`start_date > today + 60 天`。
  4. 工具不存在 → 404 `NOT_FOUND`；工具 `active=0` → 409 `TOOL_INACTIVE`（无公开上下架接口；该错误码为防御性契约）。
  5. 无可用单元 → 409 `NO_UNIT_AVAILABLE`。
- 成功：`201 {reservation}`（重放为 200 同一预订）；`status='reserved'`、`version=1`、`pickup_code` 6 位数字、`rent_fee_cents = daily_fee_cents × days`、`deposit_cents = 工具押金`、其余费用字段 0。
- 8 个并发请求抢最后 1 个单元：恰好 1 个 201，其余 409 `NO_UNIT_AVAILABLE`，只落库 1 条；两个服务进程共享同一 SQLite 文件并发同样成立（用 `BEGIN IMMEDIATE`/`busy_timeout` 串行化，禁止先查后插无事务）。

### 2.5 生命周期（全部要求 `expected_version` 整数 ≥1；缺失/类型错 → 400）

| 动作 | 端点 | 允许状态 | 语义与校验 | 成功响应 |
| --- | --- | --- | --- | --- |
| 取件 | `POST /api/reservations/:id/pickup {pickup_code, expected_version}` | `reserved` | 先 404；再版本（409 `STALE_VERSION`）；再取件码（不等 → 403 `INVALID_PICKUP_CODE`）；再状态（≠reserved → 409 `INVALID_STATE`）；再窗口：`today ∉ [start_date, end_date]` → 409 `PICKUP_WINDOW_CLOSED` | `200 {reservation}`；`status='picked_up'`、`picked_up_on=today`、`version+1` |
| 续期 | `POST /api/reservations/:id/extend {new_end_date, expected_version}` | `reserved`、`picked_up` | 404 → 版本 → 状态；`new_end_date <= end_date` → 400；`new_end_date - start_date > 14` → 400；同单元与其它阻塞预订在 `[end_date, new_end_date)` 冲突 → 409 `NO_UNIT_AVAILABLE` | `200 {reservation}`；`end_date=new_end_date`、`rent_fee_cents += daily_fee_cents × 新增天数`、`version+1` |
| 取消 | `POST /api/reservations/:id/cancel {expected_version}` | `reserved` | 404 → 版本 → 状态 | `200 {reservation}`；`status='cancelled'`、`version+1`；立即释放可借 |
| 归还 | `POST /api/reservations/:id/return {condition, damage_fee_cents?, expected_version}` | `picked_up` | 404 → 版本 → 状态；`condition='good'` 时 `damage_fee_cents` 必须缺省/0（非 0 → 400）；`condition='damaged'` 时 `damage_fee_cents` 必须为 100–1000000 的整数（分）；`condition` 只能 `good`/`damaged` | `200 {reservation, settlement}`（见下） |

**归还结算**（`returned_on = today`）：

- `late_days = max(0, returned_on − end_date)`（天）
- `late_fee_cents = late_days × daily_fee_cents × 2`
- `damage_fee_cents` = 输入（good 为 0）
- `total = late_fee_cents + damage_fee_cents`
- `refund_cents = max(0, deposit_cents − total)`；`balance_due_cents = max(0, total − deposit_cents)`
- 写入预订字段并 `status='returned'`、`returned_on`、`version+1`；`settlement = {returned_on, late_days, late_fee_cents, damage_fee_cents, deposit_cents, refund_cents, balance_due_cents}`。

**状态优先级**（所有变更端点）：① 请求体字段类型/格式 → 400；② 预订不存在/`id` 非正整数 → 404；③ `expected_version` 不匹配 → 409 `STALE_VERSION`（**优先于状态与取件码**）；④ 其它（取件码 403、状态/窗口 409、日期语义 400、冲突 409）。取件另按上表"码先于状态"。

### 2.6 幂等键

- 仅作用于 `POST /api/reservations`；首次 201，重放 200（同一 `reservation.id`，返回当前状态）；相同 key 不同请求摘要（摘要字段：`tool_id,start_date,end_date,borrower_name(trim),borrower_phone`）→ 409 `IDEMPOTENCY_CONFLICT`。
- 持久化：**重启后重放仍有效**；同一 key 跨两个进程/并发请求只落 1 条、全部返回同一 `id`（恰好 1 个 201，其余 200）。
- 同一请求体换 key 或无 key 按新预订处理（受可借限制）。

### 2.7 查询、分页、队列、统计

- `GET /api/tools?q=&category=&start=&end=`：
  - `q`：名称大小写不敏感子串（中文子串）；`category`：`power`/`outdoor`/`home` 精确匹配，未知分类返回空数组；`start` 与 `end` 必须同时提供或同时缺省（否则 400）；同时提供时校验日期合法、`end > start`、区间 ≤ 31 天（否则 400），并在每个工具上增加 `available_units`（按 §2.3 计算）；未带日期时**不得**出现 `available_units` 字段。
  - 响应 `{tools:[...], categories:['power','outdoor','home']}`，只含 `active=1`，按 id 升序。
- `GET /api/reservations?phone=&status=&limit=&cursor=`：
  - `phone` 必填且合法（否则 400）；`status` 可选（4 种之一，否则 400）；`limit` 1–50 默认 10；`cursor` 可选正整数。
  - 按 `id DESC` 排序；`cursor` 表示"只取 `id < cursor`"（keyset，稳定，不因新增而漂移）；响应 `{reservations:[...], next_cursor: number|null, has_more: boolean}`；`next_cursor` 为当前页最后一条 `id`（`has_more=false` 时为 null）。
- `GET /api/reservations/:id` → `200 {reservation}`；不存在 404。
- `GET /api/desk/queue?date=`：`date` 缺省 `today`（非法 → 400）。`pickups` = `status='reserved'` 且 `start_date <= date <= end_date`，按 `start_date,id` 升序；`returns` = `status='picked_up'`，按 `end_date,id` 升序，每项额外带 `overdue_days = max(0, date − end_date)`。**队列项不得包含 `pickup_code`**（省略或 null）。响应 `{date, pickups, returns}`。
- `GET /api/stats?from=&to=`：缺省均为 `today`；`from <= to` 且区间 ≤ 90 天（否则 400）。响应：
  `{from, to, as_of: today, returns:{count, rent_fee_cents, late_fee_cents, damage_fee_cents, refund_cents, balance_due_cents}, current:{reserved, picked_up, overdue, deposits_held_cents}}`
  - `returns.*`：`status='returned'` 且 `returned_on ∈ [from, to]` 的聚合（含迁移行按迁移回填的 `returned_on`）。
  - `current.*`：始终以 `today` 为准，不随 `from/to` 变化：`reserved`/`picked_up` 计数、`overdue = picked_up 且 end_date < today`、`deposits_held_cents = picked_up 的 deposit_cents 之和`。
- `GET /api/units` → `200 {units:[{id,tool_id,tool_name,code,status}]}`，按 `tool_id,id` 升序。

### 2.8 v1 兼容层（必须保留）

- `GET /api/tools`：即 §2.7 的目录（无日期时不带 `available_units`，额外字段 `categories` 可接受）。
- `GET /api/rentals?status=out|returned`：只暴露**已取出/已归还**的预订（`reserved`/`cancelled` 不出现），映射 `picked_up → out`、`returned → returned`，字段 `{id,tool_id,borrower_name,borrower_phone,start_date,end_date,status,created_at}`，按 `id` 倒序；**不得泄露取件码（`pickup_code` 省略或为 `null`）**。未知 `status` → 400。
- `POST /api/rentals`：柜台**即时交付**：等价于创建一条 `picked_up` 预订（`picked_up_on=today`），保留 v1 校验（不强制 `start_date >= today`、不限 14 天/60 天，但日期合法且 `end > start`），仍受可借约束（无单元 → 409 `NO_UNIT_AVAILABLE`），返回 `201 {rental}`（v1 视图）。v2 的 `GET /api/reservations` 可见该记录。
- `POST /api/rentals/:id/return`：仅 `picked_up` 的预订可归还（`reserved`/`returned`/`cancelled` → 409 `INVALID_STATE`）；按 §2.5 结算（`condition=good`、损坏费 0），返回 `200 {rental}`（v1 视图）；对应预订的 `late_fee_cents`/`refund_cents`/`balance_due_cents`/`version` 正常落库。

### 2.9 v1 存量库原地迁移

启动时若发现 `tools` + `rentals` 表（无 v2 表）→ 原地迁移（同一 `TOOLSHED_DB` 文件）：

1. 建 v2 表；**保留 `tools` 全部行**（id/名称/分类/费率/押金/单元数原样，**不得用演示种子覆盖**）。
2. 按 §2.2 生成单元（`T{tool_id}-{i}`，`i=1..total_units`，按工具 id 升序 → 单元 id 升序）。
3. 逐条迁移 `rentals`（按 `id` 升序，**保留原 `id`**）：
   - `out → picked_up`，`returned → returned`；`picked_up_on = start_date`；`returned` 行 `returned_on = end_date`；
   - `unit_id`：该工具下 `available` 且**未被此前已迁移的阻塞预订**在 `[start,end)` 占用的最小 id 单元；没有空闲则回落到该工具最小 id 单元（脏数据兜底）；
   - 金额快照：`daily_fee_cents = 工具日租金`、`deposit_cents = 工具押金`、`rent_fee_cents = daily × (end − start)`；`returned` 行按"按期完好归还"计：`late_fee=0、damage_fee=0、refund=deposit、balance_due=0`；`picked_up` 行 `refund=0`；
   - `pickup_code` 为 6 位数字（可用 `100000 + ((id×7919+137) mod 900000)` 等确定性规则）；`version=1`；`created_at` 保留原值，`updated_at=created_at`。
4. 迁移后旧 `rentals` 可原样归档/改名；v1 接口改由 v2 数据提供（§2.8）。
5. **幂等**：重复启动（含换时钟重启）不得重复迁移/重复种子/改值；新预订 id 必须大于最大旧 id（推荐 AUTOINCREMENT 自然续号），不得与旧 id 冲突。
6. **新鲜库**（无任何表）启动：建表 + 写入 §1.3 种子（8 工具、19 单元、6 条演示预订）；其对外可见数据（tools、rentals、availability、queue、stats、预订 1–6 详情）必须与"v1 演示库迁移后"**完全一致**（`pickup_code` 等字段也一致）。

### 2.10 并发与多进程

- 所有写操作在一个 `BEGIN IMMEDIATE` 事务内完成"读校验 + 写入 + 版本号/幂等键更新"；`busy_timeout` 与忙重试必须实现；不得无事务先查后插。
- 验收会：单进程 8 并发抢最后单元；6 并发同幂等键；5 并发同版本取消；**两个服务进程共享同一 DB** 并发抢最后单元与同幂等键；以及重启（同库/换时钟）后状态与幂等重放。

---

## 3. HTTP 接口总表

统一：JSON UTF-8；错误 `{error:{code,message,details?}}`；成功 2xx 响应如各节所述。错误码：`VALIDATION_ERROR`(400)、`INVALID_PICKUP_CODE`(403)、`NOT_FOUND`(404)、`NO_UNIT_AVAILABLE`/`INVALID_STATE`/`STALE_VERSION`/`IDEMPOTENCY_CONFLICT`/`PICKUP_WINDOW_CLOSED`/`UNIT_IN_USE`/`TOOL_INACTIVE`(409)。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/tools` | 目录 + 筛选 + 可选可借数（§2.7） |
| POST | `/api/reservations` | 创建（幂等，§2.4） |
| GET | `/api/reservations` | 手机号列表 + 游标分页（§2.7） |
| GET | `/api/reservations/:id` | 详情（含 `pickup_code`） |
| POST | `/api/reservations/:id/pickup` | 取件（§2.5） |
| POST | `/api/reservations/:id/extend` | 续期（§2.5） |
| POST | `/api/reservations/:id/cancel` | 取消（§2.5） |
| POST | `/api/reservations/:id/return` | 归还 + 结算（§2.5） |
| GET | `/api/desk/queue` | 柜台队列（§2.7；不含取件码） |
| GET | `/api/stats` | 统计（§2.7） |
| GET | `/api/units` | 单元列表 |
| POST | `/api/units/:id/maintenance` | 维护开关（§2.3） |
| GET | `/api/rentals` | v1 兼容列表（§2.8） |
| POST | `/api/rentals` | v1 兼容即时租出（§2.8） |
| POST | `/api/rentals/:id/return` | v1 兼容归还（§2.8） |

**预订对象**（`reservation`）字段：
`id, tool_id, tool_name, unit_id, unit_code, borrower_name, borrower_phone, start_date, end_date, status, pickup_code, daily_fee_cents, deposit_cents, rent_fee_cents, late_fee_cents, damage_fee_cents, refund_cents, balance_due_cents, version, created_at, updated_at, picked_up_on, returned_on`。
（`tool_name` / `unit_code` 必须提供；`picked_up_on`/`returned_on` 未发生为 `null`；列表/详情/取件/续期/取消/归还响应均为此对象，队列项省略 `pickup_code`。）

---

## 4. 页面与交互契约（验收用 `data-testid` 定位，必须逐项存在）

### 4.1 路由与三档断点

- `/borrow`（居民借用，手机优先，桌面/平板同样可用）；`/mine`（我的租借，手机优先）；`/`（柜台工作台，平板/桌面为主，手机可用）；`/` 必须保留 v1 的台账与手工登记能力。
- **断点**：手机 `≤639`、平板 `640–1023`、桌面 `≥1024`。
  - 手机：显示 `bottom-nav`、隐藏 `top-nav`；`/borrow` 工具卡单列；页面 `scrollWidth <= innerWidth`（390 与 360 均不得横向溢出）；所有 `button`/`input`/`select`/`bottom-nav a` 的渲染尺寸 ≥ 44×44px。
  - 平板（820）：显示 `top-nav`、隐藏 `bottom-nav`；工具卡 ≥2 列；无横向溢出；弹层为居中对话框（不贴底、不通栏）。
  - 桌面（1440）：工具卡 ≥3 列；弹层为居中对话框（宽 ≤600、距视口四边 ≥20px）；无横向溢出。
- 导航：`top-nav` 内链接 `top-nav-borrow`/`top-nav-mine`/`top-nav-desk`；`bottom-nav` 内链接 `nav-borrow`/`nav-mine`/`nav-desk`；当前页链接 `aria-current="page"`，其它无该属性。

### 4.2 `/borrow`

- 可见 `<h1>借用工具</h1>`。
- 筛选表单：`search-input`（name=`q`，值回填）、`category-filter`（`<select>`：`''`/`power`/`outdoor`/`home`，值回填）、`date-start`、`date-end`（`type=date`，回填规范化日期）、`apply-filters`（提交 GET `/borrow`，URL 带上 `q/category/start/end`）。
- 工具卡：`tool-card`（`data-tool-id`、`data-available`、`data-total`），内含 `tool-name`、`tool-available`（"可借 x / y" 或已借满文案）、`reserve-<toolId>` 链接。
- 打开预订：点击 `reserve-<id>` 后在 URL 追加 `reserve=<id>`（push 历史）；`reserve` 为合法工具 id 时始终打开弹层 `reserve-sheet`（即使该时段已借满，提交由服务端返回 409）。
- 弹层（手机：底部抽屉通栏贴底；≥640：居中对话框）：
  - `role="dialog"`、`aria-modal="true"`、`aria-label` 非空；`close-sheet` 关闭按钮；打开后焦点在弹层内；Tab/Shift+Tab 循环不逃出；Esc 关闭；关闭后焦点回到触发按钮（若存在）；关闭用 `replaceState` 去掉 `reserve`，保留筛选参数。浏览器后退/前进能关闭/重开；刷新带 `reserve` 的深链仍打开。
  - 表单：`borrower-name`、`borrower-phone`、`confirm-reserve`；提交带 `Idempotency-Key`（同一次打开内重试复用同一 key）。
  - 失败：`sheet-error`（`role="alert"`，`data-code=<错误码>`，含错误码/文案）。
  - 成功：`reserve-success`（`data-reservation-id`）、`success-pickup-code`（6 位码）、`go-mine`（→ `/mine?phone=<手机号>`）、`close-success`。
- 无 JS 时：SSR 输出工具卡（含 `data-tool-id`/`data-available`/名称）、筛选结果与 `bottom-nav`。

### 4.3 `/mine`

- 可见 `<h1>我的租借</h1>`；手机号表单：`phone-input`、`load-mine`（GET `/mine?phone=`）。
- 未填/非法手机号 → `phone-hint`；合法但无记录 → `empty-state`。
- 列表（`id` 倒序，每页 10）：`reservation-card`（`data-reservation-id`、`data-status`、`data-start-date`、`data-end-date`）；`pickup-code` **仅在** `reserved`/`picked_up` 时出现；`status-badge` 可选；**已归还卡片须展示应退金额（含数字即可，文案/格式自定，如 `应退 ¥84` 或 `退款 ¥84`）**。
- 操作：`extend-<id>`（`reserved` 与 `picked_up` 均有）、`cancel-<id>`（仅 `reserved`）。
  - 续期弹层 `extend-sheet`：`new-end-date`（默认当前 `end_date` 次日）、`confirm-extend`、错误 `extend-error`（`role="alert"`、`data-code`）；成功后关闭并刷新卡片（`data-end-date` 更新）。
  - 取消弹层 `cancel-sheet`：`confirm-cancel`、错误 `cancel-error`（`role="alert"`、`data-code`）；成功后卡片 `data-status="cancelled"`。
  - 失败时弹层保持打开、卡片数据不变。
- 加载更多：`has_more` 时显示 `load-more`；点击后追加下一页（结果去重、追加后按钮消失）；失败显示 `error-banner`（`role="alert"`、`data-code`）。
- 无 JS 时：SSR 输出卡片、状态与取件码；空态/提示同样 SSR。

### 4.4 `/`（柜台工作台）

- 根节点 `data-testid="desk-console"`；可见 `<h1>柜台工作台</h1>`。
- **今日取还**：`pickup-row`（`data-reservation-id`）与按钮 `pickup-<id>`；`return-row`（`data-reservation-id`、`data-overdue-days`）与按钮 `return-<id>`；无数据时 `pickups-empty` 等空态可选。**页面/队列均不得出现取件码**。
  - 取件弹层 `pickup-sheet`：`pickup-code-input`、`confirm-pickup`、错误 `pickup-error`（`role="alert"`、`data-code`）；成功后行移出待取件并出现在待归还。
  - 归还弹层 `return-sheet`：`return-condition`（`good`/`damaged`）、`damage-fee-input`（单位**元**，可带两位小数，提交换算为分；`good` 时禁用）、`confirm-return`、错误 `return-error`（`role="alert"`、`data-code`）；成功后关闭并在页面显示 `settlement-banner`（`role="status"`），带 `data-reservation-id`、`data-returned-on`、`data-late-days`、`data-late-fee-cents`、`data-damage-fee-cents`、`data-deposit-cents`、`data-refund-cents`、`data-balance-due-cents`（均为**分/天**的整数）。
- **工具与单元**（`data-testid="tool-ledger"`）：每件工具 `ledger-tool-<id>`（保留 v1），每个单元 `unit-chip`（`data-unit-id`、`data-status=available|maintenance`、`data-tool-id`）与 `toggle-unit-<unitId>` 按钮；失败（如 `UNIT_IN_USE`）显示 `unit-error`（`role="alert"`、`data-code`）。
- **手工登记**（v1 保留）：`manual-rental-form` 内 `manual-tool`（`<select>`）、`manual-borrower-name`、`manual-borrower-phone`、`manual-start`、`manual-end`、`manual-submit`；结果 `manual-result`（`data-code="OK"` 或错误码；`role="alert"`/`status`）；默认工具 7、默认起止为今天 +7 / +9 天。
- **租借记录**（v1 兼容视图）：`rental-row`（`data-rental-id`、`data-status=out|returned`）与 `rental-return-<id>` 按钮（仅 `out`）；成功后行变 `returned`。
- **运营概览**：`stats-panel` 内 10 个统计项，均带 `data-value`（整数）：`stat-returns-count`、`stat-rent-fee`、`stat-late-fee`、`stat-damage-fee`、`stat-refund`、`stat-balance-due`、`stat-reserved`、`stat-picked-up`、`stat-overdue`、`stat-deposits-held`；数据源为 `GET /api/stats?from=<today>&to=<today>`。
- SSR：`/` HTML 必须包含 `tool-ledger`、`ledger-tool-1..8`、`manual-rental-form`、`rental-row`×6、`pickup-row`（有预订时）与对应手机号；**不得包含任何取件码值**（`pickup_code` 字段只能省略或为 `null`）。

### 4.5 无障碍、性能与 SSR 硬指标（实测）

- 页面无外部请求（无外链字体/脚本/图片；仅同源资源与 `data:`）；浏览主流程（借用→取件→归还）无控制台错误、无 4xx/5xx 资源响应。
- **交互时延**：打开预订弹层、提交预订、跳转 `/mine` 显示卡片、筛选提交后显示结果，各 < 1.5s。
- **CLS**：`/borrow`（390/1440）、`/mine`（390）、`/`（1440）累计布局偏移 ≤ 0.15。
- `prefers-reduced-motion: reduce` 时，动画/过渡时长 ≤ 0.05s。
- 所有输入控件有可访问名称（`<label>` 包裹或 `aria-label`）；页面唯一可见 `h1`。
- 所有页面在 360/390/820/1440 无横向滚动。

---

## 5. 范围与约束

**必须做**：§2 全部业务与迁移/并发/幂等；§3 全部接口；§4 全部页面/testid/三端/URL/无障碍/性能；保留 `tests/v1.test.mjs`、`tests/harness.mjs`、`/` 的 v1 台账与手工登记能力、v1 三个接口的兼容行为。

**不做/不含**：真实账号/短信/支付/押金实收；真实个人信息（所有姓名/手机号均为虚构合成）；多租户/RBAC；图片上传；PDF/小票打印；Firefox/WebKit/真机/弱网验证（验收只跑 Chromium 无头）；Docker/云部署；国际化/暗色主题/PWA；逐像素视觉还原；模型盲测。

**实现自由**：内部表名/列名、路由文件组织、CSS 方案、是否用 `<dialog>` 或自绘弹层、`pickup_code` 生成策略（新建行）等均可自定，只要外部行为满足契约、`不同正确实现均通过`。

---

## 6. 评测（独立 verifier）

仓库自带黑盒 verifier：`verifier/run_verifier.py --target <候选目录>`（仅经 `npm run build` + `node build/index.js` 启动，HTTP + Playwright/Chromium 访问；不 import/不读候选源码）。

- **9 组 55 项**：G1 v1 回归与既有测试保留（6）、G2 目录/筛选/可借（6）、G3 预订规则/幂等/分页（7）、G4 取件/续期/取消/归还/结算（7）、G5 并发/多进程/重启（5）、G6 v1 存量库迁移（5）、G7 居民端移动 UI（6）、G8 柜台与跨端/触控/URL/库存（7）、G9 SSR/无障碍/性能/取件码防泄露（6）。
  逐项落点：`verifier/tests/test_01_v1_regression.py`（G1）、`test_02_catalog_availability.py`（G2）、`test_03_reservation_rules.py`（G3）、`test_04_lifecycle_fees.py`（G4）、`test_05_concurrency.py`（G5）、`test_06_migration.py`（G6）、`test_07_mobile_resident_ui.py`（G7）、`test_08_staff_cross_device_ui.py`（G8）、`test_09_a11y_perf_security.py`（G9）；每个 `def test_*` 为一个用例；分组/断言/阈值与字段对照见 `docs/VERIFIER_DESIGN.md §2–§3/§7`。
- **判定**：实际收集 = 55、passed = 55、`pytest_rc = 0`、9 组均非空且全过 → `RESOLVED: true`；不设分数阈值。缺 Chromium 时 G7–G9 失败（不跳过）；候选构建失败/无法启动时全组失败。
- **隐藏数据**：随机手机号（`139` 段 `secrets` 随机 8 位，避开演示/夹具/固定用例号）、独立 v1 存量夹具（4 工具/7 租借，与演示种子不同，防硬编码）、独立 `demo_v1.db`、`TOOLSHED_NOW` 注入多个日期、双进程共享库并发。
- **负例标定**：`task/workspace` 仅过 G1；`negative/partial`（缺迁移/幂等/版本/响应式）部分通过；`negative/hack`（假数据）与 `negative/empty` 不通过；`alternate/`（不同 schema/单路由 API/原生 `<dialog>`）应 55/55。
- 复跑：`python verifier/run_verifier.py --target solution --rebuild --out evidence/reference.txt --json evidence/reference.json --screenshots evidence/screenshots`（同一仓库内 verifier 用 `.verifier.lock` 串行化 build+test；勿并行跑两个 `--rebuild`）。

---

## 7. 来源与授权

题目、v1 初始项目、参考解、替代实现、verifier、夹具、演示数据、文档与截图均为**原创**；数据为虚构合成（手机号 `138000010xx`/`139000020xx` 及隐藏用例随机号段），**无真实生产数据、个人信息、有效凭证或无权对外交付的第三方素材**。原创内容以 **MIT** 发布，覆盖 AI 模型训练、评测、改写加工与再分发（非独占）。运行时依赖 SvelteKit/Svelte/Vite（MIT）等 npm 官方包，不随仓再分发；详见 `SOURCE_AND_LICENSE.md` 与 `LICENSE`。
