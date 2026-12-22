"""G3 预订规则、校验、幂等键、游标分页与 v1 兼容层。"""
from __future__ import annotations

from support import assert_error, detail, make_body, next_phone, tool_map


def test_create_reservation_snapshot_and_fee_fields(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    body = make_body(7, "2026-06-10", "2026-06-13", phone=phone, name="林小满")
    res = srv.post("/api/reservations", body)
    assert res.status == 201, f"创建应 201：{res.status} {res.text[:300]}"
    r = detail(res)
    assert r["tool_id"] == 7 and r["tool_name"] == "手推搬运车", f"工具字段不符：{r}"
    assert r["borrower_name"] == "林小满" and r["borrower_phone"] == phone and r["status"] == "reserved"
    assert r["start_date"] == "2026-06-10" and r["end_date"] == "2026-06-13"
    assert r["daily_fee_cents"] == 1000 and r["deposit_cents"] == 5000, "费率/押金快照不符"
    assert r["rent_fee_cents"] == 3000, f"租金应为 3×1000=3000：{r['rent_fee_cents']}"
    for field in ("late_fee_cents", "damage_fee_cents", "refund_cents", "balance_due_cents"):
        assert r[field] == 0, f"新建预订 {field} 应为 0：{r[field]}"
    assert r["version"] == 1, f"新建 version 应为 1：{r['version']}"
    assert isinstance(r["pickup_code"], str) and len(r["pickup_code"]) == 6 and r["pickup_code"].isdigit(), f"取件码应为 6 位数字：{r['pickup_code']}"
    assert r["unit_code"].startswith("T7-"), f"单元应属于工具 7：{r['unit_code']}"
    assert r["picked_up_on"] is None and r["returned_on"] is None
    assert isinstance(r["created_at"], str) and r["created_at"].startswith("2026-05-02T"), f"created_at 应由业务时钟生成：{r['created_at']}"

    got = srv.get(f"/api/reservations/{r['id']}")
    assert got.status == 200 and detail(got) == r, "GET 详情应与创建返回一致"
    listed = srv.get(f"/api/reservations?phone={phone}")
    assert listed.status == 200 and [x["id"] for x in listed.json["reservations"]] == [r["id"]]


def test_create_validation_matrix(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    base = make_body(7, "2026-06-10", "2026-06-12", phone=phone)
    before = len(srv.get(f"/api/reservations?phone={phone}").json["reservations"])

    bad_cases = [
        {k: v for k, v in base.items() if k != "tool_id"},
        {**base, "tool_id": 0},
        {**base, "tool_id": -3},
        {**base, "tool_id": "7"},
        {**base, "tool_id": 1.5},
        {k: v for k, v in base.items() if k != "borrower_name"},
        {**base, "borrower_name": ""},
        {**base, "borrower_name": "   "},
        {**base, "borrower_name": "一" * 21},
        {**base, "borrower_phone": ""},
        {**base, "borrower_phone": "12345"},
        {**base, "borrower_phone": "12800000000"},
        {**base, "borrower_phone": "1380000000a"},
        {**base, "borrower_phone": 13800001001},
        {**base, "start_date": "2026-02-30"},
        {**base, "start_date": "2026-13-01"},
        {**base, "start_date": "26-06-10"},
        {**base, "end_date": "2026-06-10"},
        {**base, "end_date": "2026-06-09"},
    ]
    for body in bad_cases:
        assert_error(srv.post("/api/reservations", body), 400, "VALIDATION_ERROR", f"非法请求体：{body}")

    assert_error(srv.post("/api/reservations", {**base, "tool_id": 999}), 404, "NOT_FOUND", "不存在的工具")
    malformed = srv.req("POST", "/api/reservations", body="{oops")
    assert_error(malformed, 400, "VALIDATION_ERROR", "坏 JSON")
    array_body = srv.req("POST", "/api/reservations", body="[]")
    assert_error(array_body, 400, "VALIDATION_ERROR", "数组请求体")

    after = len(srv.get(f"/api/reservations?phone={phone}").json["reservations"])
    assert after == before, f"校验失败不得落库：{before} -> {after}"


def test_create_clock_window_and_max_days(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    cases = [
        ("2026-05-01", "2026-05-03", 400, "开始日早于今天"),
        ("2026-06-20", "2026-07-05", 400, "15 天超过上限"),
        ("2026-07-02", "2026-07-04", 400, "开始日晚于今天+60"),
    ]
    for start, end, status, label in cases:
        assert_error(srv.post("/api/reservations", make_body(7, start, end)), status, "VALIDATION_ERROR", label)

    ok_cases = [
        ("2026-05-02", "2026-05-03", "今天起借 1 天"),
        ("2026-06-01", "2026-06-15", "14 天整"),
        ("2026-07-01", "2026-07-02", "今天+60 边界"),
    ]
    for start, end, label in ok_cases:
        res = srv.post("/api/reservations", make_body(7, start, end))
        assert res.status == 201, f"{label} 应 201：{res.status} {res.text[:300]}"


def test_single_unit_no_oversell_and_adjacent_ok(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    p1, p2, p3, p4, p5 = (next_phone() for _ in range(5))
    first = srv.post("/api/reservations", make_body(8, "2026-06-10", "2026-06-13", phone=p1))
    assert first.status == 201, f"首单应成功：{first.status} {first.text[:300]}"
    unit = detail(first)["unit_code"]
    assert unit == "T8-1", f"单单元工具应使用 T8-1：{unit}"

    overlap = srv.post("/api/reservations", make_body(8, "2026-06-11", "2026-06-12", phone=p2))
    assert_error(overlap, 409, "NO_UNIT_AVAILABLE", "重叠区间")
    cover = srv.post("/api/reservations", make_body(8, "2026-06-09", "2026-06-14", phone=p3))
    assert_error(cover, 409, "NO_UNIT_AVAILABLE", "覆盖区间")
    assert len(srv.get(f"/api/reservations?phone={p2}").json["reservations"]) == 0
    assert len(srv.get(f"/api/reservations?phone={p3}").json["reservations"]) == 0

    before = srv.post("/api/reservations", make_body(8, "2026-06-09", "2026-06-10", phone=p4))
    after = srv.post("/api/reservations", make_body(8, "2026-06-13", "2026-06-14", phone=p5))
    assert before.status == 201 and after.status == 201, f"前后相邻应成功：{before.status}/{after.status}"
    assert detail(before)["unit_code"] == detail(after)["unit_code"] == unit, "相邻窗口应复用同一单元"


def test_idempotency_replay_conflict_and_scope(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    body = make_body(7, "2026-06-10", "2026-06-12", phone=phone, name="幂等甲")
    headers = {"Idempotency-Key": "k-replay-001"}

    first = srv.post("/api/reservations", body, headers=headers)
    assert first.status == 201, f"首次带幂等键创建应 201：{first.status} {first.text[:300]}"
    rid = detail(first)["id"]

    replay = srv.post("/api/reservations", body, headers=headers)
    assert replay.status == 200, f"同键同体重放应 200：{replay.status} {replay.text[:300]}"
    assert detail(replay)["id"] == rid, "重放必须返回同一预订"
    assert len(srv.get(f"/api/reservations?phone={phone}").json["reservations"]) == 1, "重放不得重复落库"

    conflict = srv.post("/api/reservations", {**body, "borrower_name": "幂等乙"}, headers=headers)
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT", "同键不同体")
    conflict2 = srv.post("/api/reservations", {**body, "end_date": "2026-06-13"}, headers=headers)
    assert_error(conflict2, 409, "IDEMPOTENCY_CONFLICT", "同键不同日期")

    new_key = srv.post("/api/reservations", {**body, "start_date": "2026-06-20", "end_date": "2026-06-22"}, headers={"Idempotency-Key": "k-replay-002"})
    assert new_key.status == 201 and detail(new_key)["id"] != rid, "不同键应创建新预订"
    no_key = srv.post("/api/reservations", {**body, "start_date": "2026-06-25", "end_date": "2026-06-27"})
    assert no_key.status == 201 and detail(no_key)["id"] not in (rid, detail(new_key)["id"]), "无键应创建新预订"
    assert len(srv.get(f"/api/reservations?phone={phone}").json["reservations"]) == 3

    # 128 字符边界：合法，可重放
    long_key = "k" * 128
    boundary_body = make_body(7, "2026-06-29", "2026-06-30", phone=next_phone())
    boundary = srv.post("/api/reservations", boundary_body, headers={"Idempotency-Key": long_key})
    assert boundary.status == 201, f"128 字符 Idempotency-Key 应合法：{boundary.status} {boundary.text[:200]}"
    boundary_replay = srv.post("/api/reservations", boundary_body, headers={"Idempotency-Key": long_key})
    assert boundary_replay.status == 200 and detail(boundary_replay)["id"] == detail(boundary)["id"], "128 字符键重放应返回同一预订"

    # 幂等键格式校验
    for bad_key in ("", "bad key", "x" * 129):
        res = srv.post("/api/reservations", make_body(7, "2026-06-28", "2026-06-30"), headers={"Idempotency-Key": bad_key})
        if bad_key == "":
            # 空 header 视为未提供（不启用幂等），仍应成功；其余非法键 400
            assert res.status == 201, f"空 Idempotency-Key 应按未提供处理：{res.status} {res.text[:200]}"
        else:
            assert_error(res, 400, "VALIDATION_ERROR", f"非法幂等键 {bad_key!r}")


def test_list_reservations_cursor_pagination_and_filters(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    ids = []
    for i in range(12):
        start = f"2026-06-{1 + i:02d}"
        end = f"2026-06-{2 + i:02d}"
        res = srv.post("/api/reservations", make_body(8, start, end, phone=phone))
        assert res.status == 201, f"第 {i + 1} 单应成功：{res.status} {res.text[:300]}"
        ids.append(detail(res)["id"])
    assert ids == sorted(ids) and len(set(ids)) == 12

    page1 = srv.get(f"/api/reservations?phone={phone}")
    assert page1.status == 200
    p1 = page1.json
    assert len(p1["reservations"]) == 10 and p1["has_more"] is True, f"第一页应 10 条且 has_more：{len(p1['reservations'])}/{p1['has_more']}"
    assert [x["id"] for x in p1["reservations"]] == list(reversed(ids))[:10], "第一页应按 id 倒序取最新 10 条"
    assert p1["next_cursor"] == p1["reservations"][-1]["id"], "next_cursor 应为当前页最后一条 id"

    page2 = srv.get(f"/api/reservations?phone={phone}&cursor={p1['next_cursor']}")
    assert page2.status == 200
    p2 = page2.json
    assert [x["id"] for x in p2["reservations"]] == list(reversed(ids))[10:], "第二页应返回剩余 2 条"
    assert p2["has_more"] is False and p2["next_cursor"] is None

    # 新增一条后，旧游标页不得漂移（keyset 稳定）
    extra = srv.post("/api/reservations", make_body(8, "2026-06-13", "2026-06-14", phone=phone))
    assert extra.status == 201
    p2_again = srv.get(f"/api/reservations?phone={phone}&cursor={p1['next_cursor']}").json
    assert [x["id"] for x in p2_again["reservations"]] == [x["id"] for x in p2["reservations"]], "旧游标结果不应被新记录污染"
    p1_again = srv.get(f"/api/reservations?phone={phone}").json
    assert p1_again["reservations"][0]["id"] == detail(extra)["id"], "新记录应出现在第一页头部"

    # 过滤与 limit
    assert len(srv.get(f"/api/reservations?phone={phone}&status=reserved").json["reservations"]) == 10
    assert srv.get(f"/api/reservations?phone={phone}&status=cancelled").json["reservations"] == []
    assert srv.get(f"/api/reservations?phone={phone}&status=cancelled").json["has_more"] is False
    lim = srv.get(f"/api/reservations?phone={phone}&limit=5").json
    assert len(lim["reservations"]) == 5 and lim["has_more"] is True

    # 参数校验
    assert_error(srv.get("/api/reservations"), 400, "VALIDATION_ERROR", "缺少 phone")
    for bad in ("phone=123", "phone=1380000000a", f"phone={phone}&limit=0", f"phone={phone}&limit=51", f"phone={phone}&limit=abc", f"phone={phone}&cursor=0", f"phone={phone}&cursor=abc", f"phone={phone}&status=lost"):
        assert_error(srv.get(f"/api/reservations?{bad}"), 400, "VALIDATION_ERROR", f"非法查询 {bad}")


def test_v1_compat_rental_bridges_v2_reservation(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post(
        "/api/rentals",
        {"tool_id": 3, "borrower_name": "兼容甲", "borrower_phone": phone, "start_date": "2026-04-25", "end_date": "2026-04-28"},
    )
    assert created.status == 201, f"v1 手工登记应 201：{created.status} {created.text[:300]}"
    rental = created.json["rental"]
    assert rental["status"] == "out" and rental["id"] > 6, f"v1 返回视图不符：{rental}"
    rid = rental["id"]

    v2 = srv.get(f"/api/reservations?phone={phone}")
    assert v2.status == 200 and len(v2.json["reservations"]) == 1
    r = v2.json["reservations"][0]
    assert r["id"] == rid and r["status"] == "picked_up", f"v1 登记应落成 picked_up 预订：{r}"
    assert r["daily_fee_cents"] == 1500 and r["deposit_cents"] == 8000
    assert r["rent_fee_cents"] == 4500, f"3 天租金应为 4500：{r['rent_fee_cents']}"
    assert r["picked_up_on"] == "2026-05-02", f"柜台即时交付应记录时钟日期：{r['picked_up_on']}"
    assert "pickup_code" in r and len(r["pickup_code"]) == 6

    returned = srv.post(f"/api/rentals/{rid}/return")
    assert returned.status == 200, f"v1 归还应 200：{returned.status} {returned.text[:300]}"
    assert returned.json["rental"]["status"] == "returned"
    after = srv.get(f"/api/reservations/{rid}")
    d = detail(after)
    assert d["status"] == "returned" and d["returned_on"] == "2026-05-02"
    # end=04-28，clock=05-02 → 逾期 4 天；逾期费 4×1500×2=12000；押金 8000 → 应退 0、补缴 4000
    assert d["late_fee_cents"] == 12000, f"逾期费应为 12000：{d['late_fee_cents']}"
    assert d["refund_cents"] == 0 and d["balance_due_cents"] == 4000, f"押金结算不符：refund={d['refund_cents']} balance={d['balance_due_cents']}"
    assert d["version"] == 2, f"v1 创建(1) + 归还(1) 后 version 应为 2：{d['version']}"
    assert_error(srv.post(f"/api/rentals/{rid}/return"), 409, "INVALID_STATE", "重复 v1 归还")

    # v2 的 reserved 预订不在 v1 视图，且不可经 v1 归还
    p2 = next_phone()
    reserved = srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=p2))
    assert reserved.status == 201
    rid2 = detail(reserved)["id"]
    assert all(x["id"] != rid2 for x in srv.get("/api/rentals").json["rentals"]), "v1 列表不应包含 reserved 预订"
    assert_error(srv.post(f"/api/rentals/{rid2}/return"), 409, "INVALID_STATE", "v1 归还 reserved 预订")
    assert all(not row.get("pickup_code") for row in srv.get("/api/rentals").json["rentals"]), "v1 租借视图不得泄露取件码（省略或 null）"
