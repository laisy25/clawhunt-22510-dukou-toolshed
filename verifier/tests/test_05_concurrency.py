"""G5 并发、多进程与重启幂等：最后单元只 1 胜、同幂等键只建 1 行、双进程共享库不超卖、同版本取消只 1 胜、重启后状态与幂等键可用。"""
from __future__ import annotations

from support import detail, make_body, next_phone, parallel_requests, parallel_requests_split, assert_error


def test_concurrent_last_unit_single_winner(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phones = [next_phone() for _ in range(8)]
    bodies = [make_body(8, "2026-06-10", "2026-06-12", phone=p) for p in phones]
    results = parallel_requests(srv.base, "POST", "/api/reservations", bodies)
    statuses = sorted(r.status for r in results)
    assert statuses.count(201) == 1, f"8 并发抢最后 1 个单元应恰好 1 个 201：{statuses}"
    assert statuses.count(409) == 7, f"其余应 409：{statuses}"
    for r in results:
        if r.status == 409:
            assert r.code == "NO_UNIT_AVAILABLE", f"落败错误码应为 NO_UNIT_AVAILABLE：{r.text[:200]}"
    av = {t["id"]: t["available_units"] for t in srv.get("/api/tools?start=2026-06-10&end=2026-06-12").json["tools"]}
    assert av[8] == 0, f"抢完后可借应为 0：{av}"
    rows = 0
    for p in phones:
        rows += len(srv.get(f"/api/reservations?phone={p}").json["reservations"])
    assert rows == 1, f"应只落库 1 条预订：{rows}"


def test_concurrent_same_idempotency_key_creates_one(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    body = make_body(7, "2026-06-15", "2026-06-17", phone=phone, name="并发幂等")
    headers = [{"Idempotency-Key": "k-concurrent-001"} for _ in range(6)]
    results = parallel_requests(srv.base, "POST", "/api/reservations", [body] * 6, headers)
    statuses = sorted(r.status for r in results)
    assert all(s in (200, 201) for s in statuses), f"同键并发应全部成功（201/200）：{statuses}"
    assert statuses.count(201) == 1 and statuses.count(200) == 5, f"同键并发应恰好 1 次 201、5 次 200：{statuses}"
    ids = {detail(r)["id"] for r in results}
    assert len(ids) == 1, f"并发同键应返回同一预订 id：{ids}"
    listed = srv.get(f"/api/reservations?phone={phone}").json["reservations"]
    assert len(listed) == 1, f"同键并发只应落库 1 条：{len(listed)}"
    av = {t["id"]: t["available_units"] for t in srv.get("/api/tools?start=2026-06-15&end=2026-06-17").json["tools"]}
    assert av[7] == 1, f"仅占用 1 个单元：{av}"


def test_two_processes_shared_db_no_oversell(make_server, tmp_path):
    shared = tmp_path / "shared.db"
    a = make_server(db_path=shared, now="2026-05-02T10:00:00+08:00")
    b = make_server(db_path=shared, now="2026-05-02T10:00:00+08:00")

    # ① 最后 1 个单元：8 个请求分摊到两个进程
    phones = [next_phone() for _ in range(8)]
    bodies = [make_body(8, "2026-06-20", "2026-06-22", phone=p) for p in phones]
    targets = [(a.base if i % 2 == 0 else b.base, "POST", "/api/reservations") for i in range(8)]
    results = parallel_requests_split(targets, bodies)
    statuses = sorted(r.status for r in results)
    assert statuses.count(201) == 1 and statuses.count(409) == 7, f"双进程抢最后单元应恰好 1 胜：{statuses}"
    for r in results:
        if r.status == 409:
            assert r.code == "NO_UNIT_AVAILABLE", f"落败错误码不符：{r.text[:200]}"
    rows = sum(len(a.get(f"/api/reservations?phone={p}").json["reservations"]) for p in phones)
    assert rows == 1, f"双进程共享库只应落 1 条：{rows}"

    # ② 同一幂等键跨两个进程并发：只建 1 条
    key = "k-cross-process-001"
    phone = next_phone()
    body = make_body(7, "2026-06-25", "2026-06-27", phone=phone, name="跨进程幂等")
    targets = [(a.base if i % 2 == 0 else b.base, "POST", "/api/reservations") for i in range(6)]
    headers = [{"Idempotency-Key": key} for _ in range(6)]
    results = parallel_requests_split(targets, [body] * 6, headers)
    statuses = sorted(r.status for r in results)
    assert all(s in (200, 201) for s in statuses), f"跨进程同键应全部成功：{statuses}"
    ids = {detail(r)["id"] for r in results}
    assert len(ids) == 1, f"跨进程同键应返回同一 id：{ids}"
    listed = a.get(f"/api/reservations?phone={phone}").json["reservations"]
    assert len(listed) == 1, f"跨进程同键只应落 1 条：{len(listed)}"
    # 两个进程读到的状态一致
    rid = listed[0]["id"]
    assert detail(b.get(f"/api/reservations/{rid}"))["version"] == 1


def test_concurrent_cancel_with_same_version_one_winner(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=phone))
    assert created.status == 201
    rid = detail(created)["id"]
    results = parallel_requests(srv.base, "POST", f"/api/reservations/{rid}/cancel", [{"expected_version": 1}] * 5)
    statuses = sorted(r.status for r in results)
    assert statuses.count(200) == 1, f"同版本并发取消应恰好 1 个 200：{statuses}"
    assert statuses.count(409) == 4, f"其余应 409：{statuses}"
    for r in results:
        if r.status == 409:
            assert r.code == "STALE_VERSION", f"落败错误码应为 STALE_VERSION：{r.text[:200]}"
    final = detail(srv.get(f"/api/reservations/{rid}"))
    assert final["status"] == "cancelled" and final["version"] == 2, f"最终状态不符：{final}"


def test_restart_persists_state_and_idempotency_replay(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    p1, p2, p3 = next_phone(), next_phone(), next_phone()
    body1 = make_body(7, "2026-06-10", "2026-06-12", phone=p1, name="重启甲")
    r1 = srv.post("/api/reservations", body1, headers={"Idempotency-Key": "k-restart-001"})
    assert r1.status == 201
    a = detail(r1)
    r2 = srv.post("/api/reservations", make_body(7, "2026-06-20", "2026-06-22", phone=p1))
    assert r2.status == 201
    b = detail(r2)
    r3 = srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=p3))
    assert r3.status == 201
    c = detail(r3)
    picked = srv.post(f"/api/reservations/{c['id']}/pickup", {"pickup_code": c["pickup_code"], "expected_version": 1})
    assert picked.status == 200 and detail(picked)["version"] == 2

    srv.restart(now="2026-05-02T10:00:00+08:00")
    assert detail(srv.get(f"/api/reservations/{a['id']}")) == a, "重启后预订 a 应保持一致"
    assert detail(srv.get(f"/api/reservations/{b['id']}")) == b, "重启后预订 b 应保持一致"
    c_after = detail(srv.get(f"/api/reservations/{c['id']}"))
    assert c_after["status"] == "picked_up" and c_after["version"] == 2 and c_after["picked_up_on"] == "2026-05-02", f"重启后取件状态丢失：{c_after}"
    listed = srv.get(f"/api/reservations?phone={p1}").json["reservations"]
    assert [x["id"] for x in listed] == [b["id"], a["id"]], "重启后列表不符"

    replay = srv.post("/api/reservations", body1, headers={"Idempotency-Key": "k-restart-001"})
    assert replay.status == 200 and detail(replay)["id"] == a["id"], f"重启后同键同体重放应返回同一预订：{replay.status} {replay.text[:200]}"
    conflict = srv.post("/api/reservations", {**body1, "borrower_name": "重启乙"}, headers={"Idempotency-Key": "k-restart-001"})
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT", "重启后同键不同体")
    new_key = srv.post("/api/reservations", body1, headers={"Idempotency-Key": "k-restart-002"})
    assert new_key.status == 201 and detail(new_key)["id"] not in (a["id"], b["id"], c["id"]), "重启后不同键应创建新预订"

    # 换日时钟重启后继续归还（同一 DB；此处用纯日期形式验证 TOOLSHED_NOW=YYYY-MM-DD）
    srv.restart(now="2026-05-03")
    returned = srv.post(f"/api/reservations/{c['id']}/return", {"condition": "good", "expected_version": 2})
    assert returned.status == 200, f"重启后归还应 200：{returned.status} {returned.text[:300]}"
    stl = returned.json["settlement"]
    assert stl["returned_on"] == "2026-05-03" and stl["late_days"] == 0 and stl["refund_cents"] == 5000, f"跨重启结算不符：{stl}"
