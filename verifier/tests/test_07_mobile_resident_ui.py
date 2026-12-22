"""G7 居民端移动 UI：三档布局、底部抽屉、URL 状态、我的租借（续期/取消/错误/加载更多）、无 JS SSR。"""
from __future__ import annotations

from support import detail, distinct_lefts, make_body, next_phone, no_overflow, open_page, sheet_closed, shot, wait_sheet_closed


def test_mobile_borrow_layout_nav_and_no_overflow(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(390, 844)
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]')
    cards = page.locator('[data-testid="tool-card"]')
    assert cards.count() == 8, f"移动端应渲染 8 张工具卡：{cards.count()}"
    assert len(distinct_lefts(page, '[data-testid="tool-card"]')) == 1, "移动端工具卡应为单列"
    assert page.locator('[data-testid="bottom-nav"]').is_visible(), "≤639px 应显示底部导航"
    assert not page.locator('[data-testid="top-nav"]').is_visible(), "≤639px 应隐藏顶栏导航"
    ok, scroll, width = no_overflow(page)
    assert ok, f"移动端横向溢出：scrollWidth={scroll} > innerWidth={width}"
    h1 = page.locator("h1")
    assert h1.is_visible() and "借用工具" in h1.inner_text(), "缺少可见 h1"
    assert page.locator('[data-testid="nav-borrow"]').get_attribute("aria-current") == "page"
    assert page.locator('[data-testid="nav-mine"]').get_attribute("aria-current") is None
    first = page.locator('[data-testid="tool-card"]').nth(0)
    assert first.get_attribute("data-tool-id") == "1" and first.get_attribute("data-available") == "4", "首卡应为工具 1 / 可借 4"
    fifth = page.locator('[data-testid="tool-card"]').nth(4)
    assert fifth.get_attribute("data-tool-id") == "5" and fifth.get_attribute("data-available") == "3", "工具 5 可借应为 3"
    assert "双人露营帐篷" in fifth.inner_text(), "卡片应展示工具名"
    shot(page, "g7-borrow-mobile")


def test_mobile_reserve_bottom_sheet_and_reservation_flow(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(390, 844)
    phone = next_phone()
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]')
    page.locator('[data-testid="reserve-5"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    page.wait_for_timeout(320)
    sheet = page.locator('[data-testid="reserve-sheet"]')
    box = sheet.bounding_box()
    assert box, "抽屉无几何信息"
    vw, vh = 390, 844
    assert box["width"] >= 0.95 * vw and box["x"] <= 1, f"移动端抽屉应通栏：{box}"
    assert abs((box["y"] + box["height"]) - vh) <= 3, f"移动端抽屉应贴底：bottom={box['y'] + box['height']} vh={vh}"
    assert sheet.get_attribute("role") == "dialog" and sheet.get_attribute("aria-modal") == "true", "抽屉应为模态 dialog"
    assert sheet.get_attribute("aria-label"), "抽屉应有可访问名称"
    inside = page.evaluate("() => { const s = document.querySelector('[data-testid=\"reserve-sheet\"]'); return s.contains(document.activeElement); }")
    assert inside, "打开抽屉后焦点应在抽屉内"
    shot(page, "g7-reserve-sheet")

    page.fill('[data-testid="borrower-name"]', "林小满")
    page.fill('[data-testid="borrower-phone"]', phone)
    page.locator('[data-testid="confirm-reserve"]').click()
    page.wait_for_selector('[data-testid="reserve-success"]', state="visible")
    code = page.locator('[data-testid="success-pickup-code"]').inner_text().strip()
    assert len(code) == 6 and code.isdigit(), f"成功态应显示 6 位取件码：{code!r}"
    shot(page, "g7-reserve-success")

    listed = srv.get(f"/api/reservations?phone={phone}")
    assert listed.status == 200 and len(listed.json["reservations"]) == 1, "预订应已落库"
    r = listed.json["reservations"][0]
    assert r["tool_id"] == 5 and r["start_date"] == "2026-06-10" and r["end_date"] == "2026-06-12", f"预订字段不符：{r}"
    assert r["pickup_code"] == code, "成功态取件码应与 API 一致"
    assert "reserve-success" in page.content()

    page.locator('[data-testid="go-mine"]').click()
    page.wait_for_selector('[data-testid="reservation-card"]')
    card = page.locator('[data-testid="reservation-card"]').first
    assert card.get_attribute("data-reservation-id") == str(r["id"]), "我的租借应展示刚创建的预订"
    assert card.get_attribute("data-status") == "reserved"
    assert page.locator('[data-testid="pickup-code"]').first.inner_text().strip() == code, "我的租借应显示同一取件码"
    ok, scroll, width = no_overflow(page)
    assert ok, f"我的租借移动端横向溢出：{scroll} > {width}"


def test_mobile_search_filter_url_state_and_reload(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(390, 844)
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 8

    page.fill('[data-testid="search-input"]', "帐篷")
    page.select_option('[data-testid="category-filter"]', "outdoor")
    with page.expect_navigation(timeout=10000):
        page.locator('[data-testid="apply-filters"]').click()
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 1, "关键词+分类筛选后应只剩 1 张卡"
    assert page.locator('[data-testid="tool-card"]').first.get_attribute("data-tool-id") == "5"
    url = page.url
    assert "category=outdoor" in url and "start=2026-06-10" in url and "end=2026-06-12" in url, f"筛选状态应进 URL：{url}"
    assert "q=" in url, f"关键词应进 URL：{url}"

    page.reload(wait_until="load")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 1, "刷新后应保留筛选结果"
    assert page.locator('[data-testid="search-input"]').input_value() == "帐篷", "刷新后应回填关键词"
    assert page.locator('[data-testid="category-filter"]').input_value() == "outdoor", "刷新后应回填分类"
    assert page.locator('[data-testid="date-start"]').input_value() == "2026-06-10"

    # 切换分类（清空关键词）→ power 两件
    page.fill('[data-testid="search-input"]', "")
    page.select_option('[data-testid="category-filter"]', "power")
    with page.expect_navigation(timeout=10000):
        page.locator('[data-testid="apply-filters"]').click()
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 2, "power 分类应有 2 件工具"
    ids = {page.locator('[data-testid="tool-card"]').nth(i).get_attribute("data-tool-id") for i in range(2)}
    assert ids == {"1", "2"}, f"power 分类工具不符：{ids}"

    # 后退回到上一筛选结果
    page.go_back(wait_until="load")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 1, "后退应恢复上一筛选结果"
    assert page.locator('[data-testid="search-input"]').input_value() == "帐篷"


def test_mobile_mine_extend_cancel_flow(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    r_a = detail(srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=phone)))
    r_b = detail(srv.post("/api/reservations", make_body(7, "2026-06-20", "2026-06-22", phone=phone)))
    page = make_page(390, 844)
    open_page(page, f"{srv.base}/mine?phone={phone}")
    page.wait_for_selector('[data-testid="reservation-card"]')
    assert page.locator('[data-testid="reservation-card"]').count() == 2
    card_a = page.locator(f'[data-testid="reservation-card"][data-reservation-id="{r_a["id"]}"]')
    card_b = page.locator(f'[data-testid="reservation-card"][data-reservation-id="{r_b["id"]}"]')
    assert card_a.count() == 1 and card_b.count() == 1
    assert card_a.get_attribute("data-status") == "reserved"
    assert card_a.locator('[data-testid="pickup-code"]').inner_text().strip() == r_a["pickup_code"]
    shot(page, "g7-mine-mobile")

    # 续期：移动端底部抽屉 → 成功
    page.locator(f'[data-testid="extend-{r_a["id"]}"]').click()
    page.wait_for_selector('[data-testid="extend-sheet"]', state="visible")
    page.wait_for_timeout(320)
    box = page.locator('[data-testid="extend-sheet"]').bounding_box()
    assert box and abs((box["y"] + box["height"]) - 844) <= 3 and box["width"] >= 0.95 * 390, f"续期抽屉应贴底通栏：{box}"
    page.fill('[data-testid="new-end-date"]', "2026-06-14")
    page.locator('[data-testid="confirm-extend"]').click()
    wait_sheet_closed(page, "extend-sheet")
    page.wait_for_function(
        """(id) => { const el = document.querySelector(`[data-testid="reservation-card"][data-reservation-id="${id}"]`); return el && el.getAttribute('data-end-date') === '2026-06-14'; }""",
        arg=r_a["id"],
    )
    after = detail(srv.get(f"/api/reservations/{r_a['id']}"))
    assert after["end_date"] == "2026-06-14" and after["rent_fee_cents"] == 4000 and after["version"] == 2, f"续期结果不符：{after}"

    # 取消：确认抽屉 → cancelled
    page.locator(f'[data-testid="cancel-{r_b["id"]}"]').click()
    page.wait_for_selector('[data-testid="cancel-sheet"]', state="visible")
    page.locator('[data-testid="confirm-cancel"]').click()
    wait_sheet_closed(page, "cancel-sheet")
    page.wait_for_function(
        """(id) => { const el = document.querySelector(`[data-testid="reservation-card"][data-reservation-id="${id}"]`); return el && el.getAttribute('data-status') === 'cancelled'; }""",
        arg=r_b["id"],
    )
    cancelled = detail(srv.get(f"/api/reservations/{r_b['id']}"))
    assert cancelled["status"] == "cancelled" and cancelled["version"] == 2, f"取消结果不符：{cancelled}"
    assert page.locator(f'[data-testid="cancel-{r_b["id"]}"]').count() == 0, "已取消卡片不应再有取消按钮"


def test_mobile_mine_empty_conflict_error_and_load_more(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(390, 844)

    # 空态 / 手机号提示
    open_page(page, f"{srv.base}/mine?phone={next_phone()}")
    page.wait_for_selector('[data-testid="empty-state"]')
    assert page.locator('[data-testid="empty-state"]').is_visible(), "无记录手机号应显示空态"
    open_page(page, f"{srv.base}/mine")
    page.wait_for_selector('[data-testid="phone-hint"]')
    assert page.locator('[data-testid="phone-hint"]').is_visible(), "未填手机号应显示提示"

    # 续期冲突：R1 [06-28,06-30) 与 R2 [06-30,07-01) 共用 T7-1；R1 续到 07-01 → 409
    p1, p2 = next_phone(), next_phone()
    r1 = detail(srv.post("/api/reservations", make_body(7, "2026-06-28", "2026-06-30", phone=p1)))
    srv.post("/api/reservations", make_body(7, "2026-06-30", "2026-07-01", phone=p2))
    open_page(page, f"{srv.base}/mine?phone={p1}")
    page.wait_for_selector('[data-testid="reservation-card"]')
    page.locator(f'[data-testid="extend-{r1["id"]}"]').click()
    page.wait_for_selector('[data-testid="extend-sheet"]', state="visible")
    page.fill('[data-testid="new-end-date"]', "2026-07-01")
    page.locator('[data-testid="confirm-extend"]').click()
    page.wait_for_selector('[data-testid="extend-error"]', state="visible")
    err = page.locator('[data-testid="extend-error"]')
    assert err.get_attribute("data-code") == "NO_UNIT_AVAILABLE", f"冲突错误码不符：{err.get_attribute('data-code')} / {err.inner_text()}"
    assert err.get_attribute("role") == "alert", "错误提示应为 role=alert"
    assert page.locator('[data-testid="extend-sheet"]').is_visible(), "失败后抽屉应保持打开"
    shot(page, "g7-mine-conflict-error")
    page.keyboard.press("Escape")
    wait_sheet_closed(page, "extend-sheet")
    still = detail(srv.get(f"/api/reservations/{r1['id']}"))
    assert still["end_date"] == "2026-06-30" and still["version"] == 1, "续期冲突后预订不得变化"
    assert page.locator(f'[data-testid="reservation-card"][data-reservation-id="{r1["id"]}"]').get_attribute("data-end-date") == "2026-06-30"

    # 加载更多：12 条 → 首页 10 条 + load-more；点开 → 12 条
    p3 = next_phone()
    ids = []
    for i in range(12):
        res = srv.post("/api/reservations", make_body(8, f"2026-06-{1 + i:02d}", f"2026-06-{2 + i:02d}", phone=p3))
        assert res.status == 201, f"第 {i + 1} 条应创建成功：{res.status} {res.text[:200]}"
        ids.append(detail(res)["id"])
    open_page(page, f"{srv.base}/mine?phone={p3}")
    page.wait_for_selector('[data-testid="reservation-card"]')
    assert page.locator('[data-testid="reservation-card"]').count() == 10, "首页应只渲染 10 条"
    assert page.locator('[data-testid="load-more"]').is_visible(), "has_more 时应显示加载更多"
    page.locator('[data-testid="load-more"]').click()
    page.wait_for_function("() => document.querySelectorAll('[data-testid=\"reservation-card\"]').length === 12", timeout=8000)
    shown = {int(page.locator('[data-testid="reservation-card"]').nth(i).get_attribute("data-reservation-id")) for i in range(12)}
    assert shown == set(ids), f"加载更多应补齐 12 条（去重）：{sorted(shown)}"
    assert page.locator('[data-testid="load-more"]').count() == 0 or not page.locator('[data-testid="load-more"]').is_visible(), "全部加载后不应再显示加载更多"


def test_mobile_ssr_without_javascript_for_resident_pages(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    r = detail(srv.post("/api/reservations", make_body(5, "2026-06-10", "2026-06-12", phone=phone)))
    page = make_page(390, 844, js=False)

    page.goto(f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12&q=%E5%B8%90%E7%AF%B7&category=outdoor", wait_until="load")
    cards = page.locator('[data-testid="tool-card"]')
    assert cards.count() == 1, f"禁用 JS 时筛选结果仍应由 SSR 输出：{cards.count()}"
    assert cards.first.get_attribute("data-tool-id") == "5"
    assert cards.first.get_attribute("data-available") == "2", f"已占用 1 个单元后应显示可借 2：{cards.first.get_attribute('data-available')}"
    assert "双人露营帐篷" in cards.first.inner_text()
    assert page.locator('[data-testid="bottom-nav"]').is_visible(), "无 JS 时底部导航仍应可见"

    page.goto(f"{srv.base}/mine?phone={phone}", wait_until="load")
    page.wait_for_selector('[data-testid="reservation-card"]')
    card = page.locator('[data-testid="reservation-card"]').first
    assert card.get_attribute("data-status") == "reserved"
    assert page.locator('[data-testid="pickup-code"]').first.inner_text().strip() == r["pickup_code"], "无 JS 时取件码仍应 SSR 输出"

    page.goto(f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12", wait_until="load")
    assert page.locator('[data-testid="tool-card"]').count() == 8, "无 JS 时全部工具卡应 SSR 输出"
    page.goto(f"{srv.base}/", wait_until="load")
    page.wait_for_selector('[data-testid="tool-ledger"]')
    assert page.locator('[data-testid="ledger-tool-1"]').count() == 1, "无 JS 时柜台台账仍应 SSR 输出"
