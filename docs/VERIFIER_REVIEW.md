# 独立复核处置与复测（作者侧记录）

> 对应 `docs/VERIFIER_REVIEW_round1.md`（独立复核者原始结论）与 `evidence/verifier-reprobe.txt`（复核探针原始输出）。
> 本文只记录**作者逐条处置**与**修订后的重测**；原始复核报告保持原样不改写。复测原始输出见 `evidence/verifier-retest.txt`，最终矩阵见 `evidence/matrix.md`。

## 0. 复核结论与总体处置

- **复核者**：独立子智能体 `verifier-reviewer`（非出题/参考解/verifier/alternate/negative 作者，未参与编写；独立会话；**不等同人类工程师签署**）。
- **复核基线**（复核者独立实跑、--rebuild、输出仅落其临时目录）：`solution` **55/55**（exit 0，wall 83.4s）、`alternate` **55/55**（exit 0，wall 82.9s）。
- **复核发现**：P0×3（合规实现被误杀）、P1×4（几何过严 / G6-5 自指 / 隔离与完整性 / 并发 `--rebuild` 互毁）、P2×2（手机号非随机、覆盖缺口）；4 个变异探针（P-a..P-d）全部被 verifier 抓住；2 个合规变体探针（P-e/P-f）触发误杀。
- **总体处置**：**P0×3 全部已改**；**P1-1/P1-2/P1-4 已改**；**P1-3 部分改（锁+快照+完整性哈希）+ 如实声明残余风险**；**P2 已改/如实说明**。修订后重测：合规变体相关 25 项全过；G6 黄金期望拦截 fresh/migrated 同错（种子顶替仍由 G6-1..4 拦下，`partial` G6 1/5）；双 verifier 并发经锁串行且均 55/55。
- **证据污染事件（如实记录）**：复核者独立实跑与作者 `scripts/run_evidence.py` 并行 `--rebuild` 同一目标，导致 `build/` 被替换，当时正式 `evidence/reference.json`、`alternate.json` 曾为 54/55（含 `ERR_MODULE_NOT_FOUND`）。该 54/55 是并发产物，**不是** verifier 判定缺陷；已通过 `.verifier.lock` 串行化修复，并在无其它 verifier/build 运行时**串行重跑全部证据**；`evidence/reference.json`、`alternate.json` 均为 55/55、`integrity_ok=true`（见 `evidence/matrix.md`）。round1 中记录的 54/55 作为历史保留不改写。

## 1. 逐条处置

### P0（3 项，均已改 + 复测）

| # | 复核问题 | 处置 | 改动落点 | 复测 |
| --- | --- | --- | --- | --- |
| P0-1 | 队列 `pickup_code: null` 被 G9 误杀（TASK §2.7 允许省略或 null；G4 接受、G9 要求键不存在） | **已改**：G9 改为 `assert not item[0].get("pickup_code")`（省略或 null 均可，只禁真值泄露）；`/` HTML 断言同样只查取件码真值；v1 视图与队列一致允许省略或 null（TASK §2.8/§4.4 同步为"不得泄露取件码"；`test_03` 同步） | `verifier/tests/test_09_a11y_perf_security.py::test_pickup_code_not_leaked_on_staff_surfaces`；`TASK.md §4.4` | `verifier-retest §A`：合规变体显式 `pickup_code: null` → G4/G6/G9 全部通过（25/25） |
| P0-2 | `pickups-empty` 在 TASK §4.4 为"可选"，G8 却强制可见 | **已改**：删除该强制断言（保留 `pickup-row` 计数 == 0 的行为断言）；TASK 仍写空态可选 | `verifier/tests/test_08_staff_cross_device_ui.py::test_staff_queue_settlement_and_ops_stats` | `verifier-retest §A`：去掉 `pickups-empty` testid 的变体 → G8 全过 |
| P0-3 | `/mine` 精确文案 `应退 ¥84` 是 TASK 未声明的隐藏契约 | **已改**：断言改为"已归还卡片展示应退金额数字 `84`"（文案/格式自定）；TASK §4.3 增补"已归还卡片须展示应退金额（含数字即可，文案/格式自定）"，把隐含要求显式化 | `test_08...::test_cross_device_resident_staff_resident_flow`；`TASK.md §4.3` | `verifier-retest §A`：文案 `应退→退款` 的变体通过 |

### P1（4 项：3 已改 + 1 缓解并声明）

| # | 复核问题 | 处置 | 改动落点 | 复测 / 说明 |
| --- | --- | --- | --- | --- |
| P1-1 | 几何断言严于 TASK（桌面严格 `>20`；平板额外锁 `x>40/y>40/360≤width≤600`） | **已改**：桌面按 TASK 改 `x≥20 && x+w≤vw−20 && y≥20 && y+h≤vh−20 && width≤600`；平板只断言"不通栏（x>0 且 x+w<vw）、水平居中（±40px）、不贴底/贴顶（y>20 且 y+h<vh−20）、宽 ≤600"，删除最小宽度/40px 内边距 | `test_08_staff_cross_device_ui.py::test_desktop_borrow_grid_top_nav_and_centered_sheet`、`test_tablet_borrow_grid_and_reserve_sheet`；`docs/VERIFIER_DESIGN.md §3` | `verifier-retest §A`：alternate 合规变体（520px 居中 / 390 移动抽屉）G8 7/7；参考解与替代实现均 55/55 |
| P1-2 | G6-5 仅 fresh-vs-migrated 自指比较；种子顶替迁移可单独过该项 | **已改（附边界说明）**：G6-5 增独立黄金期望——按 TASK §1.3 核对 8 工具目录与演示预订 1–6 的 `unit_code/status/rent_fee/deposit/refund/picked_up_on/returned_on/created_at`（fresh 与 migrated 双方都核对），拦截"两边同错"；**边界如实说明**：因 TASK 规定 fresh 种子与 demo 库迁移结果相同，把迁移分支换成演示种子仍会通过 G6-5 这一项；但独立夹具 G6-1..4 会拦下（`partial` G6 1/5：G6-1..4 失败）——整组仍不通过，不存在局部放行 | `test_06_migration.py::test_fresh_seed_matches_migrated_demo_snapshot`；`docs/VERIFIER_DESIGN.md §3` | `verifier-retest §B`：`negative/partial` G6 **4 failed / 1 passed**（G6-5 通过属契约使然；G6-1..4 全部失败） |
| P1-3 | 候选与 verifier 同用户、同仓库、无沙箱；隐藏用例/夹具可读可写，canonical 无保护 | **部分改 + 如实声明**：① `run_verifier.py` 把 `fixtures/` 复制到临时快照并通过 `VERIFIER_FIXTURES` 注入（pytest 不直接读仓库内可被候选改写的夹具）；② 测试前后对 verifier 源/夹具/canonical 做 SHA-256 指纹比对，变更 → `integrity_ok=false` 且强制 `RESOLVED:false`；③ `.verifier.lock` 串行化；④ 文档/README 明确。**残余风险**：候选进程与 verifier 同用户运行，无 OS 级沙箱，无法防御同用户恶意进程主动读取隐藏用例/期望值或"临时改写后恢复"；生产化评测建议容器/只读挂载/降权运行。**不声称已完全防住主动作弊** | `verifier/run_verifier.py`（`verifier_fingerprint`/`baseline_fp`/`integrity_ok`）；`verifier/tests/support.py`（`VERIFIER_FIXTURES`）；`docs/VERIFIER_DESIGN.md §5/§9`；`README.md §6` | 最终 6 份证据 JSON 均含 `integrity_ok: true`；复核者的负例分析（starter/partial/hack/empty 均不通过）不变；主动篡改探针未执行（避免污染仓库），残余风险已如实声明 |
| P1-4 | 并发 `--rebuild` 互相替换同一目标 `build/`，造成假失败/证据污染 | **已改**：`run_verifier.py` 以 `.verifier.lock`（`O_EXCL` 创建，等锁 ≤15 分钟，30 分钟陈旧锁自动清理）串行化"构建+测试"整段；`scripts/run_evidence.py` 本身顺序执行；README/设计文档明示勿并行；`--rebuild` 的构建在锁内完成 | `verifier/run_verifier.py`（`acquire_lock`/`release_lock`/`lock_wait_seconds`）；`README.md §6`；`verifier/README.md`；`docs/VERIFIER_DESIGN.md §6` | `verifier-retest §C`：同一 solution 同时启动两个 verifier（`--no-build`）→ `lockA` 55/55（wait 0s）、`lockB` 55/55（wait ≈70s）、`integrity_ok=true`；正式证据在无并发时串行重跑，`reference`/`alternate` 均 55/55（`evidence/matrix.md`） |

### P2（2 项）

| # | 复核问题 | 处置 |
| --- | --- | --- |
| P2-1 | `next_phone()` 实为顺序号，与"随机"文档不符 | **已改**：改用 `secrets` 随机生成 `139` 段 8 位（避开演示 `138000010xx`、夹具 `139000020xx`、固定用例号；进程内去重）；测试中固定号 `13900008888`/`13900007777` 全部改为 `next_phone()`；`TASK §6`、`verifier/README.md`、`docs/VERIFIER_DESIGN.md §1/§4`、`SOURCE_AND_LICENSE.md` 同步为"139 段随机" |
| P2-2 | 覆盖缺口：`expected_version` 错误类型、stats/queue 参数、纯日期 `TOOLSHED_NOW`、128 字符 key、`TOOL_INACTIVE`、`settlement-banner data-returned-on` | **部分改**：已补——`expected_version` 类型 `"1"/1.5/0/true` → 400（extend/cancel/pickup/return）；`/api/desk/queue` 非法/非补零日期 → 400；`/api/stats` 区间 >90 天、非法日期、`from>to` → 400；`TOOLSHED_NOW=2026-05-03` 纯日期重启（G5）；`Idempotency-Key` 128 字符合法且可重放（G3）；`settlement-banner data-returned-on` 断言（G8）。**未改/如实说明**：`TOOL_INACTIVE` 无公开上下架接口可在黑盒中构造，保留为 TASK 防御性契约并在 `TASK §2.4` 标注；未新增独立用例（不阻塞验收，不属 P0/P1） |
| 额外 | 时延用例在重负载下出现过假阴性（并发构建/多任务时） | **加固（不降低 1.5s 预算）**：可重复项（开抽屉、筛选）各测两次取较小值；`fill` 前等待水合并校验输入值未被水合回填覆盖；等待选择器放宽至 15–20s，预算断言仍为 1.5s；`docs/VERIFIER_DESIGN.md §3` 同步说明 |

## 2. 复测汇总（`evidence/verifier-retest.txt`）

| 项 | 命令/对象 | 结果 |
| --- | --- | --- |
| A 合规变体 | `alternate` 临时副本（`pickup_code: null`、去 `pickups-empty`、`应退→退款`）→ G4/G6/G7/G8/G9 共 25 项 | **25 passed**（P0-1/2/3、P1-1 全部不再误杀；`npm ci` + `npm run build` 成功） |
| B G6 黄金期望 | `negative/partial` → `test_06_migration.py` | **4 failed / 1 passed**（G6-1..4 失败；G6-5 通过属契约使然，见 P1-2） |
| C 并发锁 | 两个 `run_verifier.py --target solution --no-build` 同时启动 | 两个 **55/55**、`integrity_ok=true`；一者 `lock_wait=0s`，另一者 `lock_wait≈70s`（串行） |
| 正式矩阵 | 无并发串行重跑 `scripts/run_evidence.py` | `reference`/`alternate` 各 **55/55**；`starter` 6/55；`partial` 40/55；`hack` 5/55；`empty` 0/55；6 份 JSON 均 `integrity_ok=true`（`evidence/matrix.md`） |

## 3. 未采纳 / 仍存在的边界（如实声明）

1. **人类工程师署名**：本复核为独立 AI 子智能体，不是人类工程师签署；如验收方要求"工程师独立复核/签署"，需由人类工程师按 `verifier/README.md` 复跑（`python verifier/run_verifier.py --target solution --rebuild` ≈1–2 分钟）并签署。本交付不伪造签名。
2. **OS 级沙箱（P1-3 残余）**：同一用户下运行候选与 verifier，无容器/只读挂载/降权；已用锁 + 夹具快照 + 前后哈希完整性缓解，但无法阻止同用户恶意进程读取隐藏用例或临时篡改后恢复。生产化评测建议放入只读挂载/容器/独立用户。
3. **`TOOL_INACTIVE`**：无公开下架接口，黑盒隐藏用例不覆盖（TASK 已注明防御性契约）。
4. **`pickups-empty` / 结算文案**：按 TASK 为可选/不锁措辞；只要求行为与金额数字。
5. **G6-5 自比边界**：见 P1-2；迁移正确性由独立夹具 G6-1..4 承担。
6. **范围边界**：仅 Chromium 无头；不覆盖 Firefox/WebKit/真机/弱网；迁移仅 TASK §2.9 的 v1 schema；性能阈值为宽松本机值。详见 `docs/VERIFIER_DESIGN.md §9`。

### 3.1 人类工程师复核/签署交接模板（供验收方使用）

若验收方要求"人类工程师独立复核/签署"，请由未参与本交付的人类工程师按下方模板复跑并签署；本交付不代签、不伪造。

| 项 | 填写 |
| --- | --- |
| 复核人姓名 / 角色 / 所属机构 | （验收方填写） |
| 复核日期 / 时区 | （验收方填写） |
| 复跑命令 | `python verifier/run_verifier.py --target solution --rebuild --out <日志> --json <结果>`；可选全量 `python scripts/run_evidence.py`；或 `python -m pytest tests -q` |
| 环境（Node / Python / Playwright / Chromium） | 参照 `evidence/env.txt`；缺 Chromium 先执行 `python -m playwright install chromium` |
| 复核对象 | `TASK.md`、`task/workspace/`、`solution/`、`verifier/`、`alternate/`、`negative/`（提交哈希：`git rev-parse HEAD`） |
| 实跑结果（passed/total、RESOLVED、exit code、日志路径） | （复核人填写；期望片段：`passed 55/55 (collected 55) \| pytest_rc=0 \| score=100.0 \| …s`、`RESOLVED: true`、exit 0、`integrity_ok=true`） |
| 抽查项（探针/负例/合规变体） | 可参照 `evidence/verifier-reprobe.txt`、`evidence/verifier-retest.txt` 任选复跑 |
| 结论（通过 / 有条件通过 / 退回）与理由 | （复核人填写） |
| 签署（姓名 / 签名 / 日期） | （复核人填写） |

> 记录落点：验收方可把签署页追加到本文件 §3.1 之后、放入验收报告，或附 `evidence/`；原始 `docs/VERIFIER_REVIEW_round1.md`（独立 AI 复核者）与本文保持不改写。

## 4. 复核后结论

- **修订后，"不同正确实现均通过"成立**：`alternate`（异构 schema/单路由/原生 dialog）55/55；合规变体（`pickup_code:null`、可选空态、文案自由、几何恰为 ≥20px/410px 居中）25 项全过。
- **"不完整/规避不通过"成立**：`starter` 6/55（仅 G1）、`partial` 40/55（G3/G4/G5/G6/G8 失败）、`hack` 5/55、`empty` 0/55；G6 独立夹具+黄金期望不放过种子顶替。
- **独立复核成立**：复核者为未参与编写的独立子智能体，独立实跑基线 55/55×2、4 个变异探针全部被抓住、2 个合规变体暴露的问题已逐条修复或如实声明。
- **建议**：可交付；若验收方要求人类工程师签署或 OS 级隔离，按 §3 交接/补做，不改变现有实跑记录与结论。
