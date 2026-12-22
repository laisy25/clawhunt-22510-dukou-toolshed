#!/usr/bin/env python3
"""交付自检：结构 / 契约 / 证据一致性 / 来源与数据合规。写 evidence/delivery-check.txt；全过退出 0。"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evidence"
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


# 1) 文件齐全
key_files = [
    "TASK.md",
    "README.md",
    "SOURCE_AND_LICENSE.md",
    "LICENSE",
    "pytest.ini",
    "task/workspace/package.json",
    "task/workspace/src/lib/server/service.js",
    "task/workspace/tests/v1.test.mjs",
    "task/workspace/tests/harness.mjs",
    "solution/package.json",
    "solution/src/lib/server/service.js",
    "solution/src/lib/server/db.js",
    "solution/src/routes/+page.svelte",
    "solution/src/routes/borrow/+page.svelte",
    "solution/src/routes/mine/+page.svelte",
    "solution/tests/v1.test.mjs",
    "solution/tests/v2.test.mjs",
    "alternate/package.json",
    "alternate/src/lib/server/store.js",
    "alternate/src/routes/api/[...path]/+server.js",
    "alternate/src/lib/components/Dialog.svelte",
    "alternate/src/routes/+page.svelte",
    "alternate/src/routes/borrow/+page.svelte",
    "alternate/src/routes/mine/+page.svelte",
    "alternate/tests/v1.test.mjs",
    "negative/partial/README.md",
    "negative/hack/README.md",
    "negative/hack/server.mjs",
    "negative/empty/README.md",
    "verifier/run_verifier.py",
    "verifier/README.md",
    "verifier/tests/support.py",
    "verifier/tests/conftest.py",
    "verifier/fixtures/legacy_v1.db",
    "verifier/fixtures/demo_v1.db",
    "verifier/fixtures/canonical_v1/v1.test.mjs",
    "verifier/data/make_fixtures.py",
    "docs/VERIFIER_DESIGN.md",
    "docs/VERIFIER_REVIEW_round1.md",
    "docs/VERIFIER_REVIEW.md",
    "scripts/run_evidence.py",
    "scripts/check_delivery.py",
    "tests/test_delivery.py",
    "evidence/tests.txt",
    "evidence/matrix.md",
    "evidence/env.txt",
    "evidence/SHA256SUMS.txt",
]
missing = [f for f in key_files if not (ROOT / f).exists()]
check("交付文件齐全（47 个关键文件）", not missing, f"缺：{missing}" if missing else f"{len(key_files)} 个齐备")

# 2) TASK 七节 + 关键契约
task = read("TASK.md")
sections = ["## 1. 现状", "## 2. v2 业务口径", "## 3. HTTP 接口总表", "## 4. 页面与交互契约", "## 5. 范围与约束", "## 6. 评测", "## 7. 来源与授权"]
miss_sec = [s for s in sections if s not in task]
check("TASK.md 七节齐全", not miss_sec, f"缺：{miss_sec}" if miss_sec else "§1–§7 齐备")
endpoints = [
    "/api/tools", "/api/reservations", "/api/reservations/:id/pickup", "/api/reservations/:id/extend", "/api/reservations/:id/cancel",
    "/api/reservations/:id/return", "/api/desk/queue", "/api/stats", "/api/units", "/api/units/:id/maintenance", "/api/rentals",
]
miss_ep = [e for e in endpoints if e.rstrip("/") not in task]
check("TASK 覆盖全部接口", not miss_ep, f"缺：{miss_ep}" if miss_ep else f"{len(endpoints)} 个端点")
testids = [
    "desk-console", "tool-ledger", "manual-rental-form", "rental-row", "rental-return-", "pickup-row", "return-row", "pickup-sheet", "return-sheet",
    "settlement-banner", "unit-chip", "toggle-unit-", "stats-panel", "stat-deposits-held", "tool-card", "reserve-sheet", "reserve-", "borrower-name",
    "borrower-phone", "confirm-reserve", "reserve-success", "success-pickup-code", "go-mine", "phone-input", "load-mine", "reservation-card",
    "pickup-code", "extend-", "cancel-", "extend-sheet", "cancel-sheet", "new-end-date", "confirm-extend", "confirm-cancel", "load-more",
    "search-input", "category-filter", "date-start", "date-end", "apply-filters", "top-nav", "bottom-nav", "top-nav-borrow", "nav-borrow",
    "top-nav-mine", "top-nav-desk", "nav-mine", "nav-desk",
]
miss_tid = [t for t in testids if t not in task]
check("TASK 声明全部 data-testid 契约", not miss_tid, f"缺：{miss_tid}" if miss_tid else f"{len(testids)} 个")

# 3) canonical v1 测试 == task/workspace/tests（防漂移）
same = True
for name in ("v1.test.mjs", "harness.mjs"):
    a = (ROOT / "task/workspace/tests" / name).read_bytes().replace(b"\r\n", b"\n")
    b = (ROOT / "verifier/fixtures/canonical_v1" / name).read_bytes().replace(b"\r\n", b"\n")
    same = same and a == b
check("authoritative v1 tests == task/workspace/tests", same, "canonical_v1 与 workspace 逐字节一致" if same else "副本不一致，请重跑 make_fixtures.py")

# 4) 夹具内容
def fixture_shape(rel: str):
    con = sqlite3.connect(ROOT / rel)
    try:
        tools = con.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
        rentals = con.execute("SELECT COUNT(*) FROM rentals").fetchone()[0]
        ids = [r[0] for r in con.execute("SELECT id FROM rentals ORDER BY id").fetchall()]
    finally:
        con.close()
    return tools, rentals, ids


try:
    lt, lr, lids = fixture_shape("verifier/fixtures/legacy_v1.db")
    dt, dr, dids = fixture_shape("verifier/fixtures/demo_v1.db")
    check(
        "夹具：legacy（独立存量）/demo（演示快照）",
        (lt, lr, lids) == (4, 7, [11, 12, 13, 14, 15, 16, 17]) and (dt, dr, dids) == (8, 6, [1, 2, 3, 4, 5, 6]),
        f"legacy={lt}工具/{lr}租借 ids={lids}；demo={dt}工具/{dr}租借 ids={dids}",
    )
except Exception as exc:  # noqa: BLE001
    check("夹具：legacy（独立存量）/demo（演示快照）", False, f"读取失败：{exc}")

# 5) verifier 用例数与 EXPECTED_TESTS
test_files = sorted((ROOT / "verifier/tests").glob("test_*.py"))
actual_tests = sum(len(re.findall(r"^def test_", p.read_text(encoding="utf-8"), re.M)) for p in test_files)
runner = read("verifier/run_verifier.py")
m = re.search(r"EXPECTED_TESTS\s*=\s*(\d+)", runner)
expected = int(m.group(1)) if m else -1
check("verifier 55 项 == EXPECTED_TESTS", actual_tests == expected == 55, f"实际 {actual_tests} 项 / EXPECTED_TESTS={expected}")

# 6) 证据矩阵
CASES = ["reference", "alternate", "starter", "partial", "hack", "empty"]
jsons = {}
for name in CASES:
    p = EV / f"{name}.json"
    if p.exists():
        jsons[name] = json.loads(p.read_text(encoding="utf-8"))
    else:
        jsons[name] = None
missing_ev = [n for n, d in jsons.items() if d is None]
check("6 个候选的 evidence/*.json 齐全", not missing_ev, f"缺：{missing_ev}" if missing_ev else "reference/alternate/starter/partial/hack/empty")
if not missing_ev:
    ref, alt = jsons["reference"], jsons["alternate"]
    neg_ok = all(
        jsons[n]["resolved"] is False and jsons[n]["passed"] < 55 for n in ("starter", "partial", "hack", "empty")
    )
    check(
        "参考解/替代实现 55/55 通过",
        ref["resolved"] is True and ref["passed"] == 55 and ref["collected"] == 55 and ref["pytest_rc"] == 0
        and alt["resolved"] is True and alt["passed"] == 55 and alt["collected"] == 55 and alt["pytest_rc"] == 0,
        f"reference {ref['passed']}/{ref['expected_tests']}；alternate {alt['passed']}/{alt['expected_tests']}",
    )
    check(
        "负例与 v1 初始均不通过（不完整/规避被拦）",
        neg_ok,
        "；".join(f"{n} {jsons[n]['passed']}/{jsons[n]['expected_tests']} resolved={jsons[n]['resolved']}" for n in ("starter", "partial", "hack", "empty")),
    )
    check("空提交 0/55", jsons["empty"]["passed"] == 0, f"empty passed={jsons['empty']['passed']}")
    check("9 组结构完整", len(ref["groups"]) == 9 and all(g["total"] > 0 for g in ref["groups"]), f"{[g['group'] + ':' + str(g['total']) for g in ref['groups']]}")
    check("证据含运行时刻/退出码/pytest 末行", all(jsons[n].get("at") and "pytest_rc" in jsons[n] and jsons[n].get("pytest_tail") for n in CASES), "at/pytest_rc/pytest_tail 齐备")

# 7) 自检与 tests.txt
selftest_ok = False
starter_ok = False
if (EV / "reference-selftests.txt").exists():
    txt = read("evidence/reference-selftests.txt")
    selftest_ok = "pass 22" in txt and "fail 0" in txt
if (EV / "starter-v1-tests.txt").exists():
    starter_ok = "pass 7" in read("evidence/starter-v1-tests.txt")
check("参考解自检 22 passed（7 v1 + 15 v2）", selftest_ok)
check("v1 初始 workspace 既有 7 项通过", starter_ok)
tests_txt = read("evidence/tests.txt")
check(
    "evidence/tests.txt 汇总自检/既有回归/交付验收",
    "pass 22" in tests_txt and "pass 7" in tests_txt and "passed" in tests_txt and "交付验收测试" in tests_txt,
    f"{len(tests_txt)} 字符",
)

# 8) matrix.md 与 json 一致
matrix = read("evidence/matrix.md")
row_ok = True
for name, target in (("reference", "solution"), ("alternate", "alternate"), ("starter", "task/workspace"), ("partial", "negative/partial"), ("hack", "negative/hack"), ("empty", "negative/empty")):
    if name not in jsons or jsons[name] is None:
        row_ok = False
        continue
    row = f"`{target}`"
    needle = f"{jsons[name]['passed']}/{jsons[name]['total']}"
    if row not in matrix or needle not in matrix:
        row_ok = False
check("matrix.md 与 6 份 JSON 数字一致", row_ok)

# 9) 来源/合规：合成手机号扫描（只允许 138000010xx / 139000020xx / 1390000xxxx 生成段）
phone_re = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
allowed_prefixes = ("138000010", "139000020", "1390000")
scan_paths: list[Path] = []
for pat in ("TASK.md", "README.md", "SOURCE_AND_LICENSE.md", "docs/*.md", "tests/*.py", "scripts/*.py"):
    scan_paths += sorted(ROOT.glob(pat))
for base in ("solution/src", "solution/tests", "alternate/src", "alternate/tests", "task/workspace/src", "task/workspace/tests", "verifier/tests", "verifier/data", "negative/hack"):
    scan_paths += [p for p in (ROOT / base).rglob("*") if p.is_file() and p.suffix in (".js", ".mjs", ".svelte", ".py", ".md", ".json", ".css", ".html")]
violations = []
for p in scan_paths:
    if "node_modules" in p.parts or "build" in p.parts:
        continue
    txt = p.read_text(encoding="utf-8", errors="ignore")
    for m in phone_re.finditer(txt):
        num = m.group(0)
        if not num.startswith(allowed_prefixes):
            violations.append(f"{p.relative_to(ROOT)}: {num}")
check("数据合规：无真实/非合成手机号（仅合成号段）", not violations, f"越界：{violations[:6]}" if violations else f"扫描 {len(scan_paths)} 文件，0 越界")

# 10) 无空洞占位
vague = ["TODO", "TBD", "待补充", "占位", "placeholder", "lorem ipsum"]
vague_hits = []
for rel in ("TASK.md", "README.md", "SOURCE_AND_LICENSE.md", "docs/VERIFIER_DESIGN.md", "docs/VERIFIER_REVIEW.md", "docs/VERIFIER_REVIEW_round1.md"):
    if not (ROOT / rel).exists():
        vague_hits.append(f"{rel}: missing")
        continue
    txt = read(rel)
    for word in vague:
        if word in txt:
            vague_hits.append(f"{rel}: {word}")
check("交付文档无空洞占位词", not vague_hits, f"命中：{vague_hits}" if vague_hits else "无")

# 11) 去重/实现无关：参考解与替代实现使用不同 schema / 弹层机制
sol_db = read("solution/src/lib/server/db.js")
sol_service = read("solution/src/lib/server/service.js")
alt_store = read("alternate/src/lib/server/store.js")
alt_dialog = read("alternate/src/lib/components/Dialog.svelte")
indep = (
    "CREATE TABLE IF NOT EXISTS reservations" in sol_db
    and "CREATE TABLE IF NOT EXISTS orders" in alt_store
    and "CREATE TABLE IF NOT EXISTS copies" in alt_store
    and "showModal()" in alt_dialog
    and "role=\"dialog\"" in alt_dialog
    and "role=\"dialog\"" in read("solution/src/lib/components/Sheet.svelte")
)
check("实现无关：参考解/替代实现 schema 与弹层机制不同", indep, "reservations/tool_units vs orders/copies；自绘 Sheet vs 原生 dialog")
alt_pkg = read("alternate/package.json")
alt_ok = '"@sveltejs/kit"' in alt_pkg and "dukou-toolshed-v2-alt" in alt_pkg
check("替代实现为独立 SvelteKit 项目", alt_ok)

# 12) 证据哈希校验
hash_ok = True
hash_note = ""
sums_path = EV / "SHA256SUMS.txt"
if sums_path.exists():
    lines = [ln for ln in read("evidence/SHA256SUMS.txt").splitlines() if ln.strip()]
    checked = 0
    bad = []
    for ln in lines:
        digest, _, rel = ln.partition("  ")
        p = ROOT / rel
        if not p.exists():
            bad.append(rel)
            continue
        data = p.read_bytes()
        if p.suffix.lower() in (".md", ".txt", ".json", ".py", ".js", ".mjs", ".css", ".html", ".ini", ".yml", ".yaml", ".svelte"):
            data = data.replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != digest:
            bad.append(rel)
        checked += 1
    hash_ok = not bad and checked >= 20
    hash_note = f"校验 {checked} 项；不一致：{bad[:5]}" if bad else f"校验 {checked} 项全部一致"
else:
    hash_ok = False
    hash_note = "缺 SHA256SUMS.txt"
check("evidence/SHA256SUMS.txt 可校验", hash_ok, hash_note)

# 13) 报告数字一致：README 55/55 与 matrix
readme = read("README.md")
check("README 载明参考解/替代实现 55/55 与矩阵", ("55/55" in readme) and ("matrix.md" in readme) and ("独立" in readme), "README 含 55/55、matrix、独立复核")

# 输出
lines = ["渡口工具站 v2 · 交付自检（evidence/delivery-check.txt）", "=" * 66]
fails = 0
for name, ok, detail in RESULTS:
    tag = "PASS" if ok else "FAIL"
    if not ok:
        fails += 1
    lines.append(f"[{tag}] {name}" + (f" —— {detail}" if detail else ""))
lines += ["", f"总计：{len(RESULTS)} 项，通过 {len(RESULTS) - fails}，失败 {fails}"]
text = "\n".join(lines) + "\n"
(EV / "delivery-check.txt").write_text(text, encoding="utf-8")
print(text)
sys.exit(0 if fails == 0 else 1)
