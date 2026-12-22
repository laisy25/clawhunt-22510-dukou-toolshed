# ClawHunt #22510 独立复核报告（Round 1）

- **任务**：渡口工具站 v2 · SvelteKit 全栈 · 跨端适配（编码题交付物）
- **复核者**：独立子智能体；**非出题者、非参考解/verifier/alternate/negative 作者，未参与任何编写**。上一个复核会话超时失败，本会话为全新复核，不依赖其未完成结论。
- **时间**：2026-12-22 14:38–14:51（Asia/Shanghai）；单会话，独立执行。
- **职责边界**：只读审查并实跑；未修改 `solution/`、`alternate/`、`verifier/`、`negative/`、`task/` 源码/数据；本会话只写本报告、`evidence/verifier-reprobe.txt` 及自己的临时目录（已清理）；未运行 `scripts/run_evidence.py`、未运行 negative 全量。
- **身份声明**：这是独立 AI 子智能体工程复核，**不等同于人类工程师签署**。若验收要求“工程师独立复核”，需人类工程师按本报告复跑并补签；本报告不冒充人类签署。

## 1. 复核方法

1. 读 `TASK.md §2–§4/§6`、`docs/VERIFIER_DESIGN.md`、`verifier/README.md`、`run_verifier.py`、`tests/conftest.py`、`tests/support.py` 及 `test_01..09` 的用例/关键断言。
2. 独立实跑基线：`solution`、`alternate` 各 1 次，`--rebuild`，输出只落本会话临时目录；核对 exit code、passed、分组与耗时。
3. 4 个必需变异探针：把 `solution` 源码复制到临时目录，逐项注入缺陷 → `npm run build` → 只跑相关 pytest 子集，确认 verifier 能抓住；记录原始输出摘要（`evidence/verifier-reprobe.txt`）。
4. 2 个补充“合规变体”探针（基于 `alternate`）：只做 TASK 未禁止/明文允许的改动，验证是否被隐藏断言误杀。
5. 抽检现有负例证据（starter/partial/hack/empty，仅解析不重跑全量）；核对反作弊、稳定性、覆盖缺口；对照 `alternate/` 的异构实现（不同表名/单 API 路由/原生 `<dialog>`）。

## 2. 基线实跑结果

| 目标 | 命令（在仓库根） | exit | 结果 | 耗时 | 分组 |
| --- | --- | --- | --- | --- | --- |
| `solution` | `python verifier/run_verifier.py --target solution --rebuild --out <tmp>/ref.txt --json <tmp>/ref.json` | 0 | **55/55**，`RESOLVED: true`，score 100 | wall **83.4s**（日志 83.1s；pytest 71.63s） | G1 6/6, G2 6/6, G3 7/7, G4 7/7, G5 5/5, G6 5/5, G7 6/6, G8 7/7, G9 6/6 |
| `alternate` | `python verifier/run_verifier.py --target alternate --rebuild --out <tmp>/alt.txt --json <tmp>/alt.json` | 0 | **55/55**，`RESOLVED: true`，score 100 | wall **82.9s**（日志 82.6s；pytest 71.73s） | 同上，全部通过 |

**基线结论**：参考解与异构替代实现均可从源码构建并在独立实跑中 55/55；`alternate` 使用不同 schema（catalog/copies/orders）、单 API 路由、原生 `<dialog>`，说明断言总体没有绑定参考解内部结构。

**重要并发/证据完整性异常（必须处理）**：按任务要求与主控 `scripts/run_evidence.py` 并行时，本会话的 `--rebuild` 与主控运行在同一 `solution`/`alternate` 目标上并发重建了 `build/`。截至 14:51 快照（14:47 首次发现，14:50:59 复查仍为 54/55），正式 `evidence/reference.json` 为 54/55（at 14:38:46），`evidence/alternate.json` 为 54/55（at 14:40:18）；alternate 的失败日志为 `ERR_MODULE_NOT_FOUND ... build/server/chunks/_server-C8UBghQk.js`，是被并发替换产物所致。**当前正式 evidence 的 54/55 不能作为最终结论；需在没有其它 verifier/build 进程时串行重跑 reference/alternate（及全部证据），本报告的 B1/B2 独立实跑为 55/55。**

## 3. 变异探针（必需 4 个）

源码复制到临时目录，`node_modules` 用只读目录联接共享；每个探针单独 `npm run build`（均 exit 0），再以 `VERIFIER_TARGET=<tmp副本> VERIFIER_BUILD_OK=1` 直跑相关 pytest（`-q -p no:cacheprovider --no-header --tb=line`）。详细输出见 `evidence/verifier-reprobe.txt §二`。

| 探针 | 注入缺陷 | 运行用例 | 实际 | 是否抓住 |
| --- | --- | --- | --- | --- |
| P-a 幂等短路 | `service.js`: `const key = null` | G3 幂等重放/冲突 + G5 并发同幂等键 | exit 1；**2 failed**（`test_idempotency_replay_conflict_and_scope`、`test_concurrent_same_idempotency_key_creates_one`） | ✅ 抓住 |
| P-b 版本检查短路 | `service.js` 4 处 `row.version !== body.expected_version` 短路 | G4 pickup/状态优先级 + G5 同版本并发取消 | exit 1；**3 failed**（`test_pickup_requires_code_version_and_window`、`test_state_precedence_and_not_found`、`test_concurrent_cancel_with_same_version_one_winner`） | ✅ 抓住 |
| P-c 迁移替换为演示种子 | `db.js`: 跳过 `migrateLegacyRentals`，走 `seedDemoReservations` | G6 全部 5 项 | exit 1；**4 failed, 1 passed**；失败为 G6-1/2/3/4 | ✅ 整组抓住；⚠ G6-5 单独通过（见 P1-2） |
| P-d 去掉工具卡 testid | `borrow/+page.svelte` 删除 `data-testid="tool-card"` | G7 移动布局 + G9 SSR | exit 1；**2 failed** | ✅ 抓住 |

## 4. 合规变体探针（补充，证明误杀）

见 `evidence/verifier-reprobe.txt §三`。这些改动均不违反 TASK 明文，但触发失败：

| 探针 | 合规改动（基于 alternate 临时副本） | 结果 | 被哪个隐藏断言误杀 |
| --- | --- | --- | --- |
| P-e | 去掉 `data-testid="pickups-empty"`（TASK §4.4 明文“空态可选”）；`/mine` 文案 `应退 ¥` → `退款 ¥`（TASK §4.3 未规定文案） | exit 1；**2 failed**（`test_cross_device_resident_staff_resident_flow`、`test_staff_queue_settlement_and_ops_stats`） | `test_08:230` 断言 `"应退 ¥84" in card.inner_text()`；`test_08:300` 断言 `pickups-empty` 可见 |
| P-f | 在 P-e 基础上，队列 `pickups` 用 `pickup_code: null`（TASK §2.7 明文“省略或 null”） | exit 1；**1 failed, 1 passed** | `test_09:238` 断言 `"pickup_code" not in item[0]`；同一运行中 `test_04:133` 接受 null 并通过 |

## 5. 问题清单

> 分级口径：**P0** = 按本任务定义，可放行不完整实现或实测误杀正确实现；**P1** = 重要覆盖/防作弊/稳定性缺陷；**P2** = 一般改进项。

### P0（3 项，均有实测误杀证据）

**P0-1 队列 `pickup_code: null` 被 G9 误杀，且与 G4 自相矛盾**
- 证据：`TASK §2.7` 写“队列项不得包含 `pickup_code`（**省略或 null**）”；`test_04_lifecycle_fees.py:133` 接受 null；但 `test_09_a11y_perf_security.py:238` 断言 `"pickup_code" not in item[0]`（必须省略）。探针 P-f：合规 null 表示被 G9 判失败（1 failed），同运行 G4 通过（1 passed）。
- 复现：`alternate` 临时副本 queue 映射加 `pickup_code: null`，跑 `test_09::test_pickup_code_not_leaked_on_staff_surfaces` 与 `test_04::test_return_late_fee_settlement_and_queue_overdue`。
- 建议：二选一——按 TASK 放宽 `test_09` 为 `assert item[0].get("pickup_code") is None`（或检查不泄露真值）；或修订 TASK 明确必须省略。两处用例口径必须一致。

**P0-2 `pickups-empty` 在 TASK 中为“可选”，verifier 却强制要求**
- 证据：`TASK §4.4` 明文“无数据时 `pickups-empty` 等空态可选”；`test_08_staff_cross_device_ui.py:300` 断言其可见。探针 P-e 仅去掉该 testid（保留其它空态表述）即失败。
- 复现：P-e 运行 `test_08::test_staff_queue_settlement_and_ops_stats`。
- 建议：删除该断言，或把 TASK 改为“必须提供 `pickups-empty`”。不能一边写可选一边强校验。

**P0-3 `/mine` 卡片精确文案 `应退 ¥84` 是 TASK 未要求的隐藏契约**
- 证据：`TASK §4.3` 只要求卡片 `data-*`、取件码、续期/取消/加载更多；未要求展示退款文案或该措辞。`test_08_staff_cross_device_ui.py:230` 断言 `"应退 ¥84" in card.inner_text()`。探针 P-e 用语义等价的 `退款 ¥84` 即失败。
- 复现：P-e 运行 `test_08::test_cross_device_resident_staff_resident_flow`。
- 建议：改为断言结构化数据（卡片上的退款 data 属性，或 API 已断言 `refund_cents`），不要锁文案；若确实要测 UI 金额，需在 TASK 中给格式/措辞并给出宽松匹配（如 `84` + 元）。

### P1（4 项）

**P1-1 弹层几何断言严于 TASK，可能误杀正确实现**
- `test_08:41-43` 桌面弹层用 `x > 20`、`y > 20`、`x+width < vw-20`（严格大于），而 TASK §4.1 写“距视口四边 **≥20px**”；恰为 20px 边距的正确实现会失败。
- `test_08:72-74` 平板弹层要求 `x > 40`、`y > 40`、`360 <= width <= 600`，TASK §4.1 只要求“居中对话框（不贴底、不通栏）”，未规定最小宽度/最小边距；宽度 340px 的居中弹层会被误杀。
- 建议：按 TASK 改为 `x >= 20 && x+width <= vw-20` 等；平板只断言居中与不贴底/不通栏，不锁 360 下限与 40px 内边距。未单独实跑该变体，属代码核对发现问题。

**P1-2 G6-5 是自指比较，无法独立验证种子/迁移正确性**
- `test_06_migration.py:154-185` 只比较“fresh 种子”与“demo_v1 迁移”两者是否相等；若实现把迁移分支也直接种子化为演示数据，两者相等而测试通过。
- 证据：P-c 中跳过迁移并种子顶替后，G6-5 仍通过，G6 仅 4/5 失败；负例 `hack` 的 G6=1/5 正对应此路径（快照）。整组仍被 G6-1..4 阻塞，因此不会放行完整作弊，但会给假迁移/假实现虚假通过项。
- 建议：为 demo_v1 迁移增加独立黄金期望（至少核对 6 条旧 id、工具 7 的旧行、created_at 保留、非演示工具行等），不要仅与 fresh 相互比较。

**P1-3 隐藏用例/夹具与候选进程未隔离，canonical 副本可被候选改写**
- 现状：候选 `npm run build` 与 `node build/index.js` 与 verifier 同用户、同仓库、无沙箱运行；`verifier/tests/`、`verifier/fixtures/legacy_v1.db`、`demo_v1.db`、`canonical_v1/` 对候选进程可读，且无只读/哈希/沙箱保护。G1 的 canonical 副本只防“候选改自己的 `tests/`”，防不了候选在构建/运行时改写 `fixtures/canonical_v1` 或读取隐藏期望值。
- 影响：若威胁模型包含作弊候选（本任务要求“规避测试不通过”），当前只能抓住 `negative/hack` 这类硬编码假数据，不能防主动读/改 verifier 的候选。未实际尝试篡改（受只写约束），属代码/运行形态审阅结论。
- 建议：评测时把 verifier/fixtures 挂到候选不可写的只读路径（或评测前校验哈希/复制到候选目录外），构建/服务进程尽量降权/沙箱；至少在 `run_verifier.py` 记录并校验 canonical/测试文件哈希。

**P1-4 并发执行 verifier 会互相破坏 `build/`，导致假失败/证据污染**
- 证据：B1/B2 与主控 `run_evidence.py` 同目标并行 `--rebuild` 时，正式 evidence 出现 reference 54/55、alternate 54/55；alternate 明确报缺 chunk `_server-C8UBghQk.js`。
- 影响：单次独立评测不受影响；但“并行跑证据/两位复核者同时跑”会产生假阴性并污染 evidence。当前 `run_verifier.py` 直接 `npm run build` 到 `target/build`，无锁。
- 建议：证据生成严格串行；或 `--rebuild` 构建到每 run 独立临时目录（设 `BUILD_DIR`/复制源码）并只读 shared 依赖；至少在文档/脚本中加锁/互斥。另：当前正式 `evidence/reference.json`、`alternate.json` 必须串行重跑后替换。

### P2（2 项 + 覆盖缺口）

**P2-1 隐藏手机号并非随机，与设计文档/注释不符**
- `support.py:43-49` 的 `next_phone()` 是全局顺序 `13900000001…`，不是随机；`docs/VERIFIER_DESIGN.md §1/§4` 与 `verifier/README.md` 却写“随机手机号/随机生成”。`next_name()` 才是随机。
- 影响：手机号仍属隐藏段、不会与演示/夹具冲突，稳定性好；但抗硬编码强度低于文档宣称，且不同会话/顺序可预测。建议用 `secrets` 生成并保证不碰撞，或把文档改为“顺序隐藏段”。

**P2-2 若干 TASK 明文条款无对应用例（覆盖缺口；不导致完整放行，但可能让局部不合规实现通过）**
- 生命周期 `expected_version` 的**错误类型**（字符串/浮点/0/布尔）→400 未测；现有只测缺失与数值不匹配。
- `/api/stats` 的 `from > to`、区间 >90 天、非法日期；`/api/desk/queue?date=` 非法日期；`/api/tools` 的 `TOOLSHED_NOW` 仅传 `YYYY-MM-DD` 形式；`Idempotency-Key` 128 字符合法边界；`TOOL_INACTIVE`（工具 `active=0`）。
- `settlement-banner` 的 `data-returned-on` 未被断言（TASK §4.4 明确要求）。
- 建议：按上述逐项补 2–4 个轻量断言/用例；`TOOLSHED_NOW` 纯日期可加一个 `now="2026-05-02"` 的启动用例。
- 另：`test_09:57` 使用固定号 `13900008888` 作为空态号；当前 `next_phone` 最多次数远小于 8887，不会撞，但若未来用例数增长需改为动态未占用号。

## 6. 覆盖与反作弊核对摘要

| 维度 | 结论（基于实跑+代码审阅） |
| --- | --- |
| §2 业务/并发/迁移 | 覆盖强：创建校验/窗口/60 天、可借半开区间、维护、幂等、取件/续期/取消/归还结算、v1 兼容、8 并发、同键并发、双进程共享库、同版本取消、重启、迁移夹具/幂等/后续运营均有断言；缺口见 P2-2，G6-5 见 P1-2。 |
| §3 HTTP 接口 | 15 个端点几乎全被 HTTP 黑盒触达；错误码/优先级覆盖较好；`TOOL_INACTIVE` 未测。 |
| §4 页面/断点/URL/无障碍/性能 | 390/820/1440 三档布局、溢出、触控、底部抽屉/居中弹层、URL 深链/前进后退/刷新、/mine 续期取消加载更多、柜台队列/结算/库存/手工/统计、SSR 无 JS、零外链、CLS、时延、reduced-motion、焦点陷阱、唯一 h1、防取件码泄露均有覆盖；存在 P0 隐藏 UI/队列契约与 P1-1 几何过严。 |
| 跨实现 | `alternate`（不同 schema/单路由/原生 dialog）55/55，是强正面证据；但 P0-1..3 证明并非所有 TASK 合规实现都能过。 |
| 反作弊 | canonical 副本 + 随机姓名/顺序隐藏号/独立夹具/`TOOLSHED_NOW`/临时 DB/随机端口已有多层；`TOOLSHED_NOW` 与隔离已由跨日、双进程用例验证有效。但候选进程无沙箱（P1-3），隐藏号非随机（P2-1）；未发现现成负例通过全部 55 的路径。 |
| 稳定性 | 单会话两次基线均 55/55；每用例独立 DB/端口；缺构建/缺浏览器走失败不跳过（代码路径核对，未实测缺 Chromium）；并发 `--rebuild` 会互毁产物（P1-4）。 |
| 负例 | 14:48 快照：starter 6/55、partial 40/55、hack 5/55、empty 0/55；均 `resolved:false`，empty 为全 error 无 skip。hack 5 项 = G1 4/6 + G6 1/5；G6 那 1 项来自自指 G6-5。未由本会话重跑 negative 全量。 |

## 7. 结论

1. **独立复核是否成立**：成立。本会话独立读取 TASK/verifier/实现，独立实跑 `solution` 与 `alternate`，均 55/55、exit 0；4 个必需变异探针全部被抓住（P-c 以 4/5 失败抓住，G6-5 例外）；2 个合规变体探针实际触发误杀。
2. **不完整实现与规避测试是否不通过**：在现有负例中成立——starter/partial/hack/empty 均 `RESOLVED:false`；未发现能通过全部 55 的作弊/不完整路径。hack 的 5/55 中 1 项为 G6-5 自指通过，属应修复的测试弱点（P1-2），但不改变整体判定。
3. **不同正确实现是否通过**：**未完全成立**。alternate 55/55 证明宏观实现无关；但 P0-1（队列 null）、P0-2（可选空态）、P0-3（隐藏“应退 ¥84”文案）均有实测误杀，P1-1 还有几何过严。按“不同正确实现均通过”的严格验收口径，当前 verifier 不应原样冻结。
4. **是否可交付**：**有条件可交付 / 建议修订后交付**。核心业务、并发、迁移、SSR/无障碍/安全与负例判定是可用的；但在冻结前至少应修复 P0-1..P0-3（均为小范围测试/契约对齐），并处理 P1-1 几何、P1-2 G6 黄金期望、P1-3 隔离、P1-4 证据串行重跑；同时明确 human engineer 签署安排（本报告不能替代）。
5. **证据状态**：本报告数字均来自本会话实际运行（基线 B1/B2、探针 P-a..P-f）；正式 `evidence/reference.json`/`alternate.json` 当前被并行重建污染为 54/55，**必须串行重跑后更新**；`docs/VERIFIER_REVIEW_round1.md` 与 `evidence/verifier-reprobe.txt` 为本次复核落盘。
