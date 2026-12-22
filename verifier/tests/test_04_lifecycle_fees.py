"""G4 生命周期与结算：取件（码/版本/窗口）、归还（完好/损坏/逾期）、续期、取消与状态优先级。"""
from __future__ import annotations

from support import assert_error, detail, make_body, next_phone, tool_map


def _pickup(srv, rid, code, version):
    return srv.post(f"/api/reservations/{rid}/pickup", {"pickup_code": code, "expected_version": version})


def test_pickup_requires_code_version_and_window(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post("/api/reservations", make_body(7, "2026-05-03", "2026-05-05", phone=phone))
    assert created.status == 201
    r = detail(created)
    rid, code = r["id"], r["pickup_code"]

    # 时钟 05-02：窗口未到（start=05-03）
    assert_error(_pickup(srv, rid, code, 1), 409, "PICKUP_WINDOW_CLOSED", "提前取件")
    assert_error(_pickup(srv, rid, "000000", 1), 403, "INVALID_PICKUP_CODE", "错误取件码")
    assert_error(_pickup(srv, rid, code, 99), 409, "STALE_VERSION", "过期版本")
    assert_error(_pickup(srv, rid, "000000", 99), 409, "STALE_VERSION", "版本优先于取件码")
    assert_error(srv.post(f"/api/reservations/{rid}/pickup", {"pickup_code": code}), 400, "VALIDATION_ERROR", "缺 expected_version")
    assert_error(srv.post(f"/api/reservations/{rid}/pickup", {"expected_version": 1}), 400, "VALIDATION_ERROR", "缺 pickup_code")
    assert_error(srv.post(f"/api/reservations/{rid}/pickup", {"pickup_code": 123456, "expected_version": 1}), 400, "VALIDATION_ERROR", "pickup_code 非字符串")

    # 时钟 05-06：窗口已过（end=05-05）
    srv.restart(now="2026-05-06T10:00:00+08:00")
    assert_error(_pickup(srv, rid, code, 1), 409, "PICKUP_WINDOW_CLOSED", "窗口已过")
    assert_error(_pickup(srv, rid, "000000", 1), 403, "INVALID_PICKUP_CODE", "窗口外错码仍先判码")

    # 时钟 05-03：窗口内
    srv.restart(now="2026-05-03T10:00:00+08:00")
    assert_error(_pickup(srv, rid, "000000", 1), 403, "INVALID_PICKUP_CODE", "窗口内错码")
    ok = _pickup(srv, rid, code, 1)
    assert ok.status == 200, f"窗口内正确取件应 200：{ok.status} {ok.text[:300]}"
    picked = detail(ok)
    assert picked["status"] == "picked_up" and picked["picked_up_on"] == "2026-05-03", f"取件字段不符：{picked}"
    assert picked["version"] == 2 and picked["returned_on"] is None
    assert_error(_pickup(srv, rid, code, 2), 409, "INVALID_STATE", "重复取件")


def test_state_precedence_and_not_found(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=phone))
    assert created.status == 201
    r = detail(created)
    rid, code = r["id"], r["pickup_code"]

    # 404 家族
    assert_error(srv.get("/api/reservations/999999"), 404, "NOT_FOUND", "GET 未知预订")
    assert_error(srv.get("/api/reservations/abc"), 404, "NOT_FOUND", "GET 非数字 id")
    assert_error(srv.post("/api/reservations/999999/extend", {"new_end_date": "2026-05-05", "expected_version": 1}), 404, "NOT_FOUND", "extend 未知")
    assert_error(srv.post("/api/reservations/999999/cancel", {"expected_version": 1}), 404, "NOT_FOUND", "cancel 未知")
    assert_error(_pickup(srv, 999999, "123456", 1), 404, "NOT_FOUND", "pickup 未知")
    assert_error(srv.post("/api/reservations/999999/return", {"condition": "good", "expected_version": 1}), 404, "NOT_FOUND", "return 未知")

    # 版本优先于状态
    assert_error(srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 99}), 409, "STALE_VERSION", "return 状态非法+过期版本")
    assert_error(srv.post(f"/api/reservations/{rid}/extend", {"new_end_date": "2026-05-05", "expected_version": 99}), 409, "STALE_VERSION", "extend 过期版本")
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 99}), 409, "STALE_VERSION", "cancel 过期版本")
    assert_error(_pickup(srv, rid, code, 99), 409, "STALE_VERSION", "pickup 过期版本")

    # 状态非法（版本正确）
    assert_error(srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 1}), 409, "INVALID_STATE", "归还 reserved")
    # 版本字段类型非法（字符串/浮点/0/布尔）→ 400
    for bad_ver in ("1", 1.5, 0, True):
        assert_error(srv.post(f"/api/reservations/{rid}/extend", {"new_end_date": "2026-05-05", "expected_version": bad_ver}), 400, "VALIDATION_ERROR", f"extend expected_version 类型非法 {bad_ver!r}")
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": "1"}), 400, "VALIDATION_ERROR", "cancel 版本字符串")
    assert_error(srv.post(f"/api/reservations/{rid}/pickup", {"pickup_code": code, "expected_version": "1"}), 400, "VALIDATION_ERROR", "pickup 版本字符串")
    assert_error(srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": "1"}), 400, "VALIDATION_ERROR", "return 版本字符串")
    # 缺字段 → 400
    assert_error(srv.post(f"/api/reservations/{rid}/extend", {"new_end_date": "2026-05-05"}), 400, "VALIDATION_ERROR", "extend 缺版本")
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {}), 400, "VALIDATION_ERROR", "cancel 缺版本")
    assert_error(srv.post(f"/api/reservations/{rid}/return", {"expected_version": 1}), 400, "VALIDATION_ERROR", "return 缺 condition")
    assert_error(srv.post(f"/api/reservations/{rid}/extend", {"expected_version": 1}), 400, "VALIDATION_ERROR", "extend 缺 new_end_date")
    assert_error(srv.post(f"/api/reservations/{rid}/extend", {"new_end_date": "2026-02-30", "expected_version": 1}), 400, "VALIDATION_ERROR", "extend 非法日期")

    # picked_up 后可正常归还，但归还后所有变更 → INVALID_STATE
    picked = _pickup(srv, rid, code, 1)
    assert picked.status == 200
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 2}), 409, "INVALID_STATE", "取件后取消")
    returned = srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 2})
    assert returned.status == 200 and detail(returned)["version"] == 3
    assert_error(srv.post(f"/api/reservations/{rid}/extend", {"new_end_date": "2026-05-05", "expected_version": 3}), 409, "INVALID_STATE", "归还后续期")
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 3}), 409, "INVALID_STATE", "归还后取消")
    assert_error(_pickup(srv, rid, code, 3), 409, "INVALID_STATE", "归还后取件")
    assert_error(srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 3}), 409, "INVALID_STATE", "重复归还")


def test_return_good_on_time_settlement(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=phone))
    assert created.status == 201
    r = detail(created)
    rid, code = r["id"], r["pickup_code"]
    assert _pickup(srv, rid, code, 1).status == 200

    res = srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 2})
    assert res.status == 200, f"按期完好归还应 200：{res.status} {res.text[:300]}"
    stl = res.json["settlement"]
    assert stl == {
        "returned_on": "2026-05-02",
        "late_days": 0,
        "late_fee_cents": 0,
        "damage_fee_cents": 0,
        "deposit_cents": 5000,
        "refund_cents": 5000,
        "balance_due_cents": 0,
    }, f"按期完好结算不符：{stl}"
    rr = detail(res)
    assert rr["status"] == "returned" and rr["returned_on"] == "2026-05-02" and rr["version"] == 3
    assert rr["late_fee_cents"] == 0 and rr["damage_fee_cents"] == 0 and rr["refund_cents"] == 5000 and rr["balance_due_cents"] == 0

    stats = srv.get("/api/stats?from=2026-05-02&to=2026-05-02").json
    assert stats["returns"]["count"] == 1, f"区间归还笔数应为 1：{stats['returns']}"
    assert stats["returns"]["rent_fee_cents"] == 2000 and stats["returns"]["refund_cents"] == 5000, f"区间租金/退款不符：{stats['returns']}"
    assert stats["returns"]["late_fee_cents"] == 0 and stats["returns"]["damage_fee_cents"] == 0


def test_return_late_fee_settlement_and_queue_overdue(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = srv.post("/api/reservations", make_body(1, "2026-05-02", "2026-05-04", phone=phone))
    assert created.status == 201, f"创建失败：{created.status} {created.text[:300]}"
    r = detail(created)
    rid, code = r["id"], r["pickup_code"]
    assert r["daily_fee_cents"] == 1800 and r["deposit_cents"] == 12000
    assert _pickup(srv, rid, code, 1).status == 200

    srv.restart(now="2026-05-07T10:00:00+08:00")
    queue = srv.get("/api/desk/queue?date=2026-05-07").json
    item = [x for x in queue["returns"] if x["id"] == rid]
    assert len(item) == 1, f"逾期预订应出现在待归还：{queue['returns']}"
    assert item[0]["overdue_days"] == 3, f"逾期天数应为 3：{item[0]['overdue_days']}"
    assert "pickup_code" not in item[0] or item[0]["pickup_code"] is None, "柜台队列不得返回取件码"
    # 队列 default 日期 = 业务时钟日期；排序按 end_date ASC, id ASC
    default_queue = srv.get("/api/desk/queue").json
    assert default_queue["date"] == "2026-05-07" and [x["id"] for x in default_queue["returns"]] == [1, rid, 2, 3, 4], f"队列顺序不符：{[x['id'] for x in default_queue['returns']]}"

    res = srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 2})
    assert res.status == 200, f"逾期归还应 200：{res.status} {res.text[:300]}"
    stl = res.json["settlement"]
    assert stl["returned_on"] == "2026-05-07" and stl["late_days"] == 3, f"逾期天数不符：{stl}"
    assert stl["late_fee_cents"] == 10800, f"逾期费应为 3×1800×2=10800：{stl['late_fee_cents']}"
    assert stl["refund_cents"] == 1200 and stl["balance_due_cents"] == 0, f"押金结算不符：{stl}"
    rr = detail(res)
    assert rr["late_fee_cents"] == 10800 and rr["refund_cents"] == 1200 and rr["balance_due_cents"] == 0

    stats = srv.get("/api/stats?from=2026-05-07&to=2026-05-07").json
    assert stats["returns"] == {
        "count": 1,
        "rent_fee_cents": 3600,
        "late_fee_cents": 10800,
        "damage_fee_cents": 0,
        "refund_cents": 1200,
        "balance_due_cents": 0,
    }, f"区间结算聚合不符：{stats['returns']}"
    assert stats["current"]["picked_up"] == 4 and stats["current"]["deposits_held_cents"] == 55000, f"当前口径不符：{stats['current']}"
    assert stats["current"]["overdue"] == 3, f"05-07 仍有 3 条种子租借逾期：{stats['current']}"

    after = srv.get("/api/desk/queue?date=2026-05-07").json
    overdue = {x["id"]: x["overdue_days"] for x in after["returns"]}
    assert overdue == {1: 3, 2: 2, 3: 1, 4: 0}, f"归还后队列逾期天数不符：{overdue}"
    # 队列/统计参数校验
    assert_error(srv.get("/api/desk/queue?date=2026-02-30"), 400, "VALIDATION_ERROR", "queue 非法日期")
    assert_error(srv.get("/api/desk/queue?date=2026-5-1"), 400, "VALIDATION_ERROR", "queue 非补零日期")
    assert_error(srv.get("/api/stats?from=2026-01-01&to=2026-05-02"), 400, "VALIDATION_ERROR", "stats 区间 >90 天")
    assert_error(srv.get("/api/stats?from=2026-02-30&to=2026-03-02"), 400, "VALIDATION_ERROR", "stats 非法日期")
    assert_error(srv.get("/api/stats?from=2026-05-02&to=2026-05-01"), 400, "VALIDATION_ERROR", "stats from>to")


def test_return_damaged_fee_and_balance_due(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    # 损坏费超过押金 → 应退 0、补缴差额
    p1 = next_phone()
    r1 = detail(srv.post("/api/reservations", make_body(3, "2026-05-02", "2026-05-04", phone=p1)))
    assert _pickup(srv, r1["id"], r1["pickup_code"], 1).status == 200
    damaged = srv.post(f"/api/reservations/{r1['id']}/return", {"condition": "damaged", "damage_fee_cents": 9000, "expected_version": 2})
    assert damaged.status == 200, f"损坏归还应 200：{damaged.status} {damaged.text[:300]}"
    stl = damaged.json["settlement"]
    assert stl["damage_fee_cents"] == 9000 and stl["deposit_cents"] == 8000, f"损坏结算字段不符：{stl}"
    assert stl["refund_cents"] == 0 and stl["balance_due_cents"] == 1000, f"押金不足应补缴 1000：{stl}"
    rr = detail(damaged)
    assert rr["damage_fee_cents"] == 9000 and rr["refund_cents"] == 0 and rr["balance_due_cents"] == 1000 and rr["version"] == 3

    # 校验矩阵
    p2 = next_phone()
    r2 = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=p2)))
    assert _pickup(srv, r2["id"], r2["pickup_code"], 1).status == 200
    rid = r2["id"]
    bad_payloads = [
        ({"condition": "good", "damage_fee_cents": 500, "expected_version": 2}, "good 带损坏费"),
        ({"condition": "damaged", "expected_version": 2}, "damaged 缺费用"),
        ({"condition": "damaged", "damage_fee_cents": 50, "expected_version": 2}, "damaged 低于 100 分"),
        ({"condition": "damaged", "damage_fee_cents": "abc", "expected_version": 2}, "damaged 非整数"),
        ({"condition": "damaged", "damage_fee_cents": 1000001, "expected_version": 2}, "damaged 超上限"),
        ({"condition": "lost", "expected_version": 2}, "condition 非法"),
    ]
    for payload, label in bad_payloads:
        assert_error(srv.post(f"/api/reservations/{rid}/return", payload), 400, "VALIDATION_ERROR", label)

    # 损坏费 5000 == 押金：应退 0、补缴 0
    ok = srv.post(f"/api/reservations/{rid}/return", {"condition": "damaged", "damage_fee_cents": 5000, "expected_version": 2})
    assert ok.status == 200, f"损坏费=押金应 200：{ok.status} {ok.text[:300]}"
    assert ok.json["settlement"]["refund_cents"] == 0 and ok.json["settlement"]["balance_due_cents"] == 0

    # good + 显式 0 损坏费 → 全额退押金
    p3 = next_phone()
    r3 = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=p3)))
    assert _pickup(srv, r3["id"], r3["pickup_code"], 1).status == 200
    good = srv.post(f"/api/reservations/{r3['id']}/return", {"condition": "good", "damage_fee_cents": 0, "expected_version": 2})
    assert good.status == 200 and good.json["settlement"]["refund_cents"] == 5000 and good.json["settlement"]["balance_due_cents"] == 0, f"完好归还结算不符：{good.text[:300]}"


def test_extend_rules_fees_conflict_and_stale(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    # A) reserved 续期：费用按新增天数累加；上限 14 天；stale 优先
    pa = next_phone()
    a = detail(srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=pa)))
    ext1 = srv.post(f"/api/reservations/{a['id']}/extend", {"new_end_date": "2026-06-14", "expected_version": 1})
    assert ext1.status == 200, f"续期应 200：{ext1.status} {ext1.text[:300]}"
    e1 = detail(ext1)
    assert e1["end_date"] == "2026-06-14" and e1["rent_fee_cents"] == 4000 and e1["version"] == 2, f"续期后字段不符：{e1}"
    assert_error(srv.post(f"/api/reservations/{a['id']}/extend", {"new_end_date": "2026-06-14", "expected_version": 2}), 400, "VALIDATION_ERROR", "续到同一日期")
    ext2 = srv.post(f"/api/reservations/{a['id']}/extend", {"new_end_date": "2026-06-24", "expected_version": 2})
    assert ext2.status == 200, f"续到 14 天整应 200：{ext2.status} {ext2.text[:300]}"
    e2 = detail(ext2)
    assert e2["rent_fee_cents"] == 14000 and e2["version"] == 3, f"14 天续期费用不符：{e2}"
    assert_error(srv.post(f"/api/reservations/{a['id']}/extend", {"new_end_date": "2026-06-25", "expected_version": 3}), 400, "VALIDATION_ERROR", "超过 14 天")
    assert_error(srv.post(f"/api/reservations/{a['id']}/extend", {"new_end_date": "2026-06-24", "expected_version": 1}), 409, "STALE_VERSION", "过期版本续期")
    assert_error(srv.post(f"/api/reservations/{a['id']}/extend", {"new_end_date": "2026-06-24", "expected_version": 3}), 400, "VALIDATION_ERROR", "未延长")
    assert_error(srv.post(f"/api/reservations/{a['id']}/extend", {"expected_version": 3}), 400, "VALIDATION_ERROR", "缺新日期")

    # B) 同单元冲突：R1 [06-28,06-30) 与 R2 [06-30,07-01) 复用 T7-1；R1 续到 07-01 冲突
    pb, pc = next_phone(), next_phone()
    b = detail(srv.post("/api/reservations", make_body(7, "2026-06-28", "2026-06-30", phone=pb)))
    c = detail(srv.post("/api/reservations", make_body(7, "2026-06-30", "2026-07-01", phone=pc)))
    assert b["unit_code"] == c["unit_code"] == "T7-1", f"相邻预订应复用 T7-1：{b['unit_code']}/{c['unit_code']}"
    clash = srv.post(f"/api/reservations/{b['id']}/extend", {"new_end_date": "2026-07-01", "expected_version": 1})
    assert_error(clash, 409, "NO_UNIT_AVAILABLE", "续期撞后续预订")
    unchanged = detail(srv.get(f"/api/reservations/{b['id']}"))
    assert unchanged["end_date"] == "2026-06-30" and unchanged["version"] == 1, "冲突失败不得改动预订"

    # C) picked_up 仍可续期
    pd = next_phone()
    d = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=pd)))
    assert _pickup(srv, d["id"], d["pickup_code"], 1).status == 200
    extd = srv.post(f"/api/reservations/{d['id']}/extend", {"new_end_date": "2026-05-05", "expected_version": 2})
    assert extd.status == 200 and detail(extd)["rent_fee_cents"] == 3000 and detail(extd)["version"] == 3, f"在借续期不符：{extd.text[:300]}"

    # D) cancelled 不可续期
    pe = next_phone()
    e = detail(srv.post("/api/reservations", make_body(8, "2026-06-28", "2026-06-30", phone=pe)))
    assert srv.post(f"/api/reservations/{e['id']}/cancel", {"expected_version": 1}).status == 200
    assert_error(srv.post(f"/api/reservations/{e['id']}/extend", {"new_end_date": "2026-07-01", "expected_version": 2}), 409, "INVALID_STATE", "已取消续期")


def test_cancel_rules_release_and_invalid_states(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    p1 = next_phone()
    r = detail(srv.post("/api/reservations", make_body(8, "2026-06-10", "2026-06-12", phone=p1)))
    rid = r["id"]
    assert srv.get("/api/tools?start=2026-06-10&end=2026-06-12").json["tools"][7]["available_units"] == 0
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 9}), 409, "STALE_VERSION", "过期版本取消")
    cancelled = srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 1})
    assert cancelled.status == 200, f"取消应 200：{cancelled.status} {cancelled.text[:300]}"
    c = detail(cancelled)
    assert c["status"] == "cancelled" and c["version"] == 2
    av = {t["id"]: t["available_units"] for t in srv.get("/api/tools?start=2026-06-10&end=2026-06-12").json["tools"]}
    assert av[8] == 1, "取消后应释放单单元"
    assert_error(srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 2}), 409, "INVALID_STATE", "重复取消")
    assert_error(srv.post(f"/api/reservations/{rid}/pickup", {"pickup_code": r["pickup_code"], "expected_version": 2}), 409, "INVALID_STATE", "取消后取件")
    assert_error(srv.post(f"/api/reservations/{rid}/return", {"condition": "good", "expected_version": 2}), 409, "INVALID_STATE", "取消后归还")
    assert_error(srv.post(f"/api/reservations/{rid}/extend", {"new_end_date": "2026-06-14", "expected_version": 2}), 409, "INVALID_STATE", "取消后续期")
    rebook = srv.post("/api/reservations", make_body(8, "2026-06-10", "2026-06-12", phone=next_phone()))
    assert rebook.status == 201, "取消释放后应可重新预订"

    # picked_up 不可取消
    p2 = next_phone()
    r2 = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=p2)))
    assert _pickup(srv, r2["id"], r2["pickup_code"], 1).status == 200
    assert_error(srv.post(f"/api/reservations/{r2['id']}/cancel", {"expected_version": 2}), 409, "INVALID_STATE", "取件后取消")
