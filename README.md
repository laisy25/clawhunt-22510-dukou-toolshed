# 渡口工具站 · 邻里工具借还 —— SvelteKit 全栈 · 跨端适配编码题（ClawHunt #22510 交付包）

> **一句话**：把已上线的**桌面端**社区工具借还台账（v1：SvelteKit 2 + Svelte 5 + SQLite）升级为 **v2 全栈跨端系统**——居民手机自助查可借/预订/取件码/续期/取消/看结算，店员平板凭码取件与损坏/逾期归还结算，运营桌面看队列/单元维护/统计；同一份 SQLite 库上完成**幂等键、乐观锁、`BEGIN IMMEDIATE` 并发与双进程不超卖、半开区间可借、v1 存量库原地迁移、游标分页、三端响应式（底部标签栏/底部抽屉/居中弹层）、URL 深链/后退前进、焦点陷阱、44px 触控、SSR 与性能预算**。
> **交付形态**：**一道完整的题**（任务说明 + 初始 workspace + 参考解 + 独立 verifier + 独立替代实现 + 负例 + 证据 + 来源授权），一单一件，不是业务系统。

| 项 | 值 |
| --- | --- |
| 任务 | ClawHunt #22510 · 客户代发「数据采集试点」B5 全栈 Coding 复杂任务（跨端适配 · SvelteKit 全栈 · 专家，平台托管 $110） |
| 交付 | 一道可复跑、可判分的编码题：**9 组 55 项隐藏用例** + 参考解自检 22 项（7 v1 + 15 v2）+ 7 项 v1 既有回归 |
| 技术栈 | SvelteKit 2.70.4 + Svelte 5.63.0 + Vite 7.3.8 + `@sveltejs/adapter-node` 5.5.8 + Node 24 内置 `node:sqlite`（无原生依赖、无外部服务） |
| 应用领域 | 社区工具借还：8 件工具 / 19 个单元 / 预订 / 取件码 / 续期 / 取消 / 归还结算（押金·逾期·损坏）/ 单元维护 / 队列 / 统计 |
| 仓库 | https://github.com/laisy25/clawhunt-22510-dukou-toolshed （public） |
| 许可 | MIT（题目 / 初始项目 / 参考解 / 替代实现 / verifier / 数据 / 文档 / 截图）；运行时依赖不随仓分发，见 `SOURCE_AND_LICENSE.md` |
| 状态 | 已实做跑绿：参考解 **55/55**、独立替代实现 **55/55**、v1 初始仅过 G1（6/55）、半成品 40/55、硬编码假 UI 5/55、空提交 0/55；证据见 `evidence/` |
| 工期 | 2 天（已做绿，中标即可配合验收，含 1 轮缺陷修订） |

**编号映射**：平台任务 **#22510** ↔ 客户侧子项 **#13497**（任务标题 `[客户代发] B5 跨端适配·SvelteKit 全栈·专家·#13497`）；任务原文（标题/预算/描述/5 条验收）留档 `evidence/problem-22510.json`（`GET /api/v1/problems/22510` 实拉）；仓库 / `TASK.md` / `verifier` / 证据均以平台任务号 **#22510** 命名；`TASK.md §2–§6` 与本单 5 条验收逐项对应。

## 1. 客户 5 条验收对照

| 验收原文 | 交付物 | 证据 | 验收用例 |
| --- | --- | --- | --- |
| 1. 一道完整的「SvelteKit 全栈·跨端适配」题：任务说明、初始 workspace、参考解、verifier 齐全 | `TASK.md`（§1 现状 → §7 来源；业务/接口/UI/评测契约）；`task/workspace/`（可启动 v1 + 7 项既有回归 + 演示种子）；`solution/`（v2 参考解 + 22 项自检）；`verifier/`（9 组 55 项黑盒 + 独立夹具 + 权威副本）；`alternate/`（独立替代实现）；`negative/{partial,hack,empty}` | `evidence/reference.json`、`evidence/tests.txt`、`evidence/delivery-check.txt` | `tests/test_delivery.py::test_ac1_complete_task_four_parts`、`test_task_contract_and_documentation_alignment` |
| 2. 环境能独立启动并稳定复现 | `npm ci && npm run build` → `node build/index.js`；`TOOLSHED_DB` / `TOOLSHED_NOW` 语义固定；全新库种子、v1 存量库迁移、v2 重启三种入口；`--rebuild` 从源码构建；版本锁定 `package-lock.json` | `evidence/reference.txt`（55/55、`RESOLVED: true`）、`evidence/alternate.txt`（55/55）、`evidence/reference-selftests.txt`（22 passed）、`evidence/starter-v1-tests.txt`（7 passed）、`evidence/env.txt` | `tests/test_delivery.py::test_ac2_environment_starts_and_reproduces`、`verifier/tests/test_05_concurrency.py::test_restart_persists_state_and_idempotency_replay`、`test_06_migration.py::test_migration_is_idempotent_across_restarts` |
| 3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互 | 黑盒 verifier：G1 回归、G2–G4 正确性、G5 并发/多进程/重启、G6 迁移、G7–G9 三端交互/跨端/无障碍/性能；独立复核 round1（3 P0 + 4 P1 + 2 P2 + 4 变异探针 + 2 合规变体）→ 作者逐条处置与复测；CLS/时延/触控/几何/焦点/外链断言 | `docs/VERIFIER_DESIGN.md`、`docs/VERIFIER_REVIEW_round1.md`、`docs/VERIFIER_REVIEW.md`、`evidence/verifier-reprobe.txt`、`evidence/verifier-retest.txt`；**独立复核者=独立子智能体 `verifier-reviewer`（非作者）；未伪造人类工程师署名，如需人类工程师签署由第三方按 §4 复跑并补签** | `tests/test_delivery.py::test_ac3_verifier_covers_functionality_regression_correctness_perf`、`verifier/tests/test_09_a11y_perf_security.py::test_cumulative_layout_shift_budget`、`test_08_staff_cross_device_ui.py::test_touch_targets_and_overflow_on_all_pages_mobile` |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | 负例：`task/workspace`（仅 G1）、`negative/partial`（缺迁移/幂等/版本/响应式）、`negative/hack`（硬编码假数据 + 假 UI）、`negative/empty`；独立替代实现 `alternate/`（不同 schema/列名、单 catch-all API、原生 `<dialog>`） | `evidence/matrix.md`、`evidence/alternate.json`（55/55）、`evidence/partial.json`（40/55）、`evidence/hack.json`（5/55）、`evidence/empty.json`（0/55）、`evidence/verifier-reprobe.txt`、`evidence/verifier-retest.txt` | `tests/test_delivery.py::test_ac4_incomplete_and_circumvention_fail_alt_passes`、`test_verifier_is_black_box_and_implementation_independent`、`verifier/tests/test_03_reservation_rules.py::test_idempotency_replay_conflict_and_scope`、`test_05_concurrency.py::test_two_processes_shared_db_no_oversell` |
| 5. 附来源与授权说明 | `SOURCE_AND_LICENSE.md`（逐项来源、合成数据与号段声明、无隐私/凭证、依赖许可证、AI 训练/评测/改写授权、溯源）；`LICENSE`（MIT）；夹具可由 `verifier/data/make_fixtures.py` 重建；`evidence/SHA256SUMS.txt` | `evidence/delivery-check.txt`、`SOURCE_AND_LICENSE.md`、`LICENSE`、`evidence/SHA256SUMS.txt` | `tests/test_delivery.py::test_ac5_sources_license_and_data_provenance`、`test_evidence_and_self_check_consistency` |

## 2. 题目与难度（摘要）

- **多轮演进（v1 → v2）**：v1 是仅桌面（`min-width: 1180px`）的柜台台账，只有工具/租借两表、手工登记与归还、`/` 一个页面；v2 要求补齐居民端（`/borrow`、`/mine`）与三端适配，并在既有模块、数据与 7 项回归之上持续修改、保留已有功能。
- **为什么是专家级**：
  - **规则相互作用**：半开区间 `[start,end)` 占用、最小空闲单元分配与相邻复用、维护单元排除与 `UNIT_IN_USE`、取件窗口闭区间、续期 14 天上限与同单元冲突、逾期 `× 日租金 × 2` 与损坏费从押金扣除（不足记补缴）、`version` 乐观锁与"版本先于状态/取件码"优先级、错误码与 `details.field` 契约。
  - **跨层一致**：HTTP API / SQLite 事务 / 迁移 / 页面 / URL 状态 / 幂等键 / 版本号；`BEGIN IMMEDIATE` + `busy_timeout` + 忙重试使单进程 8 并发与**双进程共享库**都不超卖；同 key 并发只落 1 条（1×201 + 5×200）；同版本并发取消只 1 胜。
  - **真实迁移**：v1 存量库（独立夹具：4 工具/7 租借/id 11–17）原地迁移保 id/保历史/保 `created_at`/回填金额与单元；重启幂等；全新库种子与"演示库迁移"逐字段一致；旧接口改由 v2 数据提供但视图保持 v1。
  - **真跨端**：三档断点（≤639 / 640–1023 / ≥1024）、底部标签栏与顶栏切换、移动端底部抽屉 vs 平板/桌面居中弹层、44px 触控、URL 深链/后退前进/刷新恢复、底部抽屉焦点陷阱/Esc/回焦、`prefers-reduced-motion`、CLS ≤ 0.15 与 < 1.5s 交互时延、SSR（无 JS 可读）、**零外链**、取件码不在柜台泄露。
- **隐藏数据防背答案**：随机手机号（`139` 段 `secrets` 随机 8 位）与姓名；`TOOLSHED_NOW` 注入多个日期并重启；迁移夹具与演示种子完全不同（防硬编码）；双进程共享库；跨端全链路（手机预订 → 平板取件 → 桌面损坏归还 → 手机看结算）。
- **实现无关**：参考解与独立替代实现（不同表/列名、单 catch-all API、原生 `<dialog>`）在同一 verifier 上均 **55/55**。

## 3. 目录结构

```
TASK.md                        给解题者的完整任务书（§1 现状 → §2 业务口径 → §3 接口 → §4 页面/交互 → §5 范围 → §6 评测 → §7 来源）
README.md / SOURCE_AND_LICENSE.md / LICENSE / pytest.ini
task/workspace/                初始 workspace（v1，可直接启动）
  src/lib/server/{seed,db,service,errors}.js；src/routes/{+page.svelte,+page.server.js,api/**}
  tests/{v1.test.mjs,harness.mjs}（7 项既有回归；支持 BASE_URL 注入）
solution/                      参考解（v2 全量）：src/lib/server/{db,service,clock,dates,errors,seed}.js
  src/routes/{+page.svelte,borrow,mine}/ + src/lib/components/{Sheet,ReserveSheet,ExtendSheet,CancelSheet,PickupSheet,ReturnSheet}.svelte
  tests/{v1.test.mjs,v2.test.mjs}（22 项自检）
alternate/                     独立替代实现（v2 全量）：src/lib/server/store.js（单数据层）+ src/routes/api/[...path]/+server.js（单路由）
  + src/lib/components/Dialog.svelte（原生 <dialog>）+ 自有配色/布局；tests/v1.test.mjs 原样保留
verifier/
  run_verifier.py               入口：构建候选（npm ci/build）→ pytest → JUnit → 9 组 55 项 → BLOCKING/score/RESOLVED
  tests/test_01..09_*.py        55 项隐藏用例 + conftest.py + support.py
  fixtures/legacy_v1.db         独立 v1 存量库夹具（4 工具/7 租借/id 11–17）
  fixtures/demo_v1.db           v1 演示库（8 工具/6 租借）
  fixtures/canonical_v1/        v1 既有测试权威副本（防掏空/改测试）
  data/make_fixtures.py         夹具确定性重建 + canonical 同步
negative/
  partial/                      半成品（缺迁移/幂等/版本/响应式）→ 40/55
  hack/                         硬编码假数据 + 假 UI → 5/55
  empty/                        空提交 → 0/55
docs/
  VERIFIER_DESIGN.md            55 项清单、阈值与几何口径、反作弊、实现无关性、边界
  VERIFIER_REVIEW_round1.md     独立复核者原始结论（3 P0 + 4 P1 + 2 P2 + 4 变异探针 + 2 合规变体）
  VERIFIER_REVIEW.md            作者逐条处置与复测（P0/P1 全修；P1-3 缓解+如实声明；P2 已改）
tests/test_delivery.py          交付验收测试（8 项；读 evidence 实跑产物）
scripts/run_evidence.py         一键重跑：矩阵 + 自检 + 验收测试 + 交付自检 + 哈希
scripts/check_delivery.py       交付自检（写 evidence/delivery-check.txt）
evidence/                       实跑输出（txt/json/console）、截图（参考解 14 张 + 替代实现 14 张）、matrix.md、env.txt、SHA256SUMS.txt、delivery-check.txt、tests.txt、verifier-reprobe.txt、verifier-retest.txt
```

**解题者可见 vs 验收材料**：解题者拿 `TASK.md` + `task/workspace/`；`solution/`、`alternate/`、`verifier/`（黑盒、不泄露答案）、`negative/`、`tests/`、`evidence/`、`docs/` 为交付/验收材料。

## 4. 快速复跑

环境：Node.js 24+（内置 `node:sqlite`）；Python 3.11+ 且 `pip install pytest playwright httpx`（仅评测端）；Chromium（`python -m playwright install chromium`，一次）。首次 `npm ci` 需 npm registry；之后全程离线、仅本机回环。本机实跑环境见 `evidence/env.txt`（Windows 11 / Node 24.14.0 / npm 11.9.0 / Python 3.14.0 / pytest 9.2.0 / Playwright 1.66.1 / Chromium 151.0.7922.34）。

```bash
# ① 候选安装/构建（各 target 各自 npm ci；node_modules 与 build 不入库）
cd task/workspace && npm ci && npm run build && npm test && cd ../..
cd solution     && npm ci && npm run build && npm test && cd ../..
cd alternate    && npm ci && npm run build && cd ../..
cd negative/partial && npm ci && npm run build && cd ../..
cd negative/hack    && npm ci && npm run build && cd ../..

# ② 参考解 55/55、score 100、RESOLVED: true（约 70–110 秒；一步判定）
python verifier/run_verifier.py --target solution --rebuild --out evidence/reference.txt --json evidence/reference.json --screenshots evidence/screenshots

# ③ 其余候选
python verifier/run_verifier.py --target alternate --rebuild --out evidence/alternate.txt --json evidence/alternate.json --screenshots evidence/screenshots-alternate
python verifier/run_verifier.py --target task/workspace --rebuild --out evidence/starter.txt --json evidence/starter.json
python verifier/run_verifier.py --target negative/partial --rebuild --out evidence/partial.txt --json evidence/partial.json
python verifier/run_verifier.py --target negative/hack --rebuild --out evidence/hack.txt --json evidence/hack.json
python verifier/run_verifier.py --target negative/empty --rebuild --out evidence/empty.txt --json evidence/empty.json

# ④ 一键全量证据（6 候选 + 自检 + 交付验收 + 交付自检 + 哈希；约 9–11 分钟，建议勿与重型任务并行）
python scripts/run_evidence.py
python scripts/check_delivery.py     # 单独复跑交付自检（scripts/run_evidence.py 已包含）
```

单独运行参考解：`cd solution && TOOLSHED_DB=./data/solution.db TOOLSHED_NOW=2026-05-02T10:00:00+08:00 node build/index.js` → `http://127.0.0.1:3000`（`/borrow` 居民借用、`/mine` 我的租借、`/` 柜台工作台；`PORT` 可覆盖）。
独立复核/换机：见 `docs/VERIFIER_REVIEW.md` 与 `verifier/README.md`；换机先复跑 `scripts/run_evidence.py` 记录新环境（几何/时延阈值已留余量，见 `docs/VERIFIER_DESIGN.md §3/§6`）。

## 5. 实跑矩阵（verifier，`--rebuild` 从源码构建）

| 候选 | 功能通过 | score | RESOLVED | 失败组 | 证据 |
| --- | --- | --- | --- | --- | --- |
| `solution/` 参考解（v2） | **55/55** | 100.0 | **true** | — | `evidence/reference.{txt,json}` |
| `alternate/` 独立替代实现 | **55/55** | 100.0 | **true** | — | `evidence/alternate.{txt,json}` |
| `task/workspace/` 初始 v1 | 6/55 | 10.9 | false | G2–G9（仅 G1 回归 6/6 通过） | `evidence/starter.{txt,json}` |
| `negative/partial` 半成品 | 40/55 | 72.7 | false | G3(6/7)、G4(3/7)、G5(1/5)、G6(1/5)、G8(5/7) | `evidence/partial.{txt,json}` |
| `negative/hack` 硬编码假 UI | 5/55 | 9.1 | false | G1(4/6)、G2–G9 几乎全失败 | `evidence/hack.{txt,json}` |
| `negative/empty` 空提交 | 0/55 | 0.0 | false | 全部（构建失败→全部失败，不跳过） | `evidence/empty.{txt,json}` |

> 精确数值、耗时与 pytest 末行以 `evidence/matrix.md` 与 `evidence/*.json` 为准；`evidence/delivery-check.txt` 为交付自检逐项结果；参考解自检 22 passed（7 v1 + 15 v2）、v1 既有测试 7 passed（`evidence/reference-selftests.txt`、`evidence/starter-v1-tests.txt`）。
> **数字 → 文件映射**：`55/55` → `evidence/reference.{txt,json}` 与 `alternate.{txt,json}`；`22 passed` → `evidence/reference-selftests.txt`；`7 passed` → `evidence/starter-v1-tests.txt`；`6/55` → `starter.*`；`40/55` → `partial.*`；`5/55` → `hack.*`；`0/55` → `empty.*`；截图 → `evidence/screenshots/`（14 张参考解）与 `evidence/screenshots-alternate/`（14 张替代实现）；探针 → `evidence/verifier-reprobe.txt`；重测 → `evidence/verifier-retest.txt`。每个 JSON 含 `at`/`duration_seconds`/`expected_tests`/`collected`/`passed`/`failed`/`pytest_rc`/`pytest_tail`/`build`/`integrity_ok`；`matrix.md` 逐行列出；**无自报跑分**。
> **运行记录**：`evidence/*.console.txt` 为各次 runner 控制台输出；`evidence/matrix.md` 列出 `at`、退出码与 pytest 末行；`evidence/SHA256SUMS.txt` 固定关键交付件（文本按 LF 归一化后 SHA-256）。

## 6. 评测器与独立复核

- **黑盒**：只经 `npm run build` + `node build/index.js` 启动候选，HTTP + Playwright/Chromium 访问；不 import 候选、不读候选源码、不检查候选 DB 内部表名/列名（迁移只从 HTTP 观察）；每个用例独立临时 DB/端口/时钟；`run_verifier.py` 要求收集满 55、passed 55、`pytest_rc==0`、9 组非空全过、`integrity_ok` 才 `RESOLVED: true`。**串行与完整性**：`.verifier.lock` 串行化「构建+测试」（并发 `--rebuild` 会互相替换 `build/`）；pytest 使用夹具临时快照并前后比对 verifier 源/夹具/canonical 的 SHA-256（被改写 → `integrity_ok=false`）。
- **独立复核**：`docs/VERIFIER_REVIEW_round1.md` 由**独立复核者**（独立子智能体 `verifier-reviewer`，未参与题目/参考解/verifier 编写，非作者）完成：静态对照 `TASK.md` 逐条覆盖审计 + 基线实跑（solution/alternate 各 55/55）+ **4 个变异探针**（P-a 幂等短路、P-b 版本短路、P-c 迁移顶替、P-d 去 testid，全部被抓住）+ **2 个合规变体探针**（P-e/P-f，暴露 3 个 P0 误杀与 1 个 P1 几何过严）+ 覆盖/反作弊/稳定性审计。作者逐条处置与复测见 `docs/VERIFIER_REVIEW.md`：**P0×3、P1-1/P1-2/P1-4 已修**；**P1-3 以 `.verifier.lock` + 夹具快照 + 完整性哈希缓解并如实声明同用户无 OS 沙箱的残余风险**；P2 已改（随机手机号、版本类型/参数校验/128 字符键/纯日期时钟/`data-returned-on` 断言）。修订后复测见 `evidence/verifier-retest.txt`：合规变体（`pickup_code:null`、去 `pickups-empty`、`应退→退款`）相关 25 项全过；G6 黄金期望拦截 fresh/migrated 同错；种子顶替由 G6-1..4 拦下（`negative/partial` G6 1/5）；双 verifier 并发经锁串行且均 55/55。原始探针输出见 `evidence/verifier-reprobe.txt`。复核者未修改 `verifier/`、`TASK.md`、`solution/`、`alternate/`、`task/`、`negative/`。
- **职责分离声明**：复核者与作者为不同会话/不同上下文；复核在独立临时副本上做变异探针，不借用作者结论；作者处置后保留原始记录与复测数字，不删除未采纳项。
- **外部人工复核（如实声明）**：当前**未由人类工程师署名**；如客户/验收方要求外部工程师复核或签署，可由第三方按 §4 一步复跑（`python verifier/run_verifier.py --target solution --rebuild`，约 1–2 分钟）并签署，或由交付方另行安排；不伪造签名，不改变已有实跑记录与结论；交接与签署模板见 `docs/VERIFIER_REVIEW.md §3.1`。
- **证据口径**：`evidence/<case>.json` 含 `at`/`duration_seconds`/`expected_tests`/`collected`/`passed`/`failed`/`pytest_rc`/`pytest_tail`；`evidence/<case>.txt` 为同一次运行完整日志（含原始 `N passed in …` 末行）；`evidence/matrix.md` 逐行列运行时、退出码与 pytest 末行；`evidence/env.txt` 记录环境与固定版本；`SHA256SUMS.txt` 校验关键文件；`tests.txt` 汇总自检/既有回归/交付验收。
- **环境依赖与降级**：候选需 Node 24 + npm（首次 `npm ci` 需 registry）；verifier 需 Python + pytest + Playwright + Chromium。**缺 Chromium → G7–G9 失败 → `RESOLVED: false`（不跳过/不默认通过）**；候选构建失败/无 `build/index.js` → 全部 55 项失败（`negative/empty` 即 0/55）；缺 Node → G1 的 node 测试与所有服务器用例失败。G1–G6 的 API 用例在无浏览器环境仍可给诊断，但整体 `RESOLVED` 以 55 项全过为准。
- **负例与替代实现**：`task/workspace`（仅 G1）、`negative/partial`（缺迁移/幂等/版本/响应式 → 40/55，G6 1/5）、`negative/hack`（假数据 → 5/55）、`negative/empty`（0/55）与独立 `alternate/`（55/55）共同标定"不完整/规避不通过、不同正确实现通过"。
- **已知边界**：仅 Chromium/本机回环；不覆盖 Firefox/WebKit/真机/弱网；并发仅单进程多线程 + 双进程共享 SQLite；迁移仅 TASK §2.9 的 v1 schema；性能为宽松本机阈值（1.5s / CLS 0.15）；不逐像素比视觉；不做模型盲测/人工美学评分。详见 `docs/VERIFIER_DESIGN.md §9`。

## 7. 来源与授权（摘要）

全部原创：题目、v1 初始项目、v2 参考解、独立替代实现、verifier、夹具、演示与隐藏数据、文档与截图（`SOURCE_AND_LICENSE.md` 逐项列明）。数据为**虚构合成**（演示号段 `138000010xx`，夹具 `139000020xx`，隐藏用例 `139` 段随机），**无真实生产数据、真实个人信息、有效凭证或无权对外交付的第三方素材**；页面零外链、无外部字体/脚本/图片。原创内容以 **MIT** 发布，明确覆盖 AI 模型训练、评测、改写加工与再分发（非独占）。运行时依赖（SvelteKit/Svelte/Vite 等 MIT；Playwright Apache-2.0；Chromium 不随仓分发）不随仓库再分发，由 npm/PyPI 官方渠道安装。`scripts/check_delivery.py` 与 `tests/test_delivery.py` 自动扫描非合成号段并校验来源声明。

## 8. 工期、修改边界与响应

- **工期**：2 天（参考解/替代实现/verifier/负例/证据均已做绿；中标即可配合验收，含 1 轮缺陷修订）。
- **修改边界（验收口径内，≤2 天免费 1 轮）**：文案/标签、样式与布局细节、补充用例/文档、`TASK.md` 措辞澄清；**不改**业务规则、错误码、HTTP 字段契约、计费公式、迁移语义、三档断点与验收断言（如需改按 0.15 人日/项 ≈ $7.60 另行确认）。
- **响应**：反馈后 24 小时内确认；阻断类 24 小时、P1 48 小时、P2/文案 72 小时内修复或记入下轮。
- **已交付范围不二次收费**；换题/换栈/换领域按新题重新报价。
