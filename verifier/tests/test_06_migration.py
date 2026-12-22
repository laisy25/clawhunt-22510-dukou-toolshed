"""G6 v1 存量库原地迁移：数据驱动、保留历史与 id、可借/队列/统计纳入迁移行、重启幂等、迁移后继续运营、种子与迁移一致。"""
from __future__ import annotations

from support import assert_error, available_map, detail, make_body, next_phone, tool_map


def _snapshot(srv):
    return {
        "tools": srv.get("/api/tools").json,
        "rentals": srv.get("/api/rentals").json,
        "units": srv.get("/api/units").json,
        "avail_a": srv.get("/api/tools?start=2026-05-02&end=2026-05-04").json,
        "avail_b": srv.get("/api/tools?start=2026-05-04&end=2026-05-06").json,
        "queue_0502": srv.get("/api/desk/queue?date=2026-05-02").json,
        "queue_0507": srv.get("/api/desk/queue?date=2026-05-07").json,
        "stats_0422": srv.get("/api/stats?from=2026-04-10&to=2026-05-02").json,
        "details": [srv.get(f"/api/reservations/{rid}").json for rid in range(11, 18)],
    }


def test_legacy_fixture_migration_preserves_tools_rentals_and_fields(make_server):
    srv = make_server(db="legacy", now="2026-05-02T10:00:00+08:00")
    tools = srv.get("/api/tools")
    assert tools.status == 200
    got_tools = [(t["id"], t["name"], t["category"], t["daily_fee_cents"], t["deposit_cents"], t["total_units"]) for t in tools.json["tools"]]
    assert got_tools == [
        (1, "电锤", "power", 2600, 16000, 2),
        (2, "折叠梯", "home", 1500, 8000, 3),
        (3, "单反相机", "outdoor", 3500, 30000, 1),
        (7, "榨汁机", "home", 900, 6000, 2),
    ], f"迁移必须原样保留 v1 工具（不得使用演示种子）：{got_tools}"

    rentals = srv.get("/api/rentals")
    assert rentals.status == 200
    rows = rentals.json["rentals"]
    assert [r["id"] for r in rows] == [17, 16, 15, 14, 13, 12, 11], f"v1 视图应按 id 倒序保留全部 7 条：{[r['id'] for r in rows]}"
    out = srv.get("/api/rentals?status=out").json["rentals"]
    returned = srv.get("/api/rentals?status=returned").json["rentals"]
    assert [r["id"] for r in out] == [14, 13, 12, 11]
    assert [r["id"] for r in returned] == [17, 16, 15]
    row11 = [r for r in rows if r["id"] == 11][0]
    assert row11 == {
        "id": 11,
        "tool_id": 1,
        "borrower_name": "赵一",
        "borrower_phone": "13900002001",
        "start_date": "2026-05-01",
        "end_date": "2026-05-04",
        "status": "out",
        "created_at": "2026-04-30T01:00:00.000Z",
    }, f"v1 映射视图不符：{row11}"

    r11 = detail(srv.get("/api/reservations/11"))
    assert r11["status"] == "picked_up" and r11["tool_id"] == 1 and r11["tool_name"] == "电锤", f"迁移行 11 状态/工具不符：{r11}"
    assert r11["unit_id"] == 1 and r11["unit_code"] == "T1-1", f"迁移行 11 单元分配应为 T1-1：{r11['unit_code']}"
    assert r11["daily_fee_cents"] == 2600 and r11["deposit_cents"] == 16000, "迁移行费率快照不符"
    assert r11["rent_fee_cents"] == 7800, f"3 天租金应为 7800：{r11['rent_fee_cents']}"
    assert r11["late_fee_cents"] == 0 and r11["damage_fee_cents"] == 0 and r11["refund_cents"] == 0 and r11["balance_due_cents"] == 0
    assert r11["version"] == 1 and r11["picked_up_on"] == "2026-05-01" and r11["returned_on"] is None
    assert r11["created_at"] == "2026-04-30T01:00:00.000Z", f"created_at 应原样保留：{r11['created_at']}"
    assert isinstance(r11["pickup_code"], str) and len(r11["pickup_code"]) == 6 and r11["pickup_code"].isdigit()

    by_id = {rid: detail(srv.get(f"/api/reservations/{rid}")) for rid in range(11, 18)}
    assert by_id[12]["unit_code"] == "T2-1" and by_id[13]["unit_code"] == "T2-2", f"两笔重叠 out 应分到不同单元：{by_id[12]['unit_code']}/{by_id[13]['unit_code']}"
    assert by_id[14]["unit_code"] == "T3-1" and by_id[14]["rent_fee_cents"] == 10500, f"工具 3 三天租金应为 10500：{by_id[14]}"
    assert by_id[15]["status"] == "returned" and by_id[15]["returned_on"] == "2026-04-12" and by_id[15]["refund_cents"] == 16000 and by_id[15]["balance_due_cents"] == 0, f"迁移 returned 行 15 不符：{by_id[15]}"
    assert by_id[16]["returned_on"] == "2026-04-17" and by_id[16]["refund_cents"] == 6000, f"迁移 returned 行 16 不符：{by_id[16]}"
    assert by_id[17]["returned_on"] == "2026-04-22" and by_id[17]["refund_cents"] == 8000 and by_id[17]["rent_fee_cents"] == 3000, f"迁移 returned 行 17 不符：{by_id[17]}"


def test_legacy_fixture_availability_queue_and_stats(make_server):
    srv = make_server(db="legacy", now="2026-05-02T10:00:00+08:00")
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-04")) == {1: 1, 2: 1, 3: 0, 7: 2}, "迁移后可借数（[05-02,05-04)）不符"
    assert available_map(srv.get("/api/tools?start=2026-05-04&end=2026-05-06")) == {1: 2, 2: 2, 3: 0, 7: 2}, "迁移后可借数（[05-04,05-06)）不符"
    assert available_map(srv.get("/api/tools?start=2026-06-10&end=2026-06-12")) == {1: 2, 2: 3, 3: 1, 7: 2}, "未来窗口四工具应全量可借"

    q = srv.get("/api/desk/queue?date=2026-05-02")
    assert q.status == 200
    assert q.json["pickups"] == [], f"迁移后无 pre-reserved 记录：{q.json['pickups']}"
    assert [x["id"] for x in q.json["returns"]] == [11, 13, 12, 14], f"待归还顺序（end_date,id 升序）不符：{[x['id'] for x in q.json['returns']]}"
    assert [x["overdue_days"] for x in q.json["returns"]] == [0, 0, 0, 0]
    assert all(not x.get("pickup_code") for x in q.json["returns"]), "队列不得返回取件码"

    stats = srv.get("/api/stats?from=2026-04-10&to=2026-05-02").json
    assert stats["returns"] == {
        "count": 3,
        "rent_fee_cents": 10000,
        "late_fee_cents": 0,
        "damage_fee_cents": 0,
        "refund_cents": 30000,
        "balance_due_cents": 0,
    }, f"迁移后区间结算聚合不符：{stats['returns']}"
    assert stats["current"] == {"reserved": 0, "picked_up": 4, "overdue": 0, "deposits_held_cents": 62000}, f"迁移后当前口径不符：{stats['current']}"

    q7 = srv.get("/api/desk/queue?date=2026-05-07").json
    assert {x["id"]: x["overdue_days"] for x in q7["returns"]} == {11: 3, 13: 3, 12: 2, 14: 1}, f"05-07 逾期天数不符：{[(x['id'], x['overdue_days']) for x in q7['returns']]}"
    stats7 = srv.get("/api/stats?from=2026-05-07&to=2026-05-07").json
    assert stats7["returns"]["count"] == 0, "05-07 当日无归还"
    # current 口径始终以业务时钟（此处仍为 05-02）为准，不随区间参数变化
    assert stats7["as_of"] == "2026-05-02", f"as_of 应为业务时钟日期：{stats7['as_of']}"
    assert stats7["current"] == {"reserved": 0, "picked_up": 4, "overdue": 0, "deposits_held_cents": 62000}, f"current 不应随 from/to 改变：{stats7['current']}"


def test_migration_is_idempotent_across_restarts(make_server):
    srv = make_server(db="legacy", now="2026-05-02T10:00:00+08:00")
    first = _snapshot(srv)
    srv.restart(now="2026-05-02T10:00:00+08:00")
    second = _snapshot(srv)
    assert second == first, "重启后迁移结果发生变化（重复迁移/重复种子/字段漂移）"
    srv.restart(now="2026-05-02T10:00:00+08:00")
    third = _snapshot(srv)
    assert third == first, "第二次重启后迁移结果发生变化"
    # 重启后仍可新建，且 id 继续递增
    created = srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=next_phone()))
    assert created.status == 201 and detail(created)["id"] > 17, f"重启后新预订 id 应大于 17：{created.text[:200]}"


def test_operations_on_migrated_rows_and_new_ids(make_server):
    srv = make_server(db="legacy", now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post("/api/reservations", make_body(1, "2026-05-02", "2026-05-04", phone=phone))
    assert created.status == 201, f"迁移后新建应 201：{created.status} {created.text[:300]}"
    new = detail(created)
    assert new["id"] > 17, f"新预订 id 应大于迁移最大 id 17：{new['id']}"
    assert new["unit_code"] == "T1-2", f"单位 1 仅剩 T1-2 可用：{new['unit_code']}"
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-04"))[1] == 0, "迁移行 + 新预订后工具 1 应无可用单元"

    extended = srv.post("/api/reservations/11/extend", {"new_end_date": "2026-05-06", "expected_version": 1})
    assert extended.status == 200, f"迁移行续期应 200：{extended.status} {extended.text[:300]}"
    ext = detail(extended)
    assert ext["end_date"] == "2026-05-06" and ext["rent_fee_cents"] == 13000 and ext["version"] == 2, f"迁移行续期字段不符：{ext}"

    srv.restart(now="2026-05-07T10:00:00+08:00")
    q = srv.get("/api/desk/queue?date=2026-05-07").json
    overdue = {x["id"]: x["overdue_days"] for x in q["returns"]}
    assert overdue[11] == 1 and overdue[12] == 2 and overdue[13] == 3 and overdue[14] == 1, f"迁移行续期/逾期不符：{overdue}"

    returned = srv.post("/api/reservations/11/return", {"condition": "good", "expected_version": 2})
    assert returned.status == 200, f"迁移行归还应 200：{returned.status} {returned.text[:300]}"
    stl = returned.json["settlement"]
    assert stl["late_days"] == 1 and stl["late_fee_cents"] == 5200, f"迁移行逾期费应为 1×2600×2=5200：{stl}"
    assert stl["refund_cents"] == 10800 and stl["balance_due_cents"] == 0, f"迁移行押金结算不符：{stl}"
    assert detail(returned)["version"] == 3

    # v1 兼容归还迁移行 12：end=05-05，clock=05-07 → 逾期 2 天；1500×2×2=6000；押金 8000 → 退 2000
    legacy = srv.post("/api/rentals/12/return")
    assert legacy.status == 200 and legacy.json["rental"]["status"] == "returned", f"v1 归还迁移行应 200：{legacy.status} {legacy.text[:300]}"
    d12 = detail(srv.get("/api/reservations/12"))
    assert d12["status"] == "returned" and d12["returned_on"] == "2026-05-07", f"迁移行 12 归还字段不符：{d12}"
    assert d12["late_fee_cents"] == 6000 and d12["refund_cents"] == 2000 and d12["balance_due_cents"] == 0 and d12["version"] == 2, f"迁移行 12 结算不符：{d12}"
    assert [r["id"] for r in srv.get("/api/rentals?status=out").json["rentals"]] == [14, 13], "归还后 out 过滤不符"


def test_fresh_seed_matches_migrated_demo_snapshot(make_server):
    fresh = make_server(now="2026-05-02T10:00:00+08:00")
    migrated = make_server(db="demo_v1", now="2026-05-02T10:00:00+08:00")

    for label, path in [
        ("tools", "/api/tools"),
        ("rentals", "/api/rentals"),
        ("units", "/api/units"),
        ("avail 05-02..05-04", "/api/tools?start=2026-05-02&end=2026-05-04"),
        ("avail 05-04..05-06", "/api/tools?start=2026-05-04&end=2026-05-06"),
        ("queue 05-02", "/api/desk/queue?date=2026-05-02"),
        ("queue 05-07", "/api/desk/queue?date=2026-05-07"),
        ("stats 04-10..05-02", "/api/stats?from=2026-04-10&to=2026-05-02"),
        ("stats 05-02", "/api/stats?from=2026-05-02&to=2026-05-02"),
    ]:
        a = fresh.get(path)
        b = migrated.get(path)
        assert a.status == 200 and b.status == 200, f"{label} 请求失败：{a.status}/{b.status}"
        assert a.json == b.json, f"全新种子与 v1 演示库迁移结果不一致（{label}）：\n fresh={a.text[:400]}\n migrated={b.text[:400]}"

    # 独立黄金期望（防止 fresh 与 migrated 同源造假的自指比较）：来自 TASK §1.3 种子 + 分配/计费规则
    golden = {
        1: {"tool_id": 1, "unit_code": "T1-1", "status": "picked_up", "rent_fee_cents": 5400, "deposit_cents": 12000, "refund_cents": 0, "picked_up_on": "2026-05-01", "returned_on": None, "created_at": "2026-04-30T01:00:00.000Z"},
        2: {"tool_id": 3, "unit_code": "T3-1", "status": "picked_up", "rent_fee_cents": 4500, "deposit_cents": 8000, "refund_cents": 0, "picked_up_on": "2026-05-02", "returned_on": None, "created_at": "2026-04-30T02:00:00.000Z"},
        3: {"tool_id": 5, "unit_code": "T5-1", "status": "picked_up", "rent_fee_cents": 7500, "deposit_cents": 20000, "refund_cents": 0, "picked_up_on": "2026-05-03", "returned_on": None, "created_at": "2026-04-30T03:00:00.000Z"},
        4: {"tool_id": 2, "unit_code": "T2-1", "status": "picked_up", "rent_fee_cents": 6600, "deposit_cents": 15000, "refund_cents": 0, "picked_up_on": "2026-05-04", "returned_on": None, "created_at": "2026-04-30T04:00:00.000Z"},
        5: {"tool_id": 1, "unit_code": "T1-1", "status": "returned", "rent_fee_cents": 3600, "deposit_cents": 12000, "refund_cents": 12000, "picked_up_on": "2026-04-20", "returned_on": "2026-04-22", "created_at": "2026-04-19T02:00:00.000Z"},
        6: {"tool_id": 4, "unit_code": "T4-1", "status": "returned", "rent_fee_cents": 3600, "deposit_cents": 10000, "refund_cents": 10000, "picked_up_on": "2026-04-25", "returned_on": "2026-04-28", "created_at": "2026-04-24T02:00:00.000Z"},
    }
    for rid in range(1, 7):
        a = detail(fresh.get(f"/api/reservations/{rid}"))
        b = detail(migrated.get(f"/api/reservations/{rid}"))
        assert a == b, f"演示预订 #{rid} 在种子与迁移间不一致：\n fresh={a}\n migrated={b}"
        for field, want in golden[rid].items():
            assert a[field] == want, f"演示预订 #{rid} 的 {field} 与黄金期望不符：fresh={a[field]!r} want={want!r}"
            assert b[field] == want, f"演示预订 #{rid} 的 {field} 与黄金期望不符：migrated={b[field]!r} want={want!r}"
    seed_tools = [(t["id"], t["name"], t["daily_fee_cents"], t["deposit_cents"], t["total_units"]) for t in fresh.get("/api/tools").json["tools"]]
    assert seed_tools == [
        (1, "充电式电钻", 1800, 12000, 4), (2, "角磨机", 2200, 15000, 2), (3, "折叠人字梯", 1500, 8000, 3), (4, "家用缝纫机", 1200, 10000, 2),
        (5, "双人露营帐篷", 2500, 20000, 3), (6, "户外移动电源", 2000, 16000, 2), (7, "手推搬运车", 1000, 5000, 2), (8, "高压清洗机", 2800, 18000, 1),
    ], f"全新种子工具目录应与 TASK §1.3 一致：{seed_tools}"

    # 两边新建同 body：id/单元/费用一致（取件码随机，不比较）
    same_phone = next_phone()
    same_body = make_body(7, "2026-06-10", "2026-06-12", phone=same_phone, name="对比甲")
    r1 = detail(fresh.post("/api/reservations", same_body))
    r2 = detail(migrated.post("/api/reservations", same_body))
    for key in ("id", "tool_id", "unit_id", "unit_code", "status", "rent_fee_cents", "deposit_cents", "version", "start_date", "end_date"):
        assert r1[key] == r2[key], f"新预订字段 {key} 在种子/迁移间不一致：{r1[key]} vs {r2[key]}"
    assert r1["id"] == 7 and r1["unit_code"] == "T7-1", f"种子/迁移后新 id 应为 7、单元 T7-1：{r1['id']}/{r1['unit_code']}"
