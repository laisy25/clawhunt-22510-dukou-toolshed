"""G2 目录、筛选与可借查询：q/category 过滤、半开区间 [start, end) 可借数、维护单元、校验。"""
from __future__ import annotations

from support import available_map, assert_error, detail, make_body, next_phone, tool_map


def test_catalog_filters_by_keyword_and_category(make_server):
    srv = make_server()
    all_res = srv.get("/api/tools")
    assert all_res.status == 200
    assert all_res.json["categories"] == ["power", "outdoor", "home"], f"categories 字段不符：{all_res.json.get('categories')}"
    assert all("available_units" not in t for t in all_res.json["tools"]), "未带日期时不应返回 available_units"

    def ids(query: str):
        res = srv.get(f"/api/tools{query}")
        assert res.status == 200, f"GET /api/tools{query} -> {res.status} {res.text[:200]}"
        return [t["id"] for t in res.json["tools"]]

    assert ids("?q=帐篷") == [5], "关键词 帐篷 应命中工具 5"
    assert ids("?q=清洗") == [8], "关键词 清洗 应命中工具 8"
    assert ids("?q=" + "%E7%94%B5%E9%92%BB") == [1], "关键词 电钻 应命中工具 1"
    assert ids("?q=不存在") == [], "无匹配关键词应返回空数组"
    assert ids("?category=power") == [1, 2], "power 分类应为 [1,2]"
    assert ids("?category=outdoor") == [5, 6], "outdoor 分类应为 [5,6]"
    assert ids("?category=home") == [3, 4, 7, 8], "home 分类应为 [3,4,7,8]"
    assert ids("?category=unknown") == [], "未知分类应返回空数组"
    assert ids("?q=梯&category=home") == [3], "q+category 组合过滤不符"
    assert ids("?q=梯&category=power") == [], "q 与 category 同时不匹配应为空"
    # 过滤不影响日期可借字段
    res = srv.get("/api/tools?category=outdoor&start=2026-06-10&end=2026-06-12")
    got = {t["id"]: t["available_units"] for t in res.json["tools"]}
    assert got == {5: 3, 6: 2}, f"分类 + 日期可借数不符：{got}"


def test_availability_matches_seed_and_half_open_range(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    # 种子：R1 tool1 [05-01,05-04) picked_up；R2 tool3 [05-02,05-05)；R3 tool5 [05-03,05-06)；R4 tool2 [05-04,05-07)
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-04")) == {
        1: 3,
        2: 2,
        3: 2,
        4: 2,
        5: 2,
        6: 2,
        7: 2,
        8: 1,
    }, "[05-02,05-04) 可借数不符（R4 从 05-04 开始，不应阻塞）"
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-05")) == {
        1: 3,
        2: 1,
        3: 2,
        4: 2,
        5: 2,
        6: 2,
        7: 2,
        8: 1,
    }, "[05-02,05-05) 可借数不符（R4 应阻塞 tool2）"
    assert available_map(srv.get("/api/tools?start=2026-05-04&end=2026-05-06")) == {
        1: 4,
        2: 1,
        3: 2,
        4: 2,
        5: 2,
        6: 2,
        7: 2,
        8: 1,
    }, "[05-04,05-06) 可借数不符（半开区间：R1 结束于 05-04 不阻塞）"
    # 已归还的 R5 tool1 [04-20,04-22) 不阻塞
    av = available_map(srv.get("/api/tools?start=2026-04-20&end=2026-04-22"))
    assert av[1] == 4, f"已归还记录不应阻塞 tool1：{av}"
    # 未来窗口：全部归还后可借满
    av = available_map(srv.get("/api/tools?start=2026-06-10&end=2026-06-12"))
    assert av == {1: 4, 2: 2, 3: 3, 4: 2, 5: 3, 6: 2, 7: 2, 8: 1}, f"未来窗口应全量可借：{av}"


def test_availability_validation_errors(make_server):
    srv = make_server()
    cases = [
        "?start=2026-06-10",
        "?end=2026-06-12",
        "?start=2026-02-30&end=2026-03-02",
        "?start=2026-06-10&end=2026-06-10",
        "?start=2026-06-12&end=2026-06-10",
        "?start=2026-06-01&end=2026-07-03",
        "?start=13-06-01&end=13-06-03",
    ]
    for query in cases:
        assert_error(srv.get(f"/api/tools{query}"), 400, "VALIDATION_ERROR", f"非法查询 {query}")
    # 31 天整（含端点）合法
    ok = srv.get("/api/tools?start=2026-06-01&end=2026-07-02")
    assert ok.status == 200, f"31 天区间应合法：{ok.status} {ok.text[:200]}"
    assert len(ok.json["tools"]) == 8


def test_returned_and_cancelled_release_units(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    assert available_map(srv.get("/api/tools?start=2026-06-10&end=2026-06-12"))[8] == 1

    created = srv.post("/api/reservations", make_body(8, "2026-06-10", "2026-06-12", phone=phone))
    assert created.status == 201, f"创建失败：{created.status} {created.text[:300]}"
    rid = detail(created)["id"]
    assert available_map(srv.get("/api/tools?start=2026-06-10&end=2026-06-12"))[8] == 0, "reserved 应占用可借单元"

    cancelled = srv.post(f"/api/reservations/{rid}/cancel", {"expected_version": 1})
    assert cancelled.status == 200 and detail(cancelled)["status"] == "cancelled"
    assert available_map(srv.get("/api/tools?start=2026-06-10&end=2026-06-12"))[8] == 1, "cancelled 应释放单元"

    # picked_up 阻塞；returned 释放（用 05-02 窗口，时钟当天可取件）
    phone2 = next_phone()
    created2 = srv.post("/api/reservations", make_body(8, "2026-05-02", "2026-05-04", phone=phone2))
    assert created2.status == 201, f"第二次创建失败：{created2.status} {created2.text[:300]}"
    r2 = detail(created2)
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-04"))[8] == 0, "reserved 应阻塞当天窗口"
    picked = srv.post(f"/api/reservations/{r2['id']}/pickup", {"pickup_code": r2["pickup_code"], "expected_version": 1})
    assert picked.status == 200 and detail(picked)["status"] == "picked_up"
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-04"))[8] == 0, "picked_up 应继续阻塞"
    returned = srv.post(f"/api/reservations/{r2['id']}/return", {"condition": "good", "expected_version": 2})
    assert returned.status == 200 and detail(returned)["status"] == "returned"
    assert available_map(srv.get("/api/tools?start=2026-05-02&end=2026-05-04"))[8] == 1, "returned 应释放单元"


def test_maintenance_units_reduce_availability_and_in_use_guard(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    units = srv.get("/api/units")
    assert units.status == 200 and len(units.json["units"]) == 19, f"应展开 19 个单元：{units.text[:200]}"
    u17 = [u for u in units.json["units"] if u["id"] == 17][0]
    assert u17["code"] == "T7-1" and u17["tool_id"] == 7 and u17["status"] == "available", f"单元 17 字段不符：{u17}"

    assert available_map(srv.get("/api/tools?start=2026-07-01&end=2026-07-03"))[7] == 2
    on = srv.post("/api/units/17/maintenance", {"maintenance": True})
    assert on.status == 200 and on.json["unit"]["status"] == "maintenance", f"转维护失败：{on.status} {on.text[:200]}"
    assert available_map(srv.get("/api/tools?start=2026-07-01&end=2026-07-03"))[7] == 1, "维护单元不应计入可借"
    again = srv.post("/api/units/17/maintenance", {"maintenance": True})
    assert again.status == 200 and again.json["unit"]["status"] == "maintenance", "重复转维护应幂等"

    phone = next_phone()
    created = srv.post("/api/reservations", make_body(7, "2026-07-01", "2026-07-03", phone=phone))
    assert created.status == 201, f"维护后仍应可借：{created.status} {created.text[:300]}"
    res = detail(created)
    assert res["unit_code"] == "T7-2", f"应分配到唯一可用单元 T7-2：{res['unit_code']}"
    assert res["unit_id"] == 18

    in_use = srv.post("/api/units/18/maintenance", {"maintenance": True})
    assert_error(in_use, 409, "UNIT_IN_USE", "有在办预订的单元转维护")

    back = srv.post("/api/units/17/maintenance", {"maintenance": False})
    assert back.status == 200 and back.json["unit"]["status"] == "available"
    assert available_map(srv.get("/api/tools?start=2026-07-01&end=2026-07-03"))[7] == 1, "恢复单元 17 后可借数应为 1（单元 18 仍被预订占用）"
    cancelled = srv.post(f"/api/reservations/{res['id']}/cancel", {"expected_version": 1})
    assert cancelled.status == 200, f"取消预订失败：{cancelled.status} {cancelled.text[:200]}"
    assert available_map(srv.get("/api/tools?start=2026-07-01&end=2026-07-03"))[7] == 2, "取消占用后应恢复 2 个可借单元"

    assert_error(srv.post("/api/units/9999/maintenance", {"maintenance": True}), 404, "NOT_FOUND", "未知单元")
    assert_error(srv.post("/api/units/17/maintenance", {"maintenance": "yes"}), 400, "VALIDATION_ERROR", "maintenance 非布尔")
    assert_error(srv.post("/api/units/17/maintenance", {}), 400, "VALIDATION_ERROR", "缺 maintenance")


def test_adjacent_and_overlapping_reservations_affect_availability(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    p1, p2, p3, p4 = next_phone(), next_phone(), next_phone(), next_phone()
    r1 = srv.post("/api/reservations", make_body(8, "2026-06-10", "2026-06-12", phone=p1))
    assert r1.status == 201, f"首个预订应成功：{r1.status} {r1.text[:200]}"
    rid1 = detail(r1)["id"]

    assert available_map(srv.get("/api/tools?start=2026-06-11&end=2026-06-13"))[8] == 0, "重叠区间应无可用单元"
    assert available_map(srv.get("/api/tools?start=2026-06-12&end=2026-06-14"))[8] == 1, "紧邻区间应仍可借"

    overlap = srv.post("/api/reservations", make_body(8, "2026-06-11", "2026-06-13", phone=p2))
    assert_error(overlap, 409, "NO_UNIT_AVAILABLE", "重叠区间抢同一单元")

    after = srv.post("/api/reservations", make_body(8, "2026-06-12", "2026-06-14", phone=p3))
    assert after.status == 201, f"后相邻区间应成功：{after.status} {after.text[:200]}"
    before = srv.post("/api/reservations", make_body(8, "2026-06-09", "2026-06-10", phone=p4))
    assert before.status == 201, f"前相邻区间应成功：{before.status} {before.text[:300]}"
    # 相邻可共用同一单元
    assert detail(after)["unit_id"] == detail(before)["unit_id"] == detail(r1)["unit_id"], "相邻预订应复用同一单元（efficient packing）"
    assert available_map(srv.get("/api/tools?start=2026-06-09&end=2026-06-11"))[8] == 0
    # 仅 3 条预订（不含被拒的 overlap）
    assert len(srv.get(f"/api/reservations?phone={p2}").json["reservations"]) == 0, "被拒请求不得落库"
    assert len(srv.get(f"/api/reservations?phone={p1}").json["reservations"]) == 1
