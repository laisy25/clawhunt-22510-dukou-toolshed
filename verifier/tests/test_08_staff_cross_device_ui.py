"""G8 柜台与跨端联动、三档布局、触控目标、URL 深链/后退前进、库存维护与手工登记、队列/结算/统计。"""
from __future__ import annotations

from support import (
    assert_error,
    detail,
    distinct_lefts,
    make_body,
    next_phone,
    no_overflow,
    open_page,
    sheet_closed,
    shot,
    touch_violations,
    wait_sheet_closed,
)


def test_desktop_borrow_grid_top_nav_and_centered_sheet(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(1440, 900)
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 8
    lefts = distinct_lefts(page, '[data-testid="tool-card"]')
    assert len(lefts) >= 3, f"桌面端工具卡应 ≥3 列：lefts={lefts}"
    assert page.locator('[data-testid="top-nav"]').is_visible(), "≥640px 应显示顶栏导航"
    assert not page.locator('[data-testid="bottom-nav"]').is_visible(), "≥640px 应隐藏底部导航"
    assert page.locator('[data-testid="top-nav-borrow"]').get_attribute("aria-current") == "page"
    ok, scroll, width = no_overflow(page)
    assert ok, f"桌面端横向溢出：{scroll} > {width}"
    shot(page, "g8-borrow-desktop")

    page.locator('[data-testid="reserve-8"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    page.wait_for_timeout(320)
    sheet = page.locator('[data-testid="reserve-sheet"]')
    box = sheet.bounding_box()
    vw, vh = 1440, 900
    assert box, "桌面端抽屉无几何信息"
    assert box["x"] >= 20 and box["x"] + box["width"] <= vw - 20, f"桌面端应距视口四边 ≥20px（非通栏）：{box}"
    assert box["y"] >= 20 and box["y"] + box["height"] <= vh - 20, f"桌面端弹层应距视口四边 ≥20px（不贴底/贴顶）：{box}"
    assert box["width"] <= 600, f"桌面端弹层宽度应受约束：{box['width']}"
    assert sheet.get_attribute("role") == "dialog" and sheet.get_attribute("aria-modal") == "true"
    shot(page, "g8-reserve-desktop")

    page.keyboard.press("Escape")
    wait_sheet_closed(page, "reserve-sheet")
    assert "reserve=" not in page.url, f"关闭后 URL 应移除 reserve：{page.url}"
    focused = page.evaluate("document.activeElement && document.activeElement.getAttribute('data-testid')")
    assert focused == "reserve-8", f"Esc 关闭后焦点应回到触发按钮：{focused}"


def test_tablet_borrow_grid_and_reserve_sheet(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(820, 1180)
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 8
    lefts = distinct_lefts(page, '[data-testid="tool-card"]')
    assert len(lefts) >= 2, f"平板端工具卡应 ≥2 列：lefts={lefts}"
    assert page.locator('[data-testid="top-nav"]').is_visible(), "平板端应显示顶栏"
    assert not page.locator('[data-testid="bottom-nav"]').is_visible(), "平板端应隐藏底栏"
    ok, scroll, width = no_overflow(page)
    assert ok, f"平板端横向溢出：{scroll} > {width}"
    shot(page, "g8-borrow-tablet")

    page.locator('[data-testid="reserve-3"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    page.wait_for_timeout(320)
    box = page.locator('[data-testid="reserve-sheet"]').bounding_box()
    assert box and box["x"] > 0 and box["x"] + box["width"] < 820, f"平板弹层不应通栏：{box}"
    assert abs((box["x"] + box["width"] / 2) - 410) <= 40, f"平板弹层应水平居中（容差 40px）：{box}"
    assert box["y"] > 20 and box["y"] + box["height"] < 1160, f"平板弹层不应贴底/贴顶：{box}"
    assert box["width"] <= 600, f"平板弹层应为对话框（非通栏）：{box['width']}"

    phone = next_phone()
    page.fill('[data-testid="borrower-name"]', "周予安")
    page.fill('[data-testid="borrower-phone"]', phone)
    page.locator('[data-testid="confirm-reserve"]').click()
    page.wait_for_selector('[data-testid="reserve-success"]', state="visible")
    code = page.locator('[data-testid="success-pickup-code"]').inner_text().strip()
    assert len(code) == 6 and code.isdigit()
    listed = srv.get(f"/api/reservations?phone={phone}").json["reservations"]
    assert len(listed) == 1 and listed[0]["tool_id"] == 3 and listed[0]["pickup_code"] == code
    page.locator('[data-testid="close-success"]').click()
    wait_sheet_closed(page, "reserve-sheet")
    assert "reserve=" not in page.url


def test_touch_targets_and_overflow_on_all_pages_mobile(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    detail(srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=phone)))
    paths = [
        ("borrow", "/borrow?start=2026-06-10&end=2026-06-12", '[data-testid="tool-card"]'),
        ("mine", f"/mine?phone={phone}", '[data-testid="reservation-card"]'),
        ("desk", "/", '[data-testid="tool-ledger"]'),
    ]
    for width, height in ((390, 844), (360, 800)):
        page = make_page(width, height)
        for name, path, ready in paths:
            open_page(page, f"{srv.base}{path}")
            page.wait_for_selector(ready)
            ok, scroll, vw = no_overflow(page)
            assert ok, f"{name} 在 {width}px 横向溢出：scrollWidth={scroll} > {vw}"
            if width == 390:
                bad = touch_violations(page)
                assert not bad, f"{name} 在 390px 存在 <44px 触控目标：{bad[:6]}"
                shot(page, f"g8-mobile-{name}")


def test_url_deep_link_back_forward_and_reload(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(1440, 900)
    base = f"{srv.base}/borrow?q=%E5%B8%90%E7%AF%B7&category=outdoor&start=2026-06-10&end=2026-06-12"
    open_page(page, base)
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator('[data-testid="tool-card"]').count() == 1
    assert page.locator('[data-testid="search-input"]').input_value() == "帐篷"
    assert page.locator('[data-testid="category-filter"]').input_value() == "outdoor"

    # 打开抽屉（push）→ 后退关闭 → 前进重开
    page.locator('[data-testid="reserve-5"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    assert "reserve=5" in page.url, f"打开抽屉应写入 URL：{page.url}"
    assert "双人露营帐篷" in page.locator('[data-testid="reserve-sheet"]').inner_text()
    page.go_back()
    wait_sheet_closed(page, "reserve-sheet")
    assert "reserve=" not in page.url, f"后退后 URL 应移除 reserve：{page.url}"
    assert page.locator('[data-testid="tool-card"]').count() == 1, "后退后筛选结果应保留"
    page.go_forward()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    assert "reserve=5" in page.url, f"前进后应恢复 reserve：{page.url}"

    # 关闭按钮：replaceState 去掉 reserve，保留筛选；刷新后不再弹层
    page.locator('[data-testid="close-sheet"]').click()
    wait_sheet_closed(page, "reserve-sheet")
    assert "reserve=" not in page.url and "category=outdoor" in page.url, f"关闭后应保留筛选：{page.url}"
    page.reload(wait_until="load")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert sheet_closed(page, "reserve-sheet"), "刷新后不应自动打开抽屉"
    assert page.locator('[data-testid="tool-card"]').count() == 1

    # 深链直接带 reserve：SSR 后即打开；刷新仍打开
    deep = f"{base}&reserve=5"
    open_page(page, deep)
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    assert page.locator('[data-testid="tool-card"]').count() == 1
    page.reload(wait_until="load")
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    assert "双人露营帐篷" in page.locator('[data-testid="reserve-sheet"]').inner_text()
    page.locator('[data-testid="close-sheet"]').click()
    wait_sheet_closed(page, "reserve-sheet")
    assert "reserve=" not in page.url and "q=" in page.url and "category=outdoor" in page.url, f"关闭深链抽屉后 URL 不符：{page.url}"


def test_cross_device_resident_staff_resident_flow(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    mobile = make_page(390, 844)
    tablet = make_page(820, 1180)
    desktop = make_page(1440, 900)

    # ① 手机：居民预订并拿到取件码
    open_page(mobile, f"{srv.base}/borrow?start=2026-05-02&end=2026-05-04")
    mobile.wait_for_selector('[data-testid="tool-card"]')
    mobile.locator('[data-testid="reserve-8"]').click()
    mobile.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    mobile.fill('[data-testid="borrower-name"]', "林小满")
    mobile.fill('[data-testid="borrower-phone"]', phone)
    mobile.locator('[data-testid="confirm-reserve"]').click()
    mobile.wait_for_selector('[data-testid="reserve-success"]', state="visible")
    code = mobile.locator('[data-testid="success-pickup-code"]').inner_text().strip()
    assert len(code) == 6 and code.isdigit()
    mobile.locator('[data-testid="go-mine"]').click()
    mobile.wait_for_selector('[data-testid="reservation-card"]')
    assert mobile.locator('[data-testid="pickup-code"]').first.inner_text().strip() == code
    rid = int(mobile.locator('[data-testid="reservation-card"]').first.get_attribute("data-reservation-id"))

    # ② 平板柜台：队列可见、页面不泄露取件码；错码拒绝 → 正确码取件
    open_page(tablet, f"{srv.base}/")
    tablet.wait_for_selector('[data-testid="pickup-row"]')
    assert tablet.locator(f'[data-testid="pickup-row"][data-reservation-id="{rid}"]').count() == 1, "柜台待取件队列应出现该预订"
    assert code not in tablet.content(), "柜台页面不得泄露取件码"
    tablet.locator(f'[data-testid="pickup-{rid}"]').click()
    tablet.wait_for_selector('[data-testid="pickup-sheet"]', state="visible")
    tablet.fill('[data-testid="pickup-code-input"]', "000000")
    tablet.locator('[data-testid="confirm-pickup"]').click()
    tablet.wait_for_selector('[data-testid="pickup-error"]', state="visible")
    assert tablet.locator('[data-testid="pickup-error"]').get_attribute("data-code") == "INVALID_PICKUP_CODE"
    tablet.fill('[data-testid="pickup-code-input"]', code)
    tablet.locator('[data-testid="confirm-pickup"]').click()
    wait_sheet_closed(tablet, "pickup-sheet")
    tablet.wait_for_selector(f'[data-testid="return-row"][data-reservation-id="{rid}"]')
    assert tablet.locator(f'[data-testid="pickup-row"][data-reservation-id="{rid}"]').count() == 0, "取件后应移出待取件"
    picked = detail(srv.get(f"/api/reservations/{rid}"))
    assert picked["status"] == "picked_up" and picked["picked_up_on"] == "2026-05-02"

    # ③ 换日（05-05，逾期 1 天）：桌面端归还，损坏费 40 元 → 结算
    srv.restart(now="2026-05-05T10:00:00+08:00")
    open_page(tablet, f"{srv.base}/")
    tablet.wait_for_selector(f'[data-testid="return-row"][data-reservation-id="{rid}"]')
    row = tablet.locator(f'[data-testid="return-row"][data-reservation-id="{rid}"]')
    assert row.get_attribute("data-overdue-days") == "1", f"逾期天数应为 1：{row.get_attribute('data-overdue-days')}"
    open_page(desktop, f"{srv.base}/")
    desktop.wait_for_selector(f'[data-testid="return-{rid}"]')
    desktop.locator(f'[data-testid="return-{rid}"]').click()
    desktop.wait_for_selector('[data-testid="return-sheet"]', state="visible")
    desktop.select_option('[data-testid="return-condition"]', "damaged")
    desktop.fill('[data-testid="damage-fee-input"]', "40")
    desktop.locator('[data-testid="confirm-return"]').click()
    desktop.wait_for_selector('[data-testid="settlement-banner"]', state="visible")
    banner = desktop.locator('[data-testid="settlement-banner"]')
    # 日租金 2800：逾期 1 天=5600；损坏 4000；押金 18000 → 应退 8400、补缴 0
    assert banner.get_attribute("data-returned-on") == "2026-05-05", f"data-returned-on 不符：{banner.get_attribute('data-returned-on')}"
    assert banner.get_attribute("data-late-days") == "1", f"late-days 不符：{banner.get_attribute('data-late-days')}"
    assert banner.get_attribute("data-late-fee-cents") == "5600"
    assert banner.get_attribute("data-damage-fee-cents") == "4000"
    assert banner.get_attribute("data-deposit-cents") == "18000"
    assert banner.get_attribute("data-refund-cents") == "8400"
    assert banner.get_attribute("data-balance-due-cents") == "0"
    shot(desktop, "g8-desktop-settlement")
    desktop.wait_for_selector(f'[data-testid="return-row"][data-reservation-id="{rid}"]', state="detached")

    # ④ 手机端刷新「我的租借」：已归还、无取件码、显示退款
    mobile.goto(f"{srv.base}/mine?phone={phone}", wait_until="load")
    mobile.wait_for_selector('[data-testid="reservation-card"]')
    card = mobile.locator(f'[data-testid="reservation-card"][data-reservation-id="{rid}"]')
    assert card.get_attribute("data-status") == "returned", f"手机端状态应为已归还：{card.get_attribute('data-status')}"
    assert card.locator('[data-testid="pickup-code"]').count() == 0, "已归还卡片不应再显示取件码"
    assert "84" in card.inner_text(), f"已归还卡片应展示应退金额（数字 84，文案/格式自定）：{card.inner_text()}"
    shot(mobile, "g8-mobile-returned")

    # ⑤ API 终态
    final = detail(srv.get(f"/api/reservations/{rid}"))
    assert final["status"] == "returned" and final["version"] == 3, f"终态版本不符：{final['version']}"
    assert (final["late_fee_cents"], final["damage_fee_cents"], final["refund_cents"], final["balance_due_cents"]) == (5600, 4000, 8400, 0)
    assert final["returned_on"] == "2026-05-05"


def test_staff_inventory_maintenance_and_manual_rental_form(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(1440, 900)
    open_page(page, f"{srv.base}/")
    page.wait_for_selector('[data-testid="ledger-tool-1"]')
    assert page.locator('[data-testid^="ledger-tool-"]').count() == 8, "台账应列出 8 件工具"
    assert page.locator('[data-testid="unit-chip"]').count() == 19, "单元应展开为 19 个"
    assert page.locator('[data-testid="manual-rental-form"]').is_visible(), "v1 手工登记表单应保留"

    # 维护开关：单元 17（T7-1）转维护 → 可借减少；恢复后回升
    page.locator('[data-testid="toggle-unit-17"]').click()
    page.wait_for_function(
        """() => { const el = document.querySelector('[data-testid="unit-chip"][data-unit-id="17"]'); return el && el.getAttribute('data-status') === 'maintenance'; }"""
    )
    units = {u["id"]: u for u in srv.get("/api/units").json["units"]}
    assert units[17]["status"] == "maintenance"
    av = {t["id"]: t["available_units"] for t in srv.get("/api/tools?start=2026-07-01&end=2026-07-03").json["tools"]}
    assert av[7] == 1, f"转维护后可借应降为 1：{av}"
    page.locator('[data-testid="toggle-unit-17"]').click()
    page.wait_for_function(
        """() => { const el = document.querySelector('[data-testid="unit-chip"][data-unit-id="17"]'); return el && el.getAttribute('data-status') === 'available'; }"""
    )
    av = {t["id"]: t["available_units"] for t in srv.get("/api/tools?start=2026-07-01&end=2026-07-03").json["tools"]}
    assert av[7] == 2, f"恢复可借后可借应为 2：{av}"

    # 手工登记：默认工具 7，未来日期；成功后租借记录 +1（6 → 7）
    assert page.locator('[data-testid="rental-row"]').count() == 6, "种子应有 6 条租借记录"
    phone = next_phone()
    page.fill('[data-testid="manual-borrower-name"]', "手填甲")
    page.fill('[data-testid="manual-borrower-phone"]', phone)
    page.locator('[data-testid="manual-submit"]').click()
    page.wait_for_selector('[data-testid="manual-result"][data-code="OK"]', state="visible")
    page.wait_for_function("() => document.querySelectorAll('[data-testid=\"rental-row\"]').length === 7", timeout=8000)
    rows = srv.get(f"/api/reservations?phone={phone}").json["reservations"]
    assert len(rows) == 1 and rows[0]["status"] == "picked_up", f"手工登记应生成 picked_up 预订：{rows}"
    manual = rows[0]
    assert manual["tool_id"] == 7 and manual["picked_up_on"] == "2026-05-02", f"手工登记字段不符：{manual}"
    assert (manual["start_date"], manual["end_date"]) == ("2026-05-09", "2026-05-11"), f"默认日期应为今天+7/+9：{manual['start_date']}→{manual['end_date']}"

    # 手工登记校验失败：坏手机号 → VALIDATION_ERROR，不新增
    page.fill('[data-testid="manual-borrower-name"]', "坏手机")
    page.fill('[data-testid="manual-borrower-phone"]', "123")
    page.locator('[data-testid="manual-submit"]').click()
    page.wait_for_selector('[data-testid="manual-result"][data-code="VALIDATION_ERROR"]', state="visible")
    assert page.locator('[data-testid="rental-row"]').count() == 7, "校验失败不得新增租借记录"

    # v1 归还按钮（记录行内）仍可用
    page.locator(f'[data-testid="rental-return-{manual["id"]}"]').click()
    page.wait_for_selector(f'[data-testid="rental-row"][data-rental-id="{manual["id"]}"][data-status="returned"]', timeout=8000)
    after = detail(srv.get(f"/api/reservations/{manual['id']}"))
    assert after["status"] == "returned" and after["returned_on"] == "2026-05-02", f"v1 归还后字段不符：{after}"


def test_staff_queue_settlement_and_ops_stats(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(1440, 900)
    open_page(page, f"{srv.base}/")
    page.wait_for_selector('[data-testid="return-row"]')
    assert page.locator('[data-testid="return-row"]').count() == 4, "种子应有 4 条待归还"
    assert page.locator('[data-testid="pickup-row"]').count() == 0, "种子没有待取件"
    ids = [page.locator('[data-testid="return-row"]').nth(i).get_attribute("data-reservation-id") for i in range(4)]
    assert ids == ["1", "2", "3", "4"], f"待归还应按 end_date 升序：{ids}"

    # 统计：全部 10 个 data-value 与 API 一致
    stats = srv.get("/api/stats?from=2026-05-02&to=2026-05-02").json
    expected = {
        "stat-returns-count": stats["returns"]["count"],
        "stat-rent-fee": stats["returns"]["rent_fee_cents"],
        "stat-late-fee": stats["returns"]["late_fee_cents"],
        "stat-damage-fee": stats["returns"]["damage_fee_cents"],
        "stat-refund": stats["returns"]["refund_cents"],
        "stat-balance-due": stats["returns"]["balance_due_cents"],
        "stat-reserved": stats["current"]["reserved"],
        "stat-picked-up": stats["current"]["picked_up"],
        "stat-overdue": stats["current"]["overdue"],
        "stat-deposits-held": stats["current"]["deposits_held_cents"],
    }
    for testid, value in expected.items():
        got = page.locator(f'[data-testid="{testid}"]').get_attribute("data-value")
        assert got == str(value), f"{testid} 应显示 {value}，实际 {got}"

    # 归还种子 #4（工具 2，押金 15000，应还 05-07，当日完好/损坏均不逾期）：损坏费 35 元 = 3500 → 退 11500
    page.locator('[data-testid="return-4"]').click()
    page.wait_for_selector('[data-testid="return-sheet"]', state="visible")
    page.select_option('[data-testid="return-condition"]', "damaged")
    page.fill('[data-testid="damage-fee-input"]', "35")
    page.locator('[data-testid="confirm-return"]').click()
    page.wait_for_selector('[data-testid="settlement-banner"]', state="visible")
    banner = page.locator('[data-testid="settlement-banner"]')
    assert banner.get_attribute("data-reservation-id") == "4"
    assert banner.get_attribute("data-late-days") == "0"
    assert banner.get_attribute("data-late-fee-cents") == "0"
    assert banner.get_attribute("data-damage-fee-cents") == "3500"
    assert banner.get_attribute("data-deposit-cents") == "15000"
    assert banner.get_attribute("data-refund-cents") == "11500"
    assert banner.get_attribute("data-balance-due-cents") == "0"
    page.wait_for_function("() => document.querySelectorAll('[data-testid=\"return-row\"]').length === 3", timeout=8000)

    stats2 = srv.get("/api/stats?from=2026-05-02&to=2026-05-02").json
    assert stats2["returns"] == {
        "count": 1,
        "rent_fee_cents": 6600,
        "late_fee_cents": 0,
        "damage_fee_cents": 3500,
        "refund_cents": 11500,
        "balance_due_cents": 0,
    }, f"归还后区间聚合不符：{stats2['returns']}"
    assert stats2["current"] == {"reserved": 0, "picked_up": 3, "overdue": 0, "deposits_held_cents": 40000}, f"归还后当前口径不符：{stats2['current']}"
    page.wait_for_function(
        """() => { const g = (id) => { const el = document.querySelector(`[data-testid="${id}"]`); return el ? el.getAttribute('data-value') : null; }; return g('stat-returns-count') === '1' && g('stat-damage-fee') === '3500' && g('stat-refund') === '11500' && g('stat-picked-up') === '3' && g('stat-deposits-held') === '40000'; }""",
        timeout=8000,
    )

    # 新建预订（当日窗口）→ 刷新后进入待取件 → 用取件码核验 → 进入待归还；统计同步
    phone = next_phone()
    created = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=phone)))
    page.reload(wait_until="load")
    page.wait_for_selector(f'[data-testid="pickup-row"][data-reservation-id="{created["id"]}"]')
    assert page.locator('[data-testid="pickup-row"]').count() == 1
    page.locator(f'[data-testid="pickup-{created["id"]}"]').click()
    page.wait_for_selector('[data-testid="pickup-sheet"]', state="visible")
    page.fill('[data-testid="pickup-code-input"]', created["pickup_code"])
    page.locator('[data-testid="confirm-pickup"]').click()
    wait_sheet_closed(page, "pickup-sheet")
    page.wait_for_function("() => document.querySelectorAll('[data-testid=\"pickup-row\"]').length === 0", timeout=8000)
    page.wait_for_function("() => document.querySelectorAll('[data-testid=\"return-row\"]').length === 4", timeout=8000)
    picked = detail(srv.get(f"/api/reservations/{created['id']}"))
    assert picked["status"] == "picked_up" and picked["picked_up_on"] == "2026-05-02" and picked["version"] == 2
    page.wait_for_function(
        """() => { const g = (id) => { const el = document.querySelector(`[data-testid="${id}"]`); return el ? el.getAttribute('data-value') : null; }; return g('stat-picked-up') === '4' && g('stat-deposits-held') === '45000' && g('stat-reserved') === '0'; }""",
        timeout=8000,
    )
