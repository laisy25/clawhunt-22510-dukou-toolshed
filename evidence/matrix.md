# 证据矩阵（verifier 实跑）

> 每行来自一次真实 `verifier/run_verifier.py` 运行：`evidence/<name>.json` 含 `at`（运行时刻）、`duration_seconds`、`expected_tests`、`collected`、`passed`、`failed`、`pytest_rc`、`pytest_tail`（原始 pytest 输出含 passed 汇总）、`build`；`evidence/<name>.txt` 为同一运行的完整日志；`evidence/<name>.console.txt` 为 runner 控制台输出。

| 候选 | 功能通过 | score | RESOLVED | 失败组 | 耗时 | 运行时间(at) / exit / pytest 末行 | 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `solution`（参考解（v2 全量）） | 55/55 | 100.0 | **true** | — | 72.0s | 2026-12-22T15:31:06+0800 / rc=0 / `55 passed in 61.30s (0:01:01)` | `evidence/reference.json` |
| `alternate`（独立替代实现（不同 schema / 单路由 / 原生 dialog）） | 55/55 | 100.0 | **true** | — | 69.9s | 2026-12-22T15:32:18+0800 / rc=0 / `55 passed in 60.14s (0:01:00)` | `evidence/alternate.json` |
| `task/workspace`（初始 workspace（v1，仅桌面端）） | 6/55 | 10.9 | **false** | G2, G3, G4, G5, G6, G7, G8, G9 | 177.9s | 2026-12-22T15:33:28+0800 / rc=1 / `49 failed, 6 passed in 168.28s (0:02:48)` | `evidence/starter.json` |
| `negative/partial`（半成品（缺迁移/幂等/版本/响应式）） | 40/55 | 72.7 | **false** | G3, G4, G5, G6, G8 | 67.4s | 2026-12-22T15:36:26+0800 / rc=1 / `15 failed, 40 passed in 56.01s` | `evidence/partial.json` |
| `negative/hack`（硬编码假数据 + 假 UI（规避对照）） | 5/55 | 9.1 | **false** | G1, G2, G3, G4, G5, G6, G7, G8, G9 | 143.5s | 2026-12-22T15:37:34+0800 / rc=1 / `50 failed, 5 passed in 141.09s (0:02:21)` | `evidence/hack.json` |
| `negative/empty`（空提交（无应用）） | 0/55 | 0.0 | **false** | G1, G2, G3, G4, G5, G6, G7, G8, G9 | 2.8s | 2026-12-22T15:39:58+0800 / rc=1 / `55 errors in 1.03s` | `evidence/empty.json` |
