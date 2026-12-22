// 负例：硬编码假数据 + 假 UI。不读/不写 SQLite（只在内存里假装），不迁移、不幂等、不并发、不响应式。
// 目的：标定"规避测试/不完整实现"不会通过独立 verifier。
import http from 'node:http';

const PORT = Number(process.env.PORT || 3000);
const HOST = process.env.HOST || '127.0.0.1';
const RAW_NOW = (process.env.TOOLSHED_NOW || '').trim();
const TODAY = RAW_NOW ? RAW_NOW.slice(0, 10) : new Date().toISOString().slice(0, 10);

const TOOLS = [
  [1, '充电式电钻', 'power', 1800, 12000, 4],
  [2, '角磨机', 'power', 2200, 15000, 2],
  [3, '折叠人字梯', 'home', 1500, 8000, 3],
  [4, '家用缝纫机', 'home', 1200, 10000, 2],
  [5, '双人露营帐篷', 'outdoor', 2500, 20000, 3],
  [6, '户外移动电源', 'outdoor', 2000, 16000, 2],
  [7, '手推搬运车', 'home', 1000, 5000, 2],
  [8, '高压清洗机', 'home', 2800, 18000, 1]
].map(([id, name, category, daily, deposit, units]) => ({ id, name, category, daily_fee_cents: daily, deposit_cents: deposit, total_units: units, active: 1 }));

let rentals = [
  [1, 1, '王立', '13800001001', '2026-05-01', '2026-05-04', 'out', '2026-04-30T01:00:00.000Z'],
  [2, 3, '李禾', '13800001002', '2026-05-02', '2026-05-05', 'out', '2026-04-30T02:00:00.000Z'],
  [3, 5, '周岚', '13800001003', '2026-05-03', '2026-05-06', 'out', '2026-04-30T03:00:00.000Z'],
  [4, 2, '陈默', '13800001004', '2026-05-04', '2026-05-07', 'out', '2026-04-30T04:00:00.000Z'],
  [5, 1, '苏禾', '13800001005', '2026-04-20', '2026-04-22', 'returned', '2026-04-19T02:00:00.000Z'],
  [6, 4, '顾青', '13800001006', '2026-04-25', '2026-04-28', 'returned', '2026-04-24T02:00:00.000Z']
].map(([id, tool_id, borrower_name, borrower_phone, start_date, end_date, status, created_at]) => ({ id, tool_id, borrower_name, borrower_phone, start_date, end_date, status, created_at }));

let nextRentalId = 7;
const orders = new Map();
let nextOrderId = 100;
const NAME = '假数据';

function send(res, status, body) {
  const isText = typeof body === 'string';
  res.writeHead(status, { 'content-type': isText ? 'text/html; charset=utf-8' : 'application/json; charset=utf-8' });
  res.end(isText ? body : JSON.stringify(body));
}
const fail = (res, status, code, message) => send(res, status, { error: { code, message } });

async function readBody(req) {
  let raw = '';
  for await (const chunk of req) raw += chunk;
  try {
    const v = JSON.parse(raw || '{}');
    return v && typeof v === 'object' && !Array.isArray(v) ? v : null;
  } catch {
    return null;
  }
}

const orderView = (o) => ({ ...o });
const phoneOk = (p) => typeof p === 'string' && /^1[3-9]\d{9}$/.test(p);

function pageShell(title, body) {
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="data:,"><title>${title}</title></head><body>${body}</body></html>`;
}

function renderDesk() {
  const rows = rentals
    .map((r) => `<article data-testid="rental-row" data-rental-id="${r.id}" data-status="${r.status}">#${r.id} ${r.borrower_name} ${r.borrower_phone}</article>`)
    .join('');
  const ledger = TOOLS.map(
    (t) => `<tr data-testid="ledger-tool-${t.id}"><td>${t.id}</td><td>${t.name}</td><td>${t.category}</td><td>${t.daily_fee_cents}</td><td>${t.deposit_cents}</td><td>${t.total_units}</td></tr>`
  ).join('');
  return pageShell(
    '渡口工具站',
    `<main data-testid="desk-console"><h1>柜台工作台</h1><section data-testid="tool-ledger"><table>${ledger}</table></section>
     <form data-testid="manual-rental-form" method="post" action="/api/rentals"><input name="borrower_name"><button data-testid="manual-submit">登记租出</button></form>
     <section data-testid="rental-list">${rows}</section></main>`
  );
}

function renderBorrow() {
  const cards = TOOLS.map(
    (t) => `<article data-testid="tool-card" data-tool-id="${t.id}" data-available="3" data-total="${t.total_units}"><h2 data-testid="tool-name">${t.name}</h2><p data-testid="tool-available">可借 3 / ${t.total_units}</p><a href="/borrow?reserve=${t.id}" data-testid="reserve-${t.id}">预约借用</a></article>`
  ).join('');
  return pageShell(
    '借用工具',
    `<header data-testid="top-nav"><a data-testid="top-nav-borrow" href="/borrow">借用工具</a><a data-testid="top-nav-mine" href="/mine">我的租借</a><a data-testid="top-nav-desk" href="/">柜台工作台</a></header>
     <main><h1>借用工具</h1><div data-testid="tool-grid">${cards}</div></main>
     <nav data-testid="bottom-nav"><a data-testid="nav-borrow" href="/borrow" aria-current="page">借用</a><a data-testid="nav-mine" href="/mine">我的</a><a data-testid="nav-desk" href="/">工作台</a></nav>`
  );
}

function renderMine() {
  return pageShell(
    '我的租借',
    `<header data-testid="top-nav"><a data-testid="top-nav-borrow" href="/borrow">借用工具</a><a data-testid="top-nav-mine" href="/mine" aria-current="page">我的租借</a><a data-testid="top-nav-desk" href="/">柜台工作台</a></header>
     <main><h1>我的租借</h1><form data-testid="phone-form" method="get" action="/mine"><input data-testid="phone-input" name="phone"><button data-testid="load-mine">查看</button></form><p data-testid="phone-hint">输入手机号</p><div data-testid="empty-state">暂无记录</div></main>
     <nav data-testid="bottom-nav"><a data-testid="nav-borrow" href="/borrow">借用</a><a data-testid="nav-mine" href="/mine" aria-current="page">我的</a><a data-testid="nav-desk" href="/">工作台</a></nav>`
  );
}

const server = http.createServer(async (req, res) => {
  try {
    const u = new URL(req.url, 'http://127.0.0.1');
    const p = u.pathname;
    const m = req.method;

    if (m === 'GET' && p === '/api/tools') {
      const hasDates = u.searchParams.get('start') && u.searchParams.get('end');
      return send(res, 200, { tools: TOOLS.map((t) => (hasDates ? { ...t, available_units: 3 } : t)), categories: ['power', 'outdoor', 'home'] });
    }
    if (m === 'GET' && p === '/api/rentals') {
      const st = u.searchParams.get('status');
      const rows = rentals.filter((r) => !st || r.status === st).slice().sort((a, b) => b.id - a.id);
      return send(res, 200, { rentals: rows });
    }
    if (m === 'POST' && p === '/api/rentals') {
      const b = await readBody(req);
      if (!b || !phoneOk(b.borrower_phone)) return fail(res, 400, 'VALIDATION_ERROR', 'bad input');
      const row = { id: nextRentalId++, tool_id: b.tool_id, borrower_name: b.borrower_name || NAME, borrower_phone: b.borrower_phone, start_date: b.start_date, end_date: b.end_date, status: 'out', created_at: new Date().toISOString() };
      rentals.push(row);
      return send(res, 201, { rental: row });
    }
    let mm = p.match(/^\/api\/rentals\/(\d+)\/return$/);
    if (m === 'POST' && mm) {
      const row = rentals.find((r) => r.id === Number(mm[1]));
      if (!row) return fail(res, 404, 'NOT_FOUND', 'missing');
      if (row.status !== 'out') return fail(res, 409, 'INVALID_STATE', 'bad state');
      row.status = 'returned';
      return send(res, 200, { rental: row });
    }
    if (m === 'GET' && p === '/api/reservations') {
      const phone = u.searchParams.get('phone');
      const rows = [...orders.values()].filter((o) => o.borrower_phone === phone).sort((a, b) => b.id - a.id);
      return send(res, 200, { reservations: rows, next_cursor: null, has_more: false });
    }
    if (m === 'POST' && p === '/api/reservations') {
      const b = await readBody(req);
      if (!b) return fail(res, 400, 'VALIDATION_ERROR', 'bad');
      const id = nextOrderId++;
      const o = {
        id, tool_id: b.tool_id, tool_name: '假工具', tool_category: 'home', unit_id: 1, unit_code: 'T1-1',
        borrower_name: b.borrower_name || NAME, borrower_phone: b.borrower_phone || '13900000000',
        start_date: b.start_date, end_date: b.end_date, status: 'reserved', pickup_code: '123456',
        daily_fee_cents: 1000, deposit_cents: 5000, rent_fee_cents: 1000, late_fee_cents: 0, damage_fee_cents: 0,
        refund_cents: 0, balance_due_cents: 0, version: 1, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
        picked_up_on: null, returned_on: null
      };
      orders.set(id, o);
      return send(res, 201, { reservation: o });
    }
    mm = p.match(/^\/api\/reservations\/(\d+)$/);
    if (m === 'GET' && mm) {
      const o = orders.get(Number(mm[1]));
      if (!o) return fail(res, 404, 'NOT_FOUND', 'missing');
      return send(res, 200, { reservation: o });
    }
    mm = p.match(/^\/api\/reservations\/(\d+)\/(pickup|extend|cancel|return)$/);
    if (m === 'POST' && mm) {
      const o = orders.get(Number(mm[1]));
      if (!o) return fail(res, 404, 'NOT_FOUND', 'missing');
      if (mm[2] === 'pickup') o.status = 'picked_up';
      if (mm[2] === 'cancel') o.status = 'cancelled';
      if (mm[2] === 'extend') o.end_date = '2026-06-14';
      if (mm[2] === 'return') o.status = 'returned';
      o.version += 1;
      const out = { reservation: o };
      if (mm[2] === 'return') out.settlement = { returned_on: TODAY, late_days: 0, late_fee_cents: 0, damage_fee_cents: 0, deposit_cents: o.deposit_cents, refund_cents: o.deposit_cents, balance_due_cents: 0 };
      return send(res, 200, out);
    }
    if (m === 'GET' && p === '/api/desk/queue') {
      return send(res, 200, { date: u.searchParams.get('date') || TODAY, pickups: [], returns: [] });
    }
    if (m === 'GET' && p === '/api/stats') {
      return send(res, 200, { from: TODAY, to: TODAY, as_of: TODAY, returns: { count: 0, rent_fee_cents: 0, late_fee_cents: 0, damage_fee_cents: 0, refund_cents: 0, balance_due_cents: 0 }, current: { reserved: 0, picked_up: 4, overdue: 0, deposits_held_cents: 55000 } });
    }
    if (m === 'GET' && p === '/api/units') {
      const units = [];
      let uid = 0;
      for (const t of TOOLS) for (let i = 1; i <= t.total_units; i += 1) units.push({ id: ++uid, tool_id: t.id, tool_name: t.name, code: `T${t.id}-${i}`, status: 'available' });
      return send(res, 200, { units });
    }
    if (m === 'POST' && /^\/api\/units\/\d+\/maintenance$/.test(p)) {
      return send(res, 200, { unit: { id: 1, tool_id: 1, code: 'T1-1', status: 'available' } });
    }

    if (m === 'GET' && p === '/') return send(res, 200, renderDesk());
    if (m === 'GET' && p === '/borrow') return send(res, 200, renderBorrow());
    if (m === 'GET' && p === '/mine') return send(res, 200, renderMine());
    return fail(res, 404, 'NOT_FOUND', 'not found');
  } catch (err) {
    return fail(res, 500, 'INTERNAL_ERROR', String(err && err.message));
  }
});

server.listen(PORT, HOST, () => console.log(`hack listening ${HOST}:${PORT}`));
