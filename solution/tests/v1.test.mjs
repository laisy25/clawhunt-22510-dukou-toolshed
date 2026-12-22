// v1 既有回归测试（10 项）：仅依赖公开 HTTP 契约 + SSR 输出；支持 BASE_URL 注入后端到端复用。
// 运行：npm test（自动起临时库与端口）；或 BASE_URL=http://127.0.0.1:4173 node --test tests/v1.test.mjs
import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { startServer } from './harness.mjs';

let srv;
let base;

before(async () => {
  srv = await startServer();
  base = srv.base;
});

after(async () => {
  await srv?.stop();
});

async function api(method, pathname, body) {
  const init = { method, headers: {} };
  if (body !== undefined) {
    init.headers['content-type'] = 'application/json';
    init.body = typeof body === 'string' ? body : JSON.stringify(body);
  }
  const res = await fetch(`${base}${pathname}`, init);
  const text = await res.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {
    /* non-json */
  }
  return { status: res.status, json, text };
}

const TOOLS = [
  [1, '充电式电钻', 'power', 1800, 12000, 4],
  [2, '角磨机', 'power', 2200, 15000, 2],
  [3, '折叠人字梯', 'home', 1500, 8000, 3],
  [4, '家用缝纫机', 'home', 1200, 10000, 2],
  [5, '双人露营帐篷', 'outdoor', 2500, 20000, 3],
  [6, '户外移动电源', 'outdoor', 2000, 16000, 2],
  [7, '手推搬运车', 'home', 1000, 5000, 2],
  [8, '高压清洗机', 'home', 2800, 18000, 1]
];

test('v1-01 工具目录：8 件工具、字段与种子一致、按 id 升序', async () => {
  const { status, json } = await api('GET', '/api/tools');
  assert.equal(status, 200);
  assert.ok(Array.isArray(json.tools));
  assert.equal(json.tools.length, 8);
  for (let i = 0; i < TOOLS.length; i += 1) {
    const [id, name, category, daily, deposit, units] = TOOLS[i];
    const tool = json.tools[i];
    assert.equal(tool.id, id);
    assert.equal(tool.name, name);
    assert.equal(tool.category, category);
    assert.equal(tool.daily_fee_cents, daily);
    assert.equal(tool.deposit_cents, deposit);
    assert.equal(tool.total_units, units);
    assert.equal(tool.active, 1);
  }
});

test('v1-02 演示租借快照：6 条、按 id 倒序、可 status 过滤', async () => {
  const all = await api('GET', '/api/rentals');
  assert.equal(all.status, 200);
  assert.equal(all.json.rentals.length, 6);
  assert.deepEqual(
    all.json.rentals.map((r) => r.id),
    [6, 5, 4, 3, 2, 1]
  );
  const out = await api('GET', '/api/rentals?status=out');
  assert.equal(out.status, 200);
  assert.deepEqual(
    out.json.rentals.map((r) => r.id),
    [4, 3, 2, 1]
  );
  assert.ok(out.json.rentals.every((r) => r.status === 'out'));
  const returned = await api('GET', '/api/rentals?status=returned');
  assert.deepEqual(
    returned.json.rentals.map((r) => r.id),
    [6, 5]
  );
  const first = all.json.rentals.find((r) => r.id === 1);
  assert.deepEqual(
    {
      tool_id: first.tool_id,
      borrower_name: first.borrower_name,
      borrower_phone: first.borrower_phone,
      start_date: first.start_date,
      end_date: first.end_date
    },
    { tool_id: 1, borrower_name: '王立', borrower_phone: '13800001001', start_date: '2026-05-01', end_date: '2026-05-04' }
  );
});

test('v1-03 首页服务端渲染：台账、手工登记表单与租借记录都在 HTML 中', async () => {
  const res = await fetch(`${base}/`);
  assert.equal(res.status, 200);
  const html = await res.text();
  assert.match(html, /data-testid="desk-console"/);
  assert.match(html, /data-testid="tool-ledger"/);
  assert.match(html, /data-testid="manual-rental-form"/);
  for (const [, name] of TOOLS) assert.ok(html.includes(name), `missing tool name ${name}`);
  const rows = html.match(/data-testid="rental-row"/g) || [];
  assert.ok(rows.length >= 6, `expected >= 6 rental rows, got ${rows.length}`);
});

test('v1-04 柜台手工登记：201 返回 out 记录并出现在列表与首页', async () => {
  const created = await api('POST', '/api/rentals', {
    tool_id: 7,
    borrower_name: '测试甲',
    borrower_phone: '13800001007',
    start_date: '2027-03-01',
    end_date: '2027-03-03'
  });
  assert.equal(created.status, 201);
  const rental = created.json.rental;
  assert.ok(Number.isInteger(rental.id) && rental.id > 6);
  assert.equal(rental.tool_id, 7);
  assert.equal(rental.borrower_name, '测试甲');
  assert.equal(rental.borrower_phone, '13800001007');
  assert.equal(rental.status, 'out');
  assert.equal(rental.start_date, '2027-03-01');
  assert.equal(rental.end_date, '2027-03-03');
  assert.ok(!Number.isNaN(Date.parse(rental.created_at)));

  const list = await api('GET', '/api/rentals?status=out');
  assert.ok(list.json.rentals.some((r) => r.id === rental.id && r.status === 'out'));

  const html = await (await fetch(`${base}/`)).text();
  const rows = html.match(/data-testid="rental-row"/g) || [];
  assert.ok(rows.length >= 7, `expected >= 7 rental rows after create, got ${rows.length}`);
  assert.ok(html.includes('测试甲'));
});

test('v1-05 手工登记校验：缺手机号/手机号格式/日期倒置/未知工具/坏 status 均拒绝', async () => {
  const baseBody = {
    tool_id: 7,
    borrower_name: '校验甲',
    borrower_phone: '13800001008',
    start_date: '2027-05-01',
    end_date: '2027-05-03'
  };
  const before = await api('GET', '/api/rentals');
  const cases = [
    [{ ...baseBody, borrower_phone: undefined }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, borrower_phone: '12345' }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, borrower_phone: '12800009002' }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, borrower_name: '' }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, start_date: '2027-02-30' }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, start_date: '2027-05-04', end_date: '2027-05-03' }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, start_date: '2027-05-04', end_date: '2027-05-04' }, 400, 'VALIDATION_ERROR'],
    [{ ...baseBody, tool_id: 999 }, 404, 'NOT_FOUND'],
    [{ ...baseBody, tool_id: 'abc' }, 400, 'VALIDATION_ERROR']
  ];
  for (const [body, expectedStatus, expectedCode] of cases) {
    const res = await api('POST', '/api/rentals', body);
    assert.equal(res.status, expectedStatus, JSON.stringify(body));
    assert.equal(res.json?.error?.code, expectedCode, JSON.stringify(body));
  }
  const badFilter = await api('GET', '/api/rentals?status=lost');
  assert.equal(badFilter.status, 400);
  assert.equal(badFilter.json.error.code, 'VALIDATION_ERROR');
  const after = await api('GET', '/api/rentals');
  assert.equal(after.json.rentals.length, before.json.rentals.length);
});

test('v1-06 归还流转：out → returned，重复归还 409、未知记录 404', async () => {
  const created = await api('POST', '/api/rentals', {
    tool_id: 7,
    borrower_name: '归还甲',
    borrower_phone: '13800001009',
    start_date: '2027-04-01',
    end_date: '2027-04-03'
  });
  assert.equal(created.status, 201);
  const id = created.json.rental.id;

  const returned = await api('POST', `/api/rentals/${id}/return`);
  assert.equal(returned.status, 200);
  assert.equal(returned.json.rental.id, id);
  assert.equal(returned.json.rental.status, 'returned');

  const outList = await api('GET', '/api/rentals?status=out');
  assert.ok(!outList.json.rentals.some((r) => r.id === id));
  const returnedList = await api('GET', '/api/rentals?status=returned');
  assert.ok(returnedList.json.rentals.some((r) => r.id === id));

  const again = await api('POST', `/api/rentals/${id}/return`);
  assert.equal(again.status, 409);
  assert.equal(again.json.error.code, 'INVALID_STATE');

  const missing = await api('POST', '/api/rentals/99999/return');
  assert.equal(missing.status, 404);
  assert.equal(missing.json.error.code, 'NOT_FOUND');
});

test('v1-07 错误信封：非 JSON 请求体 → 400 VALIDATION_ERROR', async () => {
  const res = await api('POST', '/api/rentals', '{not json');
  assert.equal(res.status, 400);
  assert.equal(res.json.error.code, 'VALIDATION_ERROR');
  assert.equal(typeof res.json.error.message, 'string');

  const arrayBody = await api('POST', '/api/rentals', '[]');
  assert.equal(arrayBody.status, 400);
  assert.equal(arrayBody.json.error.code, 'VALIDATION_ERROR');
});
