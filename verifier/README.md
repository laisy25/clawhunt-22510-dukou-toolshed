# verifier —— 渡口工具站 v2 独立黑盒评测器

> 9 组 55 项隐藏用例；只经 `npm run build` + `node build/index.js` 启动候选，再经 HTTP + Chromium（Playwright 无头）访问；**不 import 候选、不读候选源码**。
> 设计/阈值/反作弊/边界见 [`../docs/VERIFIER_DESIGN.md`](../docs/VERIFIER_DESIGN.md)；独立复核与处置见 [`../docs/VERIFIER_REVIEW_round1.md`](../docs/VERIFIER_REVIEW_round1.md) 与 [`../docs/VERIFIER_REVIEW.md`](../docs/VERIFIER_REVIEW.md)。

## 最短验收（在交付仓库根目录）

```bash
# 参考解应 55/55、score 100、RESOLVED: true（约 70–110 秒；机器并行重负载时更久）
python verifier/run_verifier.py --target solution --rebuild --out evidence/reference.txt --json evidence/reference.json --screenshots evidence/screenshots

# 独立替代实现应 55/55；v1 初始只过 G1；负例均 RESOLVED: false（退出码 1）
python verifier/run_verifier.py --target alternate --rebuild --out evidence/alternate.txt --json evidence/alternate.json --screenshots evidence/screenshots-alternate
python verifier/run_verifier.py --target task/workspace --rebuild --out evidence/starter.txt --json evidence/starter.json
python verifier/run_verifier.py --target negative/partial --rebuild --out evidence/partial.txt --json evidence/partial.json
python verifier/run_verifier.py --target negative/hack --rebuild --out evidence/hack.txt --json evidence/hack.json
python verifier/run_verifier.py --target negative/empty --rebuild --out evidence/empty.txt --json evidence/empty.json
```

参数：`--target <候选目录>`（含 `package.json`；可构建或已含 `build/index.js`）、`--out <日志>`、`--json <结构化结果>`、`--screenshots <截图目录>`、`--label <标签>`、`--timeout <秒>`、`--rebuild`（强制 `npm run build`）、`--no-build`。
退出码：`0` = `RESOLVED: true`，`1` = 未通过。

**串行与完整性**：同一仓库内 `run_verifier.py` 用 `.verifier.lock` 串行化「构建+测试」（并发 `--rebuild` 会互相替换 `build/`；等待最多 15 分钟）；pytest 使用夹具临时快照（`VERIFIER_FIXTURES`）并在测试前后核对 verifier 源/夹具/canonical 的 SHA-256——测试期间被改写则 `integrity_ok=false`、`RESOLVED:false`。**请勿并行运行两个 verifier/证据脚本**（`scripts/run_evidence.py` 本身顺序执行）。
**本机实跑环境（记录于 `evidence/env.txt`）**：Windows 11 / Node.js 24.14.0 / npm 11.9.0 / Python 3.14.0 / pytest 9.2.0 / Playwright 1.66.1 / Chromium **151.0.7922.34**。候选依赖：SvelteKit 2.70.4、Svelte 5.63.0、Vite 7.3.8、`@sveltejs/adapter-node` 5.5.8（`package-lock.json` 锁定；`npm ci` 一次，仅需 npm registry）。Chromium 可用 `python -m playwright install chromium` 安装；**无浏览器时 G7–G9 失败 → `RESOLVED: false`，不跳过、不默认通过**；缺 Node/构建失败同理（全部用例失败）。
**一步判定**：`python verifier/run_verifier.py --target solution` → 期望 `passed 55/55`、`RESOLVED: true`、退出码 `0`（完整日志落盘 `evidence/reference.txt`；`--json` 含 `at`/`pytest_rc`/`pytest_tail`）。

## 判定

- `EXPECTED_TESTS = 55`；**实际收集 == 55、passed == 55、`pytest_rc == 0`、9 组非空且全过、`integrity_ok == true`** 才 `RESOLVED: true`；不设分数阈值（`score` 仅信息）。
- 分组即 Blocking B1–B9（见 `docs/VERIFIER_DESIGN.md §2`）；`--json` 含 `groups`、`blocking`、`expected_tests`、`total`、`collected`、`passed`、`failed`、`skipped`、`duration_seconds`、`pytest_rc`、`pytest_tail`、`build`、`integrity_ok`、`integrity_tampered`、`lock_wait_seconds`。

## 组成

```
run_verifier.py             入口：构建候选（npm ci/build）→ pytest（-p no:cacheprovider）→ JUnit → 分组/判定/报告
tests/conftest.py           target/build 校验、Server 工厂（独立 DB/端口/时钟/日志）、Chromium 会话、Page 工厂
tests/support.py            Server/Res、随机手机号/姓名、HTTP 并发助手、Node 测试运行器、Playwright 几何/触控/CLS 助手、sheet 关闭判定
tests/test_01..09_*.py      55 项隐藏用例（G1 回归、G2 可借、G3 预订规则/幂等/分页、G4 生命周期/结算、G5 并发/多进程/重启、
                            G6 迁移、G7 居民端移动 UI、G8 柜台/跨端/触控/URL/库存、G9 SSR/无障碍/性能/取件码防泄露）
fixtures/legacy_v1.db       独立 v1 存量库夹具（4 工具 / 7 租借；id 11–17；与演示种子不同；make_fixtures.py 可重建）
fixtures/demo_v1.db         v1 演示库（8 工具 / 6 租借），用于"全新库种子 == v1 演示库迁移"一致性
fixtures/canonical_v1/      v1 既有测试权威副本（防候选掏空/改测试；与 task/workspace/tests 逐字节一致）
data/make_fixtures.py       夹具生成脚本（确定性；同时同步 canonical_v1）
```

## 稳定性约定

- 每个用例独立临时 DB + 独立端口（避开 55398–55497 保留段）；`TOOLSHED_NOW` 固定注入 `2026-05-02T10:00:00+08:00`，需跨日的用例用 `srv.restart(now=...)` 换时钟（同 DB）。
- 两个服务进程共享同一 DB 的用例（G5）用独立 `db_path`，顺序启动 A、B 后并发请求。
- 无外网：`httpx(trust_env=False)`、Chromium `--no-proxy-server`；不依赖 Docker/云/外部数据库。
- 所有子进程隐藏窗口（Windows `CREATE_NEW_PROCESS_GROUP|CREATE_NO_WINDOW` + `STARTUPINFO.SW_HIDE`）；Node 子进程 `windowsHide: true`。
- 建议**不要与其它重型任务并行运行**（交互时延/CLS 阈值与 CPU 负载相关；本机参考解单跑约 70–110s，并行时可达 2–3 倍）。
- 仅 Chromium/本机回环；不覆盖 Firefox/WebKit/真机/弱网；不逐像素比视觉。详见 `docs/VERIFIER_DESIGN.md §9`。

## 许可

与交付仓库一致：MIT（见仓库根 `LICENSE` 与 `SOURCE_AND_LICENSE.md`）。
