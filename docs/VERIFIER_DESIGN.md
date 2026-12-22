# 独立 verifier 设计说明

> 对应 `TASK.md` §2–§4 的黑盒验收；本文说明用例分组、关键断言与阈值、夹具/随机化、反作弊、实现无关性、稳定性与已知边界。
> 入口：`verifier/run_verifier.py`；复核记录：`docs/VERIFIER_REVIEW_round1.md`（独立复核者）与 `docs/VERIFIER_REVIEW.md`（作者处置）。

## 1. 定位与判定

- **黑盒**：只通过公开契约观察候选——`npm ci`（如缺依赖）→ `npm run build` → `node build/index.js`（注入 `PORT/HOST/ORIGIN/TOOLSHED_DB/TOOLSHED_NOW`）→ HTTP + 无头 Chromium。不 import 候选模块、不读候选源码、不检查候选数据库内部表名/列名（迁移只从 HTTP 观察）。
- **判定**（`run_verifier.py`）：`EXPECTED_TESTS = 55`；`collected == 55 && passed == 55 && pytest_rc == 0 && 9 组均非空且全过` → `RESOLVED: true`。`score = passed / 55 × 100` 仅信息；不设分数阈值。
- **失败不跳过**：构建失败/缺 `build/index.js` → `VERIFIER_BUILD_OK=0` → 所有用例在 `target_ready` 夹具失败；缺 Playwright/Chromium → `browser` 夹具 `pytest.fail`（G7–G9 失败）；均 `RESOLVED: false`。
- **隐藏数据**：手机号每次运行用 `secrets` 随机生成（`139` 段 8 位，避开演示 `138000010xx`、夹具 `139000020xx` 与固定用例号，进程内去重）；姓名随机；日期固定窗口（避免随机导致时序/冲突不确定）；独立 v1 夹具与演示种子不同，防硬编码；`TOOLSHED_NOW` 注入固定时刻/跨日时刻/纯日期（`YYYY-MM-DD`）。

## 2. 分组与用例清单（9 组 55 项）

| 组 | 阻塞项 | 项数 | 文件 | 覆盖 |
| --- | --- | --- | --- | --- |
| G1 | B1 v1 回归与既有测试保留 | 6 | `test_01_v1_regression.py` | 候选自带 `tests/v1.test.mjs` 保留并通过；权威副本（`fixtures/canonical_v1`）对候选复跑；v1 工具/演示租借/手工登记/归还/校验/错误信封/SSR 台账 |
| G2 | B2 目录、筛选与可借查询 | 6 | `test_02_catalog_availability.py` | `q`/`category` 过滤；半开区间 `[start,end)` 可借数（含种子边界）；参数校验；取消/归还释放；维护单元不计入且 `UNIT_IN_USE`；相邻/重叠/跨工具 |
| G3 | B3 预订规则、幂等与分页 | 7 | `test_03_reservation_rules.py` | 创建快照/费用/取件码/单元；校验矩阵（含 JSON 形态）；时钟窗口/14 天/60 天；单单元不超卖与相邻复用；幂等重放/冲突/键格式；keyset 游标分页与过滤/参数；v1 兼容桥接 |
| G4 | B4 取件、续期、取消、归还与结算 | 7 | `test_04_lifecycle_fees.py` | 取件码/版本/窗口/重复/缺字段；404 与状态/版本优先级；按期完好；逾期（跨日重启 + 队列逾期 + 统计）；损坏超押金/校验；续期费用/上限/冲突/过期版本/在借/已取消；取消与释放/取件后不可取消 |
| G5 | B5 并发、多进程与重启幂等 | 5 | `test_05_concurrency.py` | 单进程 8 并发抢最后单元（1×201 + 7×409）；6 并发同幂等键（1×201+5×200、同 id、1 行）；**双进程共享 DB** 抢最后单元/同幂等键；5 并发同版本取消（1×200 + 4×STALE_VERSION）；重启后状态持久 + 幂等重放 + 换日归还 |
| G6 | B6 v1 存量库原地迁移 | 5 | `test_06_migration.py` | 独立夹具（4 工具/7 租借/id 11–17）迁移保真（工具、id、金额、单元、created_at）；迁移后可借/队列/统计；重启幂等；迁移行续期/归还/v1 归还/新 id 续号；全新种子 == demo_v1 迁移（tools/rentals/units/avail/queue/stats/1–6 详情/新建 id/单元） |
| G7 | B7 居民端移动 UI | 6 | `test_07_mobile_resident_ui.py` | 390×844 单列/底栏/隐藏顶栏/无溢出/触控；底部抽屉几何/role/焦点/成功码/`/mine` 同步；搜索筛选 URL 状态/刷新/后退；我的租借续期+取消（底部抽屉）；空态/提示/续期冲突错误/加载更多；**禁用 JS** 的 SSR 居民页 |
| G8 | B8 柜台与跨端联动、触控、URL、库存 | 7 | `test_08_staff_cross_device_ui.py` | 1440 三列/顶栏/居中弹层/Esc 回焦；820 两列/居中弹层；390 触控全部 ≥44 与 360/390/820/1440 无溢出；URL 深链/后退/前进/刷新/关闭保留筛选；**手机预订→平板取件→桌面损坏归还→手机查看结算** 跨端全链路；库存维护 + 手工登记 + v1 归还；队列/结算横幅/10 项统计 `data-value` 与 API 一致 |
| G9 | B9 SSR、无障碍、性能预算与取件码防泄露 | 6 | `test_09_a11y_perf_security.py` | 纯 HTTP SSR（筛选/无 JS/柜台/我的/空态/提示）；零外部请求 + 主流程零控制台错误与 4xx/5xx；交互时延（开抽屉/提交/跳转/筛选 <1.5s）；CLS ≤0.15（4 个页面/档位）；`prefers-reduced-motion` + 焦点陷阱 + Esc 回焦 + 可访问名称 + 唯一 h1 + `aria-current`；取件码不泄露（队列/柜台 HTML/`pickup_code` 字段名/v1 视图） |

## 3. 关键断言与阈值

- **可借/迁移**：精确可借数表（如 `[05-02,05-04)` = `{1:3,2:2,3:2,4:2,5:2,6:2,7:2,8:1}`）；半开区间边界（R4 从 05-04 开始不阻塞 `[05-02,05-04)`，阻塞 `[05-02,05-05)`）；夹具迁移单元 `T1-1/T2-1/T2-2/T3-1`、可借 `{1:1,2:1,3:0,7:2}`。
- **G6 黄金期望**：`test_fresh_seed_matches_migrated_demo_snapshot` 除 fresh==migrated 外，另按 TASK §1.3 独立核对全新种子的 8 工具目录与演示预订 1–6 的 `unit_code/status/rent_fee/deposit/refund/picked_up_on/returned_on/created_at`（防止「fresh 与 migrated 同错」的自指比较）。说明：因 TASK 令「fresh 种子」与「demo 库迁移」结果相同，若候选把迁移分支直接换成演示种子，该项仍会通过；但独立夹具 G6-1..4 会将其拦下（`negative/partial` G6 1/5，G6-1..4 失败）。
- **金额**：`rent = daily × days`；逾期 `late = late_days × daily × 2`；`refund = max(0, deposit − late − damage)`；`balance = max(0, late + damage − deposit)`；断言到分。示例：1800 日租/12000 押金、逾期 3 天 → 10800/退 1200；1500/8000、逾期 4 天 → 12000/退 0/补 4000；损坏 9000 + 押金 8000 → 退 0/补 1000。
- **并发**：`support.parallel_requests`/`parallel_requests_split`（每线程独立 `httpx.Client`，`ThreadPoolExecutor`）；并发用例断言状态计数与落库行数；双进程用同一 `db_path` 顺序起 A/B 后分摊 8 请求。
- **几何**（严格按 TASK §4.1 措辞，不额外加严）：移动抽屉 `width ≥ 0.95×vw` 且 `|bottom − vh| ≤ 3px`；桌面弹层 `x ≥ 20 && x+width ≤ vw−20 && y ≥ 20 && y+height ≤ vh−20 && width ≤ 600`（TASK：宽 ≤600、距四边 ≥20px）；平板弹层 `x > 0 && x+width < vw`（不通栏）、水平中心 ±40px（居中）、`y > 20 && y+height < vh−20`（不贴底/贴顶）、`width ≤ 600`（对话框）——不锁最小宽度/圆角/阴影/精确像素。
- **触控**：390px 下所有可见 `button/input/select` 与 `bottom-nav a` 渲染尺寸 `≥ 43.5px`（给 CSS 小数留 0.5px 余量）。
- **列数**：`distinct(round(x))`：手机 = 1；平板 ≥ 2；桌面 ≥ 3（与 TASK §4.1 一致；不锁死具体列宽/间距）。
- **时延**：`time.perf_counter()` 包裹 click→可见/导航→可见，阈值 **1.5s**。为抗瞬时 CPU 负载：打开抽屉与筛选各测两次取较小值；fill 前等待水合并校验输入值未被水合回填覆盖（避免把测试自身竞态当成候选慢）；等待选择器放宽到 15–20s，预算断言仍为 1.5s（本机实测约 0.03–0.30s，余量 ≥5×）。
- **CLS**：`PerformanceObserver({type:'layout-shift', buffered:true})` 在 init script 中累加 `!hadRecentInput` 的 `value`，等待 900ms 后读取；阈值 **0.15**（本机实测 0–0.01）。
- **减少动效**：`reduced_motion='reduce'` 上下文下读 `getComputedStyle` 的 `animation-duration`/`transition-duration`，全部 ≤ 0.05s。
- **SSR**：不执行 JS 的纯 HTTP GET 与 `javaScriptEnabled=False` 两路都验证；断言关键 `data-testid`、名称、`data-available`、取件码（仅 `/mine`）在 HTML 中。
- **取件码**：`data-testid="pickup-code"` 仅在 `/mine`；柜台 `/` HTML 不含取件码**值**（字段允许省略或 null）；`/api/desk/queue` 项与 `/api/rentals` 不得含非空 `pickup_code`（省略或 null 均可）；`/api/reservations` 详情/列表含真值。

## 4. 夹具与数据

- `fixtures/legacy_v1.db`：v1 schema（`tools`/`rentals`），4 工具（电锤/折叠梯/单反相机/榨汁机，id 1/2/3/7）、7 租借（id 11–17，4 `out` + 3 `returned`，含 2 条重叠 out 以验证单元分配）。与演示种子（8 工具/6 租借/id 1–6）**完全不同**，任何硬编码种子/演示数据的"迁移"都会在 G6 失败。
- `fixtures/demo_v1.db`：与 TASK §1.3 演示种子一致，用于 G6 的"新鲜库种子 == v1 演示库迁移"一致性用例（逐字段比较 1–6 详情与新建 id/单元）。
- `fixtures/canonical_v1/`：`task/workspace/tests/{v1.test.mjs,harness.mjs}` 的权威副本；`make_fixtures.py` 同步；`scripts/check_delivery.py` 校验二者逐字节一致。
- 随机：`next_phone()` 顺序生成 `13900000001…`（隐藏段，避免与 `138000010xx`/`139000020xx` 碰撞）；姓名从 10 个虚构名中随机取。**不随机日期**，避免与种子窗口/边界耦合。

## 5. 反作弊与实现无关性

- **不读候选源码/DB 内部**：全部断言经 HTTP/渲染 DOM/页面性能 API；迁移不检查表名，只看外部可观察结果；`alternate/` 用完全不同的表名/列名/单路由/原生 `<dialog>` 仍 55/55，证明断言不绑定参考解内部结构。
- **防掏空 v1 测试**：G1 既跑候选自己的 `tests/v1.test.mjs`，也把 verifier 自带的权威副本复制到临时目录对候选复跑；候选删/改 `tests/` 会失败。
- **防硬编码**：迁移夹具与演示种子不同；随机手机号/姓名；`TOOLSHED_NOW` 注入多个日期并重启；跨端/刷新/重启/双进程交叉验证。
- **防假 UI/假 API**：`negative/hack`（硬编码假数据 + 静态 HTML）仅通过极少数表面用例；`negative/partial`（缺幂等/版本/迁移/响应式）被 G3/G4/G5/G6/G8 抓住（G6 0/5，含黄金期望拦下种子顶替）；`negative/empty` 0/55。
- **运行器保护**：`run_verifier.py` 用 `.verifier.lock` 串行化「构建+测试」（并发 `--rebuild` 互毁 `build/` 会致假失败）；把 `fixtures/` 复制到临时快照并经 `VERIFIER_FIXTURES` 注入（pytest 不直接读仓库内可被候选改写的夹具）；测试前后对 verifier 源/夹具/canonical 做 SHA-256 指纹比对，变更 → `integrity_ok=false` 且 `RESOLVED:false`。
- **实现无关**：弹层关闭判定兼容"卸载 DOM"与"保留 DOM 隐藏"（`support.sheet_closed` / `wait_sheet_closed`）；不要求具体 CSS 类名/颜色/组件结构；只要求 TASK §4 声明的 `data-testid`、属性、`role`/`aria-modal`、`aria-current` 与可观察行为。
- **同源/无外链**：`page.on('request')` 校验所有请求均为候选同源或 `data:`/`blob:`；`page.on('response')` 校验无 ≥400；`console.error`/`pageerror` 为空。

## 6. 稳定性与运行环境

- **串行**：同一仓库内同时只跑一个 verifier（`.verifier.lock`，等锁最多 15 分钟；`scripts/run_evidence.py` 顺序执行）；请勿并行跑两个 `--rebuild`。
- 每用例独立 `tmp_path` 数据文件 + 随机端口；`make_server` 夹具统一清理进程（`terminate → wait → kill`）。
- 服务就绪探测：轮询 `GET /api/tools == 200`，30s 超时；子进程日志写文件（避免管道阻塞），失败时附日志尾部。
- 时序：CLS 等 900ms；抽屉动画最多 320ms；交互时延阈值 1.5s；建议单跑不并行重负载。
- 版本固定：见 `evidence/env.txt` 与 `verifier/README.md`；Chromium 版本差异可能影响几何/时延，阈值已留余量；换机先复跑 `scripts/run_evidence.py` 记录新环境。

## 7. 与 TASK 条款对照（抽样）

| TASK 条款 | 用例 |
| --- | --- |
| §2.3 单元分配/维护 | G2-5、G2-6、G6-1、G8-6 |
| §2.4 创建/校验/窗口/并发 | G3-1..G3-4、G3-6、G5-1、G5-3 |
| §2.5 取件/续期/取消/归还/计费 | G4-1..G4-7 |
| §2.6 幂等 | G3-5、G5-2、G5-3、G5-5 |
| §2.7 分页/队列/统计 | G3-6、G4-4、G6-2、G8-7 |
| §2.8 v1 兼容 | G1-2..G1-6、G3-7、G6-4 |
| §2.9 迁移/幂等/种子一致 | G6-1..G6-5 |
| §2.10 并发/多进程/重启 | G5-1..G5-5 |
| §4.1 三档断点/导航 | G7-1、G8-1、G8-2、G8-3 |
| §4.2 `/borrow` 筛选/抽屉/URL/成功态 | G7-1..G7-3、G8-1、G8-2、G8-4、G9-3 |
| §4.3 `/mine` 空态/续期/取消/分页/冲突 | G7-4、G7-5、G7-6 |
| §4.4 `/` 取还/库存/手工/统计/SSR/防泄露 | G8-5..G8-7、G9-1、G9-6 |
| §4.5 无外链/时延/CLS/减少动效/无障碍 | G9-2..G9-5 |

## 8. 退化口径

| 缺失 | 行为 |
| --- | --- |
| 候选无法构建/启动 | `VERIFIER_BUILD_OK=0` → 全部 55 项失败、`RESOLVED:false` |
| 缺 Playwright/Chromium | `browser` 夹具 `pytest.fail` → G7–G9 失败（不跳过）；G1–G6 仍可给出诊断，但整体 `RESOLVED:false` |
| 缺 Node | G1 的 `node --test` 用例与所有服务器用例失败（`RESOLVED:false`） |
| 代理环境 | 全部 `trust_env=False` / `--no-proxy-server`，不走系统代理 |

## 9. 已知边界（不在验收范围）

- 只跑 Chromium（无头）；不测 Firefox/WebKit、真机、弱网、触屏手势、屏幕阅读器实读。
- 不逐像素/颜色/字体比对；几何断言只覆盖"弹层贴底 vs 居中""列数""溢出""触控 ≥44"四类契约。
- 并发只覆盖"最后单元/同幂等键/同版本取消/双进程共享 SQLite"；不测多机/多副本/分布式锁。
- 性能为宽松本机阈值（1.5s / CLS 0.15），非严格性能基准；重负载并行时可能抖动。
- 迁移只覆盖 TASK §2.9 描述的 v1 schema（`tools`/`rentals`）；不覆盖任意历史版本或损坏库。
- 候选进程与 verifier 同用户运行、无 OS 级沙箱：已用锁 + 夹具快照 + 前后哈希完整性做缓解，但无法防御同用户恶意进程主动读取隐藏用例/内存或等待测试结束后恢复原状；生产化评测建议容器/只读挂载/降权运行。
- `TOOL_INACTIVE`（`active=0`）无公开上下架接口可构造，未由隐藏用例覆盖（TASK 中标注为防御性契约）；`pickups-empty` 按 TASK 为可选空态、`/mine` 结算金额只要求含数字（文案不锁）；`pickup_code` 在队列/列表中允许省略或 null（只要求不泄露真值）。
- 不做模型盲测/人工美学评分。
