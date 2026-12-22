"""G9 SSR、零外链、交互时延、CLS、无障碍/减少动效与取件码防泄露。"""
from __future__ import annotations

import time

from support import detail, make_body, next_phone, open_page, sheet_closed, shot, wait_sheet_closed


def _parse_durations(text: str) -> list[float]:
    out = []
    for part in str(text).split(","):
        p = part.strip()
        try:
            if p.endswith("ms"):
                out.append(float(p[:-2]) / 1000.0)
            elif p.endswith("s"):
                out.append(float(p[:-1]))
        except ValueError:
            pass
    return out


def test_ssr_html_contains_required_content_without_js(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-04", phone=phone)))
    code = created["pickup_code"]

    borrow = srv.get("/borrow?start=2026-06-10&end=2026-06-12&q=%E5%B8%90%E7%AF%B7&category=outdoor")
    assert borrow.status == 200, f"GET /borrow -> {borrow.status}"
    html = borrow.text
    assert html.count('data-testid="tool-card"') == 1, "SSR 筛选后应只输出 1 张工具卡"
    assert "双人露营帐篷" in html and 'data-available="3"' in html and 'data-tool-id="5"' in html, "SSR 工具卡应包含名称与可借属性"
    assert 'data-testid="bottom-nav"' in html and 'data-testid="top-nav"' in html, "SSR 应输出两套导航"

    all_borrow = srv.get("/borrow?start=2026-06-10&end=2026-06-12").text
    assert all_borrow.count('data-testid="tool-card"') == 8, "SSR 默认应输出 8 张工具卡"
    for name in ("充电式电钻", "角磨机", "折叠人字梯", "家用缝纫机", "双人露营帐篷", "户外移动电源", "手推搬运车", "高压清洗机"):
        assert name in all_borrow, f"SSR 缺少工具 {name}"

    desk = srv.get("/").text
    for needle in (
        'data-testid="tool-ledger"',
        'data-testid="manual-rental-form"',
        'data-testid="ledger-tool-8"',
        'data-testid="pickup-row"',
        'data-testid="return-row"',
        f'data-reservation-id="{created["id"]}"',
        phone,
    ):
        assert needle in desk, f"柜台 SSR 缺少 {needle}"
    assert code not in desk, "柜台 SSR 不得包含取件码"

    mine = srv.get(f"/mine?phone={phone}").text
    assert 'data-testid="reservation-card"' in mine and 'data-testid="pickup-code"' in mine, "我的租借 SSR 应输出卡片与取件码"
    assert code in mine, "我的租借 SSR 应包含取件码"
    assert 'data-testid="empty-state"' in srv.get(f"/mine?phone={next_phone()}").text, "无记录应 SSR 空态"
    assert 'data-testid="phone-hint"' in srv.get("/mine").text, "未填手机号应 SSR 提示"


def test_zero_external_requests_and_no_console_errors(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(1440, 900)
    external: list[str] = []
    console_errors: list[str] = []
    bad_responses: list[tuple[int, str]] = []

    def on_request(req):
        url = req.url
        if url.startswith(srv.base) or url.startswith("data:") or url.startswith("blob:"):
            return
        external.append(url)

    page.on("request", on_request)
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR {err}"))
    page.on("response", lambda res: bad_responses.append((res.status, res.url)) if res.status >= 400 else None)

    phone = next_phone()
    open_page(page, f"{srv.base}/borrow?start=2026-05-02&end=2026-05-04")
    page.wait_for_selector('[data-testid="tool-card"]')
    page.locator('[data-testid="reserve-8"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    page.fill('[data-testid="borrower-name"]', "零外链")
    page.fill('[data-testid="borrower-phone"]', phone)
    page.locator('[data-testid="confirm-reserve"]').click()
    page.wait_for_selector('[data-testid="reserve-success"]', state="visible")
    page.locator('[data-testid="go-mine"]').click()
    page.wait_for_selector('[data-testid="reservation-card"]')
    open_page(page, f"{srv.base}/")
    page.wait_for_selector('[data-testid="ledger-tool-1"]')
    page.wait_for_timeout(400)

    assert not external, f"出现外部请求（应为零外链/零外部字体）：{external[:5]}"
    assert not bad_responses, f"出现 4xx/5xx 资源响应：{bad_responses[:5]}"
    assert not console_errors, f"出现控制台错误：{console_errors[:5]}"


def test_interaction_latency_budgets(make_server, make_page):
    """交互时延预算：每项 < 1.5s。为抵抗瞬时 CPU 负载尖峰，可重复项取两次较小值；
    fill 前等水合并校验输入值，避免 Svelte 水合回填覆盖用户输入造成假阴性。"""
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(390, 844)
    phone = next_phone()
    phone2 = next_phone()
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]', timeout=20000)

    def open_sheet_timed():
        t0 = time.perf_counter()
        page.locator('[data-testid="reserve-7"]').click()
        page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible", timeout=15000)
        return time.perf_counter() - t0

    t_open_1 = open_sheet_timed()
    page.keyboard.press("Escape")
    wait_sheet_closed(page, "reserve-sheet")
    t_open_2 = open_sheet_timed()
    t_sheet = min(t_open_1, t_open_2)

    page.fill('[data-testid="borrower-name"]', "时延甲")
    page.fill('[data-testid="borrower-phone"]', phone)
    t0 = time.perf_counter()
    page.locator('[data-testid="confirm-reserve"]').click()
    page.wait_for_selector('[data-testid="reserve-success"]', state="visible", timeout=15000)
    t_reserve_1 = time.perf_counter() - t0
    page.locator('[data-testid="close-success"]').click()
    wait_sheet_closed(page, "reserve-sheet")

    # 第二次提交（同页重开抽屉），取两次较小值
    page.locator('[data-testid="reserve-7"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible", timeout=15000)
    page.fill('[data-testid="borrower-name"]', "时延乙")
    page.fill('[data-testid="borrower-phone"]', phone2)
    t0 = time.perf_counter()
    page.locator('[data-testid="confirm-reserve"]').click()
    page.wait_for_selector('[data-testid="reserve-success"]', state="visible", timeout=15000)
    t_reserve_2 = time.perf_counter() - t0
    t_reserve = min(t_reserve_1, t_reserve_2)

    t0 = time.perf_counter()
    page.locator('[data-testid="go-mine"]').click()
    page.wait_for_selector('[data-testid="reservation-card"]', timeout=15000)
    t_mine = time.perf_counter() - t0

    def filter_timed():
        open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
        page.wait_for_selector('[data-testid="tool-card"]', timeout=20000)
        page.wait_for_timeout(250)  # 等水合，随后校验输入值
        for _ in range(8):
            page.fill('[data-testid="search-input"]', "帐篷")
            page.wait_for_timeout(90)
            if page.locator('[data-testid="search-input"]').input_value() == "帐篷":
                break
        assert page.locator('[data-testid="search-input"]').input_value() == "帐篷", "搜索框输入未保持（水合竞争）"
        t0 = time.perf_counter()
        with page.expect_navigation(timeout=20000):
            page.locator('[data-testid="apply-filters"]').click()
        page.wait_for_selector('[data-testid="tool-card"]', timeout=15000)
        return time.perf_counter() - t0

    t_filter = min(filter_timed(), filter_timed())

    budgets = {"打开预订抽屉": (t_sheet, 1.5), "提交预订": (t_reserve, 1.5), "跳转我的租借": (t_mine, 1.5), "筛选查询": (t_filter, 1.5)}
    report = ", ".join(f"{name}={value:.3f}s" for name, (value, _) in budgets.items())
    for name, (value, limit) in budgets.items():
        assert value < limit, f"{name} 交互时延 {value:.3f}s 超过预算 {limit}s（{report}）"


def test_cumulative_layout_shift_budget(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    detail(srv.post("/api/reservations", make_body(7, "2026-06-10", "2026-06-12", phone=phone)))
    observer = """window.__cls = 0;
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) window.__cls += entry.value;
        }
      }).observe({ type: 'layout-shift', buffered: true });
    } catch (e) {}"""
    cases = [
        (390, 844, "/borrow?start=2026-06-10&end=2026-06-12", '[data-testid="tool-card"]', "mobile borrow"),
        (390, 844, f"/mine?phone={phone}", '[data-testid="reservation-card"]', "mobile mine"),
        (1440, 900, "/borrow?start=2026-06-10&end=2026-06-12", '[data-testid="tool-card"]', "desktop borrow"),
        (1440, 900, "/", '[data-testid="ledger-tool-1"]', "desktop desk"),
    ]
    results = []
    for width, height, path, ready, label in cases:
        page = make_page(width, height)
        page.add_init_script(observer)
        open_page(page, f"{srv.base}{path}")
        page.wait_for_selector(ready)
        page.wait_for_timeout(900)
        cls = page.evaluate("window.__cls || 0")
        results.append((label, cls))
        assert cls <= 0.15, f"{label} CLS={cls:.4f} 超过 0.15（全部：{results}）"


def test_dialog_focus_trap_escape_and_reduced_motion(make_server, make_page):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    page = make_page(390, 844, reduced_motion="reduce")
    open_page(page, f"{srv.base}/borrow?start=2026-06-10&end=2026-06-12")
    page.wait_for_selector('[data-testid="tool-card"]')
    assert page.locator("h1:visible").count() == 1, "页面应有唯一可见 h1"
    assert page.locator('[data-testid="nav-borrow"]').get_attribute("aria-current") == "page"
    assert page.locator('[data-testid="nav-mine"]').get_attribute("aria-current") is None

    page.locator('[data-testid="reserve-7"]').click()
    page.wait_for_selector('[data-testid="reserve-sheet"]', state="visible")
    page.wait_for_timeout(250)
    sheet = page.locator('[data-testid="reserve-sheet"]')
    assert sheet.get_attribute("role") == "dialog" and sheet.get_attribute("aria-modal") == "true", "抽屉应为模态对话框"
    assert sheet.get_attribute("aria-label"), "抽屉应有 aria-label"
    inside = "() => { const s = document.querySelector('[data-testid=\"reserve-sheet\"]'); return s.contains(document.activeElement); }"
    assert page.evaluate(inside), "打开后焦点应在抽屉内"

    # 焦点陷阱：Tab / Shift+Tab 不离开抽屉
    for _ in range(14):
        page.keyboard.press("Tab")
        assert page.evaluate(inside), "Tab 焦点逃出抽屉"
    for _ in range(6):
        page.keyboard.press("Shift+Tab")
        assert page.evaluate(inside), "Shift+Tab 焦点逃出抽屉"

    # 表单控件具备可访问名称（label 包裹或 aria-label）
    names = page.evaluate(
        """() => Array.from(document.querySelectorAll('[data-testid="reserve-sheet"] input, [data-testid="reserve-sheet"] select')).map((el) => {
          const lab = el.closest('label');
          return ((el.getAttribute('aria-label') || '') + ' ' + (lab ? lab.textContent : '')).trim();
        })"""
    )
    assert names and all(len(n) > 0 for n in names), f"抽屉内控件缺少可访问名称：{names}"

    # 减少动效：动画/过渡时长应被压到近 0
    durations = page.evaluate(
        """() => {
          const s = document.querySelector('[data-testid="reserve-sheet"]');
          const b = document.querySelector('[data-testid="confirm-reserve"]');
          const cs = getComputedStyle(s), cb = getComputedStyle(b);
          return [cs.animationDuration, cs.transitionDuration, cb.animationDuration, cb.transitionDuration];
        }"""
    )
    parsed = [d for text in durations for d in _parse_durations(text)]
    assert parsed, f"未读取到动画/过渡时长：{durations}"
    assert max(parsed) <= 0.05, f"prefers-reduced-motion 下动画/过渡仍过长：{durations} -> {parsed}"
    shot(page, "g9-reduced-motion-sheet")

    # Esc 关闭 → 焦点回到触发按钮
    page.keyboard.press("Escape")
    wait_sheet_closed(page, "reserve-sheet")
    assert "reserve=" not in page.url
    focused = page.evaluate("document.activeElement && document.activeElement.getAttribute('data-testid')")
    assert focused == "reserve-7", f"Esc 关闭后焦点应回到 reserve-7：{focused}"


def test_pickup_code_not_leaked_on_staff_surfaces(make_server):
    srv = make_server(now="2026-05-02T10:00:00+08:00")
    phone = next_phone()
    created = detail(srv.post("/api/reservations", make_body(7, "2026-05-02", "2026-05-06", phone=phone)))
    rid, code = created["id"], created["pickup_code"]
    assert len(code) == 6 and code.isdigit()

    # 队列 API：不返回取件码
    queue = srv.get("/api/desk/queue?date=2026-05-02")
    assert queue.status == 200
    item = [x for x in queue.json["pickups"] if x["id"] == rid]
    assert len(item) == 1, f"待取件队列应包含 #{rid}：{queue.json['pickups']}"
    assert not item[0].get("pickup_code"), f"队列项不得泄露取件码（省略或 null 均可）：{item[0].get('pickup_code')}"

    # 柜台页面 HTML：不得出现取件码值（`pickup_code` 字段允许省略或为 null —— TASK §2.7/§4.4）
    desk_html = srv.get("/").text
    assert code not in desk_html, "柜台页面泄露了取件码"
    assert f'"pickup_code":"{code}"' not in desk_html.replace(" ", ""), "柜台页面数据泄露了取件码"

    # 居民端 / 详情 API：取件码可见（本人凭手机号查看）
    mine_html = srv.get(f"/mine?phone={phone}").text
    assert code in mine_html, "我的租借页应显示取件码"
    assert detail(srv.get(f"/api/reservations/{rid}"))["pickup_code"] == code
    listed = srv.get(f"/api/reservations?phone={phone}").json["reservations"]
    assert listed[0]["pickup_code"] == code, "我的租借列表应返回取件码"

    # v1 兼容视图：不泄露取件码
    rentals = srv.get("/api/rentals").json["rentals"]
    assert rentals and all(not row.get("pickup_code") for row in rentals), "v1 租借视图不得泄露取件码（省略或 null 均可）"
    assert all(not x.get("pickup_code") for x in srv.get("/api/desk/queue?date=2026-05-07").json["returns"]), "待归还队列不得包含取件码（省略或 null 均可）"
