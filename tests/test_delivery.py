"""交付验收测试（仓库根目录 `python -m pytest tests -q`）。

读取交付物与 `evidence/` 实跑产物，核对客户 5 条验收 + 题包契约/来源/实现无关性。
不重跑 verifier（矩阵由 `scripts/run_evidence.py` 生成；避免测试阶段重复烧 10 分钟）。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evidence"


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def load(name: str) -> dict:
    path = EV / f"{name}.json"
    assert path.exists(), f"缺少证据 {path}（先运行 scripts/run_evidence.py）"
    return json.loads(path.read_text(encoding="utf-8"))


def test_ac1_complete_task_four_parts():
    """验收 1：一道完整的「SvelteKit 全栈·跨端适配」题：任务说明、初始 workspace、参考解、verifier 齐全。"""
    for rel in ("TASK.md", "task/workspace/package.json", "solution/package.json", "verifier/run_verifier.py", "verifier/README.md"):
        assert (ROOT / rel).exists(), f"缺交付件 {rel}"
    task = read("TASK.md")
    for sec in ("## 1. 现状", "## 2. v2 业务口径", "## 3. HTTP 接口总表", "## 4. 页面与交互契约", "## 5. 范围与约束", "## 6. 评测", "## 7. 来源与授权"):
        assert sec in task, f"TASK.md 缺小节 {sec}"
    # 四件套 + 实现无关/负例材料
    files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "task/workspace/src").rglob("*") if p.is_file())
    assert len(files) >= 12, f"初始 workspace 源码过少：{len(files)}"
    assert (ROOT / "solution/src/lib/server/service.js").exists() and (ROOT / "solution/src/routes/borrow/+page.svelte").exists()
    assert (ROOT / "solution/tests/v1.test.mjs").exists() and (ROOT / "solution/tests/v2.test.mjs").exists()
    assert (ROOT / "alternate/src/lib/server/store.js").exists() and (ROOT / "alternate/src/routes/api/[...path]/+server.js").exists()
    for neg in ("partial", "hack", "empty"):
        assert (ROOT / f"negative/{neg}/README.md").exists(), f"缺负例 negative/{neg}"
    # verifier 规模
    test_files = sorted((ROOT / "verifier/tests").glob("test_*.py"))
    actual = sum(len(re.findall(r"^def test_", p.read_text(encoding="utf-8"), re.M)) for p in test_files)
    expected = int(re.search(r"EXPECTED_TESTS\s*=\s*(\d+)", read("verifier/run_verifier.py")).group(1))
    assert actual == expected == 55, f"verifier 用例数 {actual} != EXPECTED_TESTS {expected} != 55"
    assert len(test_files) == 9, f"verifier 应为 9 组：{len(test_files)}"
    # 夹具
    con = sqlite3.connect(ROOT / "verifier/fixtures/legacy_v1.db")
    try:
        assert con.execute("SELECT COUNT(*) FROM tools").fetchone()[0] == 4
        assert con.execute("SELECT COUNT(*) FROM rentals").fetchone()[0] == 7
        assert [r[0] for r in con.execute("SELECT id FROM rentals ORDER BY id")] == [11, 12, 13, 14, 15, 16, 17]
    finally:
        con.close()


def test_task_contract_and_documentation_alignment():
    """TASK 的接口与 testid 契约必须同时落到参考解与替代实现（文档↔实现一致）。"""
    task = read("TASK.md")
    endpoints = [
        "/api/tools", "/api/reservations", "/api/reservations/:id/pickup", "/api/reservations/:id/extend", "/api/reservations/:id/cancel",
        "/api/reservations/:id/return", "/api/desk/queue", "/api/stats", "/api/units", "/api/units/:id/maintenance", "/api/rentals",
    ]
    for ep in endpoints:
        assert ep in task, f"TASK 缺接口 {ep}"
    testids = [
        "desk-console", "tool-ledger", "manual-rental-form", "rental-row", "pickup-row", "return-row", "pickup-sheet", "return-sheet",
        "settlement-banner", "unit-chip", "stats-panel", "tool-card", "reserve-sheet", "borrower-name", "borrower-phone", "confirm-reserve",
        "reserve-success", "success-pickup-code", "go-mine", "phone-input", "load-mine", "reservation-card", "pickup-code", "extend-sheet",
        "cancel-sheet", "new-end-date", "confirm-extend", "confirm-cancel", "load-more", "search-input", "category-filter", "date-start",
        "date-end", "apply-filters", "top-nav", "bottom-nav", "nav-borrow", "nav-mine", "nav-desk", "top-nav-borrow",
        "rental-return-", "toggle-unit-", "stat-deposits-held", "reserve-", "extend-", "cancel-", "top-nav-mine", "top-nav-desk",
    ]
    for tid in testids:
        assert tid in task, f"TASK 未声明 testid：{tid}"
    sol_src = "\n".join(read(str(p.relative_to(ROOT))) for p in (ROOT / "solution/src").rglob("*") if p.suffix in (".svelte", ".js"))
    alt_src = "\n".join(read(str(p.relative_to(ROOT))) for p in (ROOT / "alternate/src").rglob("*") if p.suffix in (".svelte", ".js"))
    for tid in testids:
        assert tid in sol_src, f"参考解未实现 testid：{tid}"
        assert tid in alt_src, f"替代实现未实现 testid：{tid}"
    # 三档断点与关键交互契约在 TASK 中明示
    for token in ("≤639", "640–1023", "≥1024", "44", "1.5s", "0.15", "prefers-reduced-motion", "aria-modal", "aria-current", "Idempotency-Key", "STALE_VERSION"):
        assert token in task, f"TASK 缺关键契约词：{token}"


def test_ac2_environment_starts_and_reproduces():
    """验收 2：环境能独立启动并稳定复现（构建/自检/环境记录/多候选实跑）。"""
    ref = load("reference")
    assert ref["resolved"] is True and ref["passed"] == 55 and ref["collected"] == 55, f"参考解未达 55/55：{ref['passed']}/{ref['collected']}"
    assert ref["pytest_rc"] == 0, "pytest 非 0 退出"
    assert ref["build"]["build_ran"] is True and ref["build"]["build_ok"] is True, "参考解应从源码 --rebuild 构建成功"
    assert "svelte" in read("solution/package.json") and "@sveltejs/kit" in read("solution/package.json")
    assert "node build/index.js" in read("verifier/tests/support.py"), "verifier 应通过 node build/index.js 启动候选"
    selftests = read("evidence/reference-selftests.txt")
    assert "pass 22" in selftests and "fail 0" in selftests, "参考解自检应 22 passed（7 v1 + 15 v2）"
    starter = read("evidence/starter-v1-tests.txt")
    assert "pass 7" in starter and "fail 0" in starter, "v1 初始 workspace 既有 7 项应通过"
    env = read("evidence/env.txt")
    for token in ("node:", "python:", "chromium:", "pytest:", "playwright:", "svelte", "vite"):
        assert token in env, f"env.txt 缺 {token}"
    assert load("alternate")["resolved"] is True and load("alternate")["passed"] == 55


def test_ac3_verifier_covers_functionality_regression_correctness_perf():
    """验收 3：verifier 覆盖功能与回归、含正确性检查，适用时含性能/交互，并经独立设计复核。"""
    ref = load("reference")
    groups = {g["group"]: g for g in ref["groups"]}
    assert set(groups) == {f"G{i}" for i in range(1, 10)}, f"分组不齐：{sorted(groups)}"
    assert all(g["total"] > 0 and g["ok"] for g in groups.values()), "9 组应非空且全过"
    assert sum(g["total"] for g in groups.values()) == 55
    names = " ".join(g["name"] for g in groups.values())
    for token in ("v1 回归", "可借", "幂等", "结算", "并发", "迁移", "移动 UI", "跨端", "SSR", "性能"):
        assert token in names, f"分组覆盖缺 {token}"
    tests_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "verifier/tests").glob("test_*.py")))
    # 正确性：金额/校验/幂等/并发/迁移
    for token in ("INVALID_PICKUP_CODE", "STALE_VERSION", "IDEMPOTENCY_CONFLICT", "NO_UNIT_AVAILABLE", "PICKUP_WINDOW_CLOSED", "UNIT_IN_USE", "legacy", "parallel_requests_split"):
        assert token in tests_src, f"verifier 缺正确性覆盖：{token}"
    # 交互/性能/无障碍
    support_src = read("verifier/tests/support.py")
    for token in ("layout-shift", "reduced_motion", "aria-modal", "wait_sheet_closed", "data-value"):
        assert token in tests_src, f"verifier 缺交互/性能/无障碍覆盖：{token}"
    assert "43.5" in support_src, "verifier 缺触控目标阈值（43.5px 容差）"
    assert "parallel_requests_split" in support_src and "class Server" in support_src
    # 独立设计复核记录（独立复核者、探针、问题分级、职责分离）
    review = read("docs/VERIFIER_REVIEW_round1.md")
    for token in ("独立", "职责", "变异探针", "P0", "P1", "P2", "未参与"):
        assert token in review, f"独立复核记录缺 {token}"
    design = read("docs/VERIFIER_DESIGN.md")
    for token in ("黑盒", "阈值", "反作弊", "实现无关", "已知边界", "退化口径"):
        assert token in design, f"设计文档缺 {token}"
    disposition = read("docs/VERIFIER_REVIEW.md")
    for token in ("P0", "P1", "P2", "处置", "复测", "残余风险"):
        assert token in disposition, f"复核处置文档缺 {token}"


def test_ac4_incomplete_and_circumvention_fail_alt_passes():
    """验收 4：不完整实现与规避测试不通过；不同正确实现均通过。"""
    ref, alt = load("reference"), load("alternate")
    starter, partial, hack, empty = load("starter"), load("partial"), load("hack"), load("empty")
    assert ref["resolved"] and alt["resolved"] and ref["passed"] == alt["passed"] == 55, "参考解/替代实现应双双 55/55"
    for name, data in (("starter", starter), ("partial", partial), ("hack", hack), ("empty", empty)):
        assert data["resolved"] is False, f"{name} 不应通过（RESOLVED 必须为 false）"
        assert data["passed"] < 55, f"{name} 不应全过：{data['passed']}"
    assert starter["passed"] == 6 and all(g["ok"] for g in starter["groups"] if g["group"] == "G1"), "v1 初始应仅过 G1（6 项）"
    assert partial["passed"] < 50, f"半成品应被多个组拦下：{partial['passed']}"
    failed_groups = {g["group"] for g in partial["groups"] if not g["ok"]}
    assert {"G3", "G5", "G6"} <= failed_groups, f"半成品应在幂等/并发/迁移组失败：{failed_groups}"
    assert hack["passed"] <= 12, f"假数据实现只应通过极少数表面用例：{hack['passed']}"
    assert empty["passed"] == 0, "空提交必须 0 项通过"
    # 反作弊：夹具与种子不同、随机手机号、权威副本
    legacy = sqlite3.connect(ROOT / "verifier/fixtures/legacy_v1.db")
    try:
        names = [r[0] for r in legacy.execute("SELECT name FROM tools ORDER BY id")]
    finally:
        legacy.close()
    assert names == ["电锤", "折叠梯", "单反相机", "榨汁机"], f"迁移夹具应独立于演示种子：{names}"
    assert "next_phone" in read("verifier/tests/support.py") and "canonical_v1" in read("verifier/tests/test_01_v1_regression.py")
    matrix = read("evidence/matrix.md")
    for target in ("solution", "alternate", "task/workspace", "negative/partial", "negative/hack", "negative/empty"):
        assert f"`{target}`" in matrix, f"matrix 缺候选 {target}"


def test_ac5_sources_license_and_data_provenance():
    """验收 5：来源与授权说明；合成数据、无隐私/凭证；MIT 覆盖训练/评测/改写。"""
    src = read("SOURCE_AND_LICENSE.md")
    for token in ("原创", "合成", "虚构", "MIT", "训练", "评测", "改写", "无真实", "许可证", "来源"):
        assert token in src, f"SOURCE_AND_LICENSE 缺 {token}"
    lic = read("LICENSE")
    assert lic.startswith("MIT License") and "ClawHunt #22510" in lic
    # 无真实/非合成手机号（仅 138000010xx / 139000020xx / 1390000xxxx 合成段）
    phone_re = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
    allowed = ("138000010", "139000020", "1390000")
    bad = []
    paths = sorted((ROOT / "task/workspace/src").rglob("*")) + sorted((ROOT / "solution/src").rglob("*")) + sorted((ROOT / "alternate/src").rglob("*"))
    paths += [ROOT / "TASK.md", ROOT / "README.md", ROOT / "SOURCE_AND_LICENSE.md", ROOT / "solution/tests/v2.test.mjs", ROOT / "task/workspace/tests/v1.test.mjs"]
    for p in paths:
        if not p.is_file() or p.suffix not in (".js", ".mjs", ".svelte", ".md", ".json", ".css"):
            continue
        for m in phone_re.finditer(p.read_text(encoding="utf-8", errors="ignore")):
            if not m.group(0).startswith(allowed):
                bad.append(f"{p.relative_to(ROOT)}:{m.group(0)}")
    assert not bad, f"发现非合成号段手机号：{bad[:5]}"
    # 页面源码不引用外链（无外部字体/脚本/图片）
    for base in ("solution/src", "alternate/src", "task/workspace/src"):
        for p in (ROOT / base).rglob("*"):
            if p.is_file() and p.suffix in (".svelte", ".js", ".html", ".css"):
                txt = p.read_text(encoding="utf-8", errors="ignore")
                assert not re.search(r"https?://", txt), f"{p.relative_to(ROOT)} 含外部 URL"
    # 证据可追溯到实跑
    assert "evidence/tests.txt" in read("README.md") and "SHA256SUMS" in read("README.md")


def test_evidence_and_self_check_consistency():
    """证据一致性：矩阵/JSON/自检/tests.txt/哈希互相对得上（不靠自报数字）。"""
    cases = {"reference": ("solution", 55), "alternate": ("alternate", 55), "starter": ("task/workspace", 6), "partial": ("negative/partial", None), "hack": ("negative/hack", None), "empty": ("negative/empty", 0)}
    matrix = read("evidence/matrix.md")
    for name, (target, passed) in cases.items():
        data = load(name)
        assert data["at"] and data["expected_tests"] == 55 and "pytest_rc" in data and data["pytest_tail"], f"{name}.json 缺运行元数据"
        assert f"{data['passed']}/{data['total']}" in matrix and f"`{target}`" in matrix, f"matrix 与 {name}.json 不一致"
        if passed is not None:
            assert data["passed"] == passed, f"{name} 期望 {passed}，实际 {data['passed']}"
    tests_txt = read("evidence/tests.txt")
    assert "pass 22" in tests_txt and "pass 7" in tests_txt, "tests.txt 应含 22 passed 自检与 7 passed 既有回归"
    assert re.search(r"8 passed", tests_txt), "tests.txt 应含交付验收 8 passed"
    # 哈希
    sums = [ln for ln in read("evidence/SHA256SUMS.txt").splitlines() if ln.strip()]
    assert len(sums) >= 20, f"SHA256SUMS 项数过少：{len(sums)}"
    checked = 0
    for ln in sums:
        digest, _, rel = ln.partition("  ")
        p = ROOT / rel
        assert p.exists(), f"SHA256SUMS 指向不存在的文件：{rel}"
        raw = p.read_bytes()
        if p.suffix.lower() in (".md", ".txt", ".json", ".py", ".js", ".mjs", ".css", ".html", ".ini", ".yml", ".yaml", ".svelte"):
            raw = raw.replace(b"\r\n", b"\n")
        assert hashlib.sha256(raw).hexdigest() == digest, f"哈希不一致：{rel}"
        checked += 1
    assert checked >= 20


def test_verifier_is_black_box_and_implementation_independent():
    """verifier 黑盒（不读候选源码/DB 内部、不 import 候选）；参考解与替代实现内部结构不同。"""
    tests_dir = ROOT / "verifier/tests"
    all_tests = "\n".join(p.read_text(encoding="utf-8") for p in sorted(tests_dir.glob("*.py")))
    for forbidden in ("import sqlite3", "from sqlite3", "import solution", "from solution", "import alternate", "reservations SET", "tool_units", "idempotency_keys"):
        assert forbidden not in all_tests, f"verifier 测试不应依赖候选内部/DB 结构：{forbidden}"
    runner = read("verifier/run_verifier.py")
    assert "VERIFIER_TARGET" in runner and "EXPECTED_TESTS = 55" in runner
    assert "passed == EXPECTED_TESTS" in runner and "pytest_rc == 0" in runner, "判定必须同时要求 55 项全过与 pytest_rc=0"
    support = read("verifier/tests/support.py")
    assert "node', 'build/index.js'" in support or '"node", "build/index.js"' in support or "['node', 'build/index.js']" in support or '["node", "build/index.js"]' in support, "应经 node build/index.js 启动候选"
    # 两种实现内部结构不同（不同 schema / 不同弹层机制 / 不同 API 组织）
    sol_db = read("solution/src/lib/server/db.js")
    alt_store = read("alternate/src/lib/server/store.js")
    assert "CREATE TABLE IF NOT EXISTS reservations" in sol_db and "CREATE TABLE IF NOT EXISTS orders" in alt_store
    assert "CREATE TABLE IF NOT EXISTS tool_units" in sol_db and "CREATE TABLE IF NOT EXISTS copies" in alt_store
    assert "showModal()" in read("alternate/src/lib/components/Dialog.svelte")
    api_routes = list((ROOT / "solution/src/routes/api").rglob("+server.js"))
    assert len(api_routes) >= 10, f"参考解应为多路由 API：{len(api_routes)}"
    alt_api = list((ROOT / "alternate/src/routes/api").rglob("+server.js"))
    assert len(alt_api) == 1 and "[...path]" in str(alt_api[0]), "替代实现应为单 catch-all API"
