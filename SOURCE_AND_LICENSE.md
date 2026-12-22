# 来源与授权说明（SOURCE_AND_LICENSE）

> 对应 ClawHunt #22510 验收第 5 条「附来源与授权说明」，以及「权利与合规」要求：来源可追溯、授权覆盖 AI 模型训练与评测、可改写加工；不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容；开源或购买素材须附来源与许可证。

## 1. 交付物与来源（全部原创）

| 交付件 | 内容 | 来源 | 获取/生成方式 |
| --- | --- | --- | --- |
| `TASK.md` | 题面与唯一业务/接口/UI/评测契约（§1 现状 → §7 来源） | ClawHunt #22510 任务原文 + 本交付原创撰写 | 仓库根；任务原文留档 `evidence/problem-22510.json` |
| `task/workspace/` | 初始 workspace（v1 桌面台账：SvelteKit 2 + Svelte 5 + 内置 `node:sqlite`；7 项既有回归；8 工具/6 租借演示种子） | 交付方原创 | 仓库内；`npm ci && npm run build && npm test` |
| `solution/` | 参考解 v2（全栈业务/迁移/并发/幂等/三端 UI；22 项自检） | 交付方原创 | 仓库内；`verifier/run_verifier.py --target solution` |
| `alternate/` | 独立替代实现 v2（不同 schema/单 catch-all API/原生 `<dialog>`；55/55） | 交付方原创 | 仓库内；`--target alternate` |
| `verifier/` | 独立黑盒评测器（9 组 55 项；HTTP + Playwright/Chromium）；夹具生成脚本 | 交付方原创（独立复核见 `docs/VERIFIER_REVIEW_round1.md`） | 仓库内；`python verifier/run_verifier.py --target <dir>` |
| `verifier/fixtures/*.db` | 独立 v1 存量库（4 工具/7 租借，id 11–17）与 v1 演示库（8 工具/6 租借，id 1–6） | 交付方原创、由 `verifier/data/make_fixtures.py` 确定性生成 | `python verifier/data/make_fixtures.py` |
| `verifier/fixtures/canonical_v1/` | v1 既有测试权威副本 | 从 `task/workspace/tests/` 复制 | `make_fixtures.py`；`scripts/check_delivery.py` 校验一致 |
| `negative/{partial,hack,empty}/` | 负例：半成品、硬编码假数据、空提交 | 交付方原创 | 仓库内；`scripts/run_evidence.py` 矩阵实跑 |
| `evidence/` | 实跑日志/JSON/截图/矩阵/环境/哈希/tests.txt/delivery-check.txt | 本机实跑产物（非手写） | `python scripts/run_evidence.py` 一键重跑；`SHA256SUMS.txt` 固定哈希 |
| `docs/` | verifier 设计、独立复核记录与处置 | 交付方原创（复核者为独立子智能体） | 仓库内 |
| `README.md`、`SOURCE_AND_LICENSE.md`、`LICENSE` | 交付说明、来源授权、MIT | 交付方原创 | 仓库根 |

**独立性**：题目、初始项目、参考解、替代实现、verifier、负例、夹具、文档与截图均为本项目原创；未复制任何既有题目、第三方课程/题库、商用素材、真实项目源码或受限制数据。

## 2. 数据合规（全部虚构合成）

- **演示种子**：8 件工具（充电式电钻…高压清洗机）、6 条租借、姓名（王立/李禾/周岚/陈默/苏禾/顾青）、手机号 `13800001001`–`13800001006`、日期 2026-04-19 至 2026-05-07 —— 全部为**虚构合成**。
- **隐藏夹具**：`legacy_v1.db` 的 4 工具/7 租借与 `139000020xx` 手机号、`demo_v1.db` —— 全部为**虚构合成**。
- **隐藏用例**：手机号由 `verifier/tests/support.py` 的 `next_phone()` 生成（`139` 段、`secrets` 随机 8 位，避开演示/夹具/固定用例号）；姓名取 10 个虚构名；**每次运行随机**，不指向任何真实个人。
- **号段声明**：源码/文档中的 11 位手机号均落在 `138000010xx`、`139000020xx` 与 `139` 段随机（隐藏用例运行时生成，源码中不出现固定值）；`scripts/check_delivery.py` 与 `tests/test_delivery.py` 自动扫描固定号段，无越界；它们不是真实用户号码，也不可用于联系任何人。
- **不包含**：真实生产数据、真实姓名/手机号/地址/身份证、有效凭证/密钥/Token、真实订单/交易/支付信息、真实品牌/商标/图片/字体/音频/视频、任何无权对外交付的第三方内容。演示金额（分）与规则均为为本题虚构设计，不构成任何真实商业承诺。
- **无外链**：页面与源码不发起任何外部请求（无外部字体/脚本/图片/CDN；`verifier` 校验"零外部请求"；`tests/test_delivery.py` 扫描源码无 `http(s)://`）。
- **凭证**：仓库不含任何 API key/密码/私钥/证书；运行不需要任何账号（无登录/短信/支付/云服务）。

## 3. 第三方依赖与许可证

运行时/构建期依赖**不随仓再分发**（`node_modules` 不入库；由 `npm ci` 按 `package-lock.json` 从 npm 官方仓库安装；Playwright/Chromium 由验收机安装）。各依赖按其自身许可证使用：

| 组件 | 版本（锁定） | 许可证 | 用途 |
| --- | --- | --- | --- |
| SvelteKit（`@sveltejs/kit`） | 2.70.4 | MIT | 全栈框架（SSR/路由/构建） |
| Svelte | 5.63.0 | MIT | 组件编译/运行时 |
| Vite | 7.3.8 | MIT | 构建 |
| `@sveltejs/adapter-node` | 5.5.8 | MIT | 产出 `build/index.js` |
| `@sveltejs/vite-plugin-svelte` | 6.2.4 | MIT | Vite/Svelte 集成 |
| Node.js 内置 `node:sqlite` | Node 24 | Node.js（MIT） | 嵌入式 SQLite（无原生第三方模块） |
| Playwright（Python） | 1.66.1 | Apache-2.0 | 验收端浏览器自动化（仅评测机使用，不随仓分发） |
| Chromium（Playwright 构建） | 151.0.7922.34 | BSD-style 等多许可证 | 无头验收浏览器（不随仓分发） |
| pytest / httpx | 9.2.0 / 0.28.1 | MIT / BSD-3-Clause | 验收测试/HTTP 客户端（仅评测机使用） |

- 交付仓库内 **不含** 任何 vendored 第三方源码、字体、图片、图标或数据文件；`LICENSE` 为交付物原创部分的 MIT 许可。
- 若验收方在离线环境复跑：需预先具备 Node 24 + 已安装 npm 依赖（或本地 npm 镜像）与 Python/Playwright/Chromium；详见 `verifier/README.md`。

## 4. 授权范围（AI 训练 / 评测 / 改写加工）

- 本交付仓库内全部**原创内容**（题面、初始项目、参考解、替代实现、verifier、负例、夹具、演示与隐藏数据、文档、截图、证据）以 **MIT License**（见 `LICENSE`）发布，版权人：`ClawHunt #22510 delivery`。
- 在 MIT 条款下，明确允许并覆盖：**复制、修改、合并、发布、分发、再许可、商业/非商业使用**，以及用于 **AI 模型训练、微调、评测/基准测试、数据合成、改写加工、再分发**（非独占；保留版权与许可声明即可）。
- 证据（`evidence/`）与截图由本交付本机实跑产生，可随交付物一并使用/引用；截图仅含虚构演示数据与自绘界面。
- 题目可被购买方/验收方按保密或公开方式使用；公开时保留 `LICENSE` 与 `SOURCE_AND_LICENSE.md` 即可。

## 5. 溯源与复核

- **任务原文**：`evidence/problem-22510.json`（`GET /api/v1/problems/22510` 留档：标题含客户侧子项号 `#13497`、预算、5 条验收原文）。
- **实跑证据**：`evidence/{reference,alternate,starter,partial,hack,empty}.{txt,json}` + `evidence/matrix.md` + `evidence/env.txt`；每条 JSON 含 `at`（运行时刻）、`duration_seconds`、`expected_tests`、`collected`、`passed`、`failed`、`pytest_rc`、`pytest_tail`、`build`、`integrity_ok`、`lock_wait_seconds`；`evidence/tests.txt` 汇总参考解自检 22 passed、v1 既有 7 passed 与交付验收 8 passed。
- **哈希**：`evidence/SHA256SUMS.txt` 固定关键交付件（文本按 LF 归一化后 SHA-256）。
- **复核**：`docs/VERIFIER_REVIEW_round1.md` 为独立复核者（独立子智能体，非作者）的原始结论与探针记录；`docs/VERIFIER_REVIEW.md` 为作者逐条处置与复测；`evidence/verifier-retest.txt` 为修订后的重测记录（含合规变体复测、G6 黄金期望负例、并发锁与完整性检查实跑）。复核者与题目/参考解/verifier 作者为不同会话、不同上下文，且复核过程未修改 `verifier/`、`TASK.md`、`solution/`、`alternate/`、`task/`、`negative/`。
- **外部人工复核**：当前未由人类工程师署名；如客户/验收方要求外部工程师签署，可由第三方按 `TASK.md §6` 一步复跑（`python verifier/run_verifier.py --target solution --rebuild`）并签署，或由交付方另行安排；不改变已有实跑记录与结论。
- **修复/返工**：按 `README.md §7` 的修改边界与响应时限执行；证据可一键重跑。

## 6. 声明

交付方确认：本交付物**无真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容**；素材/代码来源可追溯；授权覆盖 AI 模型训练与评测并允许改写加工；开源/第三方依赖均附来源与许可证（或由官方渠道安装、不随仓分发）。如验收方发现任何疑点，可按 `evidence/SHA256SUMS.txt` 与 `verifier/data/make_fixtures.py` 逐项复核。
