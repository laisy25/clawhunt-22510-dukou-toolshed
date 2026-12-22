"""G1 v1 回归与既有测试保留：既有 7 项测试必须保留且通过；v1 契约（工具目录/租借/归还/错误信封/SSR）不回归。"""
from __future__ import annotations

import shutil

from support import (
    FIXTURES,
    assert_error,
    detail,
    make_body,
    next_phone,
    run_node_tests,
    tool_map,
)

TOOLS = [
    (1, "充电式电钻", "power", 1800, 12000, 4),
    (2, "角磨机", "power", 2200, 15000, 2),
    (3, "折叠人字梯", "home", 1500, 8000, 3),
    (4, "家用缝纫机", "home", 1200, 10000, 2),
    (5, "双人露营帐篷", "outdoor", 2500, 20000, 3),
    (6, "户外移动电源", "outdoor", 2000, 16000, 2),
    (7, "手推搬运车", "home", 1000, 5000, 2),
    (8, "高压清洗机", "home", 2800, 18000, 1),
]


def test_v1_existing_tests_are_kept_and_green(make_server, target_dir, tmp_path):
    """既有 v1 测试文件必须保留并可对候选复跑；同时用权威副本（防篡改/掏空）。"""
    srv = make_server()
    # ① 候选自己的 tests/v1.test.mjs 仍在，且能通过 BASE_URL 指向候选跑绿
    own_test = target_dir / "tests" / "v1.test.mjs"
    own_harness = target_dir / "tests" / "harness.mjs"
    assert own_test.exists(), f"候选删除了既有测试 {own_test}"
    assert own_harness.exists(), f"候选删除了测试启动器 {own_harness}"
    proc_own = run_node_tests(target_dir / "tests", srv.base)
    assert proc_own.returncode == 0, f"候选自有 v1 测试未通过：\n{proc_own.stdout[-2600:]}\n{proc_own.stderr[-1200:]}"
    assert "fail 0" in proc_own.stdout, f"候选自有 v1 测试存在失败：\n{proc_own.stdout[-2200:]}"

    # ② 权威副本（verifier 自带，独立于候选；防止改测试/加 conftest 规避）；用全新服务器避免被①的写入污染
    srv2 = make_server()
    canon = tmp_path / "canonical_v1"
    canon.mkdir()
    for name in ("v1.test.mjs", "harness.mjs"):
        shutil.copyfile(FIXTURES / "canonical_v1" / name, canon / name)
    proc = run_node_tests(canon, srv2.base)
    assert proc.returncode == 0, f"权威 v1 回归未通过：\n{proc.stdout[-2600:]}\n{proc.stderr[-1200:]}"
    assert "fail 0" in proc.stdout, f"权威 v1 回归存在失败：\n{proc.stdout[-2200:]}"


def test_v1_tools_catalog_contract(make_server):
    srv = make_server()
    res = srv.get("/api/tools")
    assert res.status == 200, f"GET /api/tools -> {res.status} {res.text[:200]}"
    tools = res.json["tools"]
    assert isinstance(tools, list) and len(tools) == 8, f"工具目录应为 8 件：{len(tools)}"
    for idx, (tid, name, category, daily, deposit, units) in enumerate(TOOLS):
        tool = tools[idx]
        assert tool["id"] == tid and tool["name"] == name, f"tool[{idx}] 顺序/名称不符：{tool}"
        assert tool["category"] == category and tool["daily_fee_cents"] == daily, f"tool[{idx}] 分类/日租金不符：{tool}"
        assert tool["deposit_cents"] == deposit and tool["total_units"] == units, f"tool[{idx}] 押金/单元数不符：{tool}"
        assert tool["active"] == 1, f"tool[{idx}] active 应为 1：{tool}"


def test_v1_seed_rental_snapshot_and_status_filter(make_server):
    srv = make_server()
    res = srv.get("/api/rentals")
    assert res.status == 200, f"GET /api/rentals -> {res.status}"
    rentals = res.json["rentals"]
    assert [r["id"] for r in rentals] == [6, 5, 4, 3, 2, 1], f"v1 列表应按 id 倒序：{[r['id'] for r in rentals]}"
    assert all(r["status"] in ("out", "returned") for r in rentals)
    out = srv.get("/api/rentals?status=out").json["rentals"]
    returned = srv.get("/api/rentals?status=returned").json["rentals"]
    assert [r["id"] for r in out] == [4, 3, 2, 1], f"out 过滤不符：{[r['id'] for r in out]}"
    assert [r["id"] for r in returned] == [6, 5], f"returned 过滤不符：{[r['id'] for r in returned]}"
    first = [r for r in rentals if r["id"] == 1][0]
    assert first == {
        "id": 1,
        "tool_id": 1,
        "borrower_name": "王立",
        "borrower_phone": "13800001001",
        "start_date": "2026-05-01",
        "end_date": "2026-05-04",
        "status": "out",
        "created_at": "2026-04-30T01:00:00.000Z",
    }, f"演示租借 #1 字段不符：{first}"


def test_v1_manual_rental_create_persists_to_ssr(make_server):
    srv = make_server()
    phone = next_phone()
    created = srv.post(
        "/api/rentals",
        {"tool_id": 7, "borrower_name": "测试甲", "borrower_phone": phone, "start_date": "2027-03-01", "end_date": "2027-03-03"},
    )
    assert created.status == 201, f"手工登记应 201：{created.status} {created.text[:300]}"
    rental = created.json["rental"]
    assert isinstance(rental["id"], int) and rental["id"] > 6, f"新租借 id 应大于 6：{rental}"
    assert rental["tool_id"] == 7 and rental["status"] == "out", f"新租借字段不符：{rental}"
    assert rental["borrower_name"] == "测试甲" and rental["borrower_phone"] == phone
    assert rental["start_date"] == "2027-03-01" and rental["end_date"] == "2027-03-03"
    assert isinstance(rental["created_at"], str) and len(rental["created_at"]) >= 20

    listed = srv.get("/api/rentals?status=out").json["rentals"]
    assert any(r["id"] == rental["id"] for r in listed), "新建租借未出现在 out 列表"

    html = srv.get("/").text
    assert "测试甲" in html, "首页 SSR 未渲染新建租借"
    assert html.count('data-testid="rental-row"') >= 7, "首页租借记录行数未随新建增加"
    assert html.count('data-testid="rental-row"') == 7, f"新建 1 条后应恰好 7 行：{html.count('data-testid=\"rental-row\"')}"


def test_v1_return_flow_and_state_errors(make_server):
    srv = make_server()
    phone = next_phone()
    created = srv.post(
        "/api/rentals",
        {"tool_id": 7, "borrower_name": "归还甲", "borrower_phone": phone, "start_date": "2027-04-01", "end_date": "2027-04-03"},
    )
    assert created.status == 201
    rid = created.json["rental"]["id"]

    returned = srv.post(f"/api/rentals/{rid}/return")
    assert returned.status == 200, f"归还应 200：{returned.status} {returned.text[:300]}"
    assert returned.json["rental"]["id"] == rid and returned.json["rental"]["status"] == "returned"

    assert all(r["id"] != rid for r in srv.get("/api/rentals?status=out").json["rentals"]), "已归还记录仍在 out 过滤中"
    assert any(r["id"] == rid for r in srv.get("/api/rentals?status=returned").json["rentals"]), "已归还记录未进入 returned 过滤"

    again = srv.post(f"/api/rentals/{rid}/return")
    assert_error(again, 409, "INVALID_STATE", "重复归还")
    missing = srv.post("/api/rentals/99999/return")
    assert_error(missing, 404, "NOT_FOUND", "未知租借归还")


def test_v1_validation_and_error_envelope(make_server):
    srv = make_server()
    phone = next_phone()
    base = {"tool_id": 7, "borrower_name": "校验甲", "borrower_phone": phone, "start_date": "2027-05-01", "end_date": "2027-05-03"}
    before = len(srv.get("/api/rentals").json["rentals"])

    bad_bodies = [
        {**base, "borrower_phone": None},
        {**base, "borrower_phone": "12345"},
        {**base, "borrower_phone": "12800009002"},
        {**base, "borrower_name": ""},
        {**base, "borrower_name": "   "},
        {**base, "start_date": "2027-02-30"},
        {**base, "start_date": "2027-05-04", "end_date": "2027-05-03"},
        {**base, "start_date": "2027-05-04", "end_date": "2027-05-04"},
        {**base, "tool_id": "abc"},
    ]
    for body in bad_bodies:
        assert_error(srv.post("/api/rentals", body), 400, "VALIDATION_ERROR", f"非法请求体 {body}")
    assert_error(srv.post("/api/rentals", {**base, "tool_id": 999}), 404, "NOT_FOUND", "未知工具")
    assert_error(srv.get("/api/rentals?status=lost"), 400, "VALIDATION_ERROR", "坏 status 过滤")

    malformed = srv.req("POST", "/api/rentals", body="{not json")
    assert_error(malformed, 400, "VALIDATION_ERROR", "非 JSON 请求体")
    array_body = srv.req("POST", "/api/rentals", body="[]")
    assert_error(array_body, 400, "VALIDATION_ERROR", "JSON 数组请求体")

    after = len(srv.get("/api/rentals").json["rentals"])
    assert after == before, f"非法请求不应写入记录：before={before} after={after}"

    html = srv.get("/").text
    assert 'data-testid="desk-console"' in html and 'data-testid="tool-ledger"' in html, "首页缺少台账结构"
    assert 'data-testid="manual-rental-form"' in html, "首页缺少 v1 手工登记表单"
    for tid, name, *_ in TOOLS:
        assert name in html, f"首页 SSR 缺少工具 {name}"
        assert f'data-testid="ledger-tool-{tid}"' in html, f"首页台账缺少工具行 ledger-tool-{tid}"
