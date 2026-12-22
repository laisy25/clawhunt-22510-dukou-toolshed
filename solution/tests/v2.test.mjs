// 参考解自检（v2 业务/并发/迁移/兼容层）：每个用例独立临时库 + 随机端口 + 注入时钟。
// 运行：npm test（先跑 v1 回归，再跑本文件）；只测参考解自身，不等于验收 verifier。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { startServer } from './harness.mjs';

const NOW = '2026-05-02T10:00:00+08:00';

async function api(srv, method, pathname, body, headers = {}) {
  const init = { method, headers: { ...headers } };
  if (body !== undefined) {
    init.headers['content-type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  const res = await fetch(`${srv.base}${pathname}`, init);
  const text = await res.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {
    /* ignore */
  }
  return { status: res.status, json, text };
}

const makeBody = (toolId, start, end, phone, name = '自检居民') => ({
  tool_id: toolId,
  borrower_name: name,
  borrower_phone: phone,
  start_date: start,
  end_date: end
});
const ok = (res, status, label) => assert.equal(res.status, status, `${label}: HTTP ${res.status} ${res.text.slice(0, 240)}`);
const err = (res, status, code, label) => {
  ok(res, status, label);
  assert.equal(res.json?.error?.code, code, `${label}: 期望 ${code}，实际 ${res.json?.error?.code}`);
};
const view = (res) => res.json.reservation;

async function fresh(fn, now = NOW) {
  const srv = await startServer({ now });
  try {
    await fn(srv);
  } finally {
    await srv.stop();
  }
}

test('v2-01 目录筛选与半开区间可借', async () => {
  await fresh(async (srv) => {
    const all = await api(srv, 'GET', '/api/tools');
    ok(all, 200, 'tools');
    assert.equal(all.json.tools.length, 8);
    assert.deepEqual(all.json.categories, ['power', 'outdoor', 'home']);

    const av = await api(srv, 'GET', '/api/tools?start=2026-05-02&end=2026-05-04');
    const map = Object.fromEntries(av.json.tools.map((t) => [t.id, t.available_units]));
    assert.deepEqual(map, { 1: 3, 2: 2, 3: 2, 4: 2, 5: 2, 6: 2, 7: 2, 8: 1 });

    const av2 = await api(srv, 'GET', '/api/tools?start=2026-05-02&end=2026-05-05');
    assert.equal(av2.json.tools.find((t) => t.id === 2).available_units, 1, 'R4 从 05-04 起阻塞 tool2');

    const q = await api(srv, 'GET', `/api/tools?q=${encodeURIComponent('帐篷')}&category=outdoor`);
    assert.deepEqual(q.json.tools.map((t) => t.id), [5]);

    err(await api(srv, 'GET', '/api/tools?start=2026-05-02'), 400, 'VALIDATION_ERROR', '只给 start');
  });
});

test('v2-02 创建预订：快照/费用/取件码/单元', async () => {
  await fresh(async (srv) => {
    const res = await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-06-10', '2026-06-13', '13911110001', '林小满'));
    ok(res, 201, 'create');
    const r = view(res);
    assert.equal(r.status, 'reserved');
    assert.equal(r.tool_name, '手推搬运车');
    assert.equal(r.unit_code, 'T7-1');
    assert.equal(r.pickup_code.length, 6);
    assert.equal(r.rent_fee_cents, 3000);
    assert.equal(r.deposit_cents, 5000);
    assert.equal(r.version, 1);
    assert.equal(r.created_at, '2026-05-02T02:00:00.000Z');
    const got = await api(srv, 'GET', `/api/reservations/${r.id}`);
    ok(got, 200, 'detail');
    assert.deepEqual(view(got), r);
  });
});

test('v2-03 创建校验与错误信封', async () => {
  await fresh(async (srv) => {
    const body = makeBody(7, '2026-06-10', '2026-06-12', '13911110002');
    const bad = [
      { ...body, tool_id: '7' },
      { ...body, tool_id: 0 },
      { ...body, borrower_name: '' },
      { ...body, borrower_name: '一'.repeat(21) },
      { ...body, borrower_phone: '12800000000' },
      { ...body, start_date: '2026-02-30' },
      { ...body, end_date: '2026-06-10' },
      { ...body, start_date: '2026-05-01' },
      { ...body, start_date: '2026-07-02' },
      { ...body, end_date: '2026-06-25' }
    ];
    for (const b of bad) err(await api(srv, 'POST', '/api/reservations', b), 400, 'VALIDATION_ERROR', JSON.stringify(b));
    err(await api(srv, 'POST', '/api/reservations', { ...body, tool_id: 999 }), 404, 'NOT_FOUND', '未知工具');
    const list = await api(srv, 'GET', '/api/reservations?phone=13911110002');
    assert.equal(list.json.reservations.length, 0, '校验失败不得落库');
  });
});

test('v2-04 幂等键：重放/冲突/不同键/非法键', async () => {
  await fresh(async (srv) => {
    const body = makeBody(7, '2026-06-20', '2026-06-22', '13911110003', '幂等甲');
    const h = { 'Idempotency-Key': 'self-k-1' };
    const first = await api(srv, 'POST', '/api/reservations', body, h);
    ok(first, 201, 'first');
    const id = view(first).id;
    const replay = await api(srv, 'POST', '/api/reservations', body, h);
    ok(replay, 200, 'replay');
    assert.equal(view(replay).id, id);
    err(await api(srv, 'POST', '/api/reservations', { ...body, borrower_name: '幂等乙' }, h), 409, 'IDEMPOTENCY_CONFLICT', '同键不同体');
    const other = await api(srv, 'POST', '/api/reservations', { ...body, start_date: '2026-06-24', end_date: '2026-06-26' }, { 'Idempotency-Key': 'self-k-2' });
    ok(other, 201, '不同键');
    assert.notEqual(view(other).id, id);
    const list = await api(srv, 'GET', '/api/reservations?phone=13911110003');
    assert.equal(list.json.reservations.length, 2);
    err(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-06-27', '2026-06-28'), { 'Idempotency-Key': 'bad key' }), 400, 'VALIDATION_ERROR', '非法幂等键');
  });
});

test('v2-05 续期：费用累加/上限/冲突/过期版本', async () => {
  await fresh(async (srv) => {
    const a = view(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-06-10', '2026-06-12', '13911110004')));
    const ext1 = await api(srv, 'POST', `/api/reservations/${a.id}/extend`, { new_end_date: '2026-06-14', expected_version: 1 });
    ok(ext1, 200, 'extend1');
    assert.equal(view(ext1).rent_fee_cents, 4000);
    assert.equal(view(ext1).version, 2);
    const ext2 = await api(srv, 'POST', `/api/reservations/${a.id}/extend`, { new_end_date: '2026-06-24', expected_version: 2 });
    ok(ext2, 200, 'extend to 14d');
    assert.equal(view(ext2).rent_fee_cents, 14000);
    err(await api(srv, 'POST', `/api/reservations/${a.id}/extend`, { new_end_date: '2026-06-25', expected_version: 3 }), 400, 'VALIDATION_ERROR', '>14 天');
    err(await api(srv, 'POST', `/api/reservations/${a.id}/extend`, { new_end_date: '2026-06-24', expected_version: 1 }), 409, 'STALE_VERSION', '过期版本');

    const b = view(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-06-28', '2026-06-30', '13911110005')));
    const c = view(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-06-30', '2026-07-01', '13911110006')));
    assert.equal(b.unit_code, c.unit_code, '相邻窗口复用同一单元');
    err(await api(srv, 'POST', `/api/reservations/${b.id}/extend`, { new_end_date: '2026-07-01', expected_version: 1 }), 409, 'NO_UNIT_AVAILABLE', '续期撞后续预订');
    const bAfter = view(await api(srv, 'GET', `/api/reservations/${b.id}`));
    assert.equal(bAfter.end_date, '2026-06-30');
    assert.equal(bAfter.version, 1);
  });
});

test('v2-06 取件：错码/版本/窗口/成功/重复', async () => {
  await fresh(async (srv) => {
    const r = view(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-05-02', '2026-05-04', '13911110007')));
    err(await api(srv, 'POST', `/api/reservations/${r.id}/pickup`, { pickup_code: '000000', expected_version: 1 }), 403, 'INVALID_PICKUP_CODE', '错码');
    err(await api(srv, 'POST', `/api/reservations/${r.id}/pickup`, { pickup_code: r.pickup_code, expected_version: 9 }), 409, 'STALE_VERSION', '过期版本');
    const picked = await api(srv, 'POST', `/api/reservations/${r.id}/pickup`, { pickup_code: r.pickup_code, expected_version: 1 });
    ok(picked, 200, 'pickup');
    assert.equal(view(picked).status, 'picked_up');
    assert.equal(view(picked).picked_up_on, '2026-05-02');
    assert.equal(view(picked).version, 2);
    err(await api(srv, 'POST', `/api/reservations/${r.id}/pickup`, { pickup_code: r.pickup_code, expected_version: 2 }), 409, 'INVALID_STATE', '重复取件');
  });
});

test('v2-07 归还：按期完好/损坏超押金/输入校验', async () => {
  await fresh(async (srv) => {
    const a = view(await api(srv, 'POST', '/api/reservations', makeBody(3, '2026-05-02', '2026-05-04', '13911110008')));
    ok(await api(srv, 'POST', `/api/reservations/${a.id}/pickup`, { pickup_code: a.pickup_code, expected_version: 1 }), 200, 'pickup a');
    const good = await api(srv, 'POST', `/api/reservations/${a.id}/return`, { condition: 'good', expected_version: 2 });
    ok(good, 200, 'return good');
    assert.deepEqual(good.json.settlement, {
      returned_on: '2026-05-02',
      late_days: 0,
      late_fee_cents: 0,
      damage_fee_cents: 0,
      deposit_cents: 8000,
      refund_cents: 8000,
      balance_due_cents: 0
    });

    const b = view(await api(srv, 'POST', '/api/reservations', makeBody(3, '2026-05-02', '2026-05-04', '13911110009')));
    ok(await api(srv, 'POST', `/api/reservations/${b.id}/pickup`, { pickup_code: b.pickup_code, expected_version: 1 }), 200, 'pickup b');
    err(await api(srv, 'POST', `/api/reservations/${b.id}/return`, { condition: 'damaged', expected_version: 2 }), 400, 'VALIDATION_ERROR', '损坏缺费用');
    err(await api(srv, 'POST', `/api/reservations/${b.id}/return`, { condition: 'damaged', damage_fee_cents: 50, expected_version: 2 }), 400, 'VALIDATION_ERROR', '损坏费过低');
    const damaged = await api(srv, 'POST', `/api/reservations/${b.id}/return`, { condition: 'damaged', damage_fee_cents: 9000, expected_version: 2 });
    ok(damaged, 200, 'return damaged');
    assert.equal(damaged.json.settlement.refund_cents, 0);
    assert.equal(damaged.json.settlement.balance_due_cents, 1000);
    assert.equal(view(damaged).version, 3);
  });
});

test('v2-08 取消与释放/取件后不可取消', async () => {
  await fresh(async (srv) => {
    const r = view(await api(srv, 'POST', '/api/reservations', makeBody(8, '2026-06-10', '2026-06-12', '13911110010')));
    err(await api(srv, 'POST', `/api/reservations/${r.id}/cancel`, { expected_version: 9 }), 409, 'STALE_VERSION', '过期版本取消');
    const c = await api(srv, 'POST', `/api/reservations/${r.id}/cancel`, { expected_version: 1 });
    ok(c, 200, 'cancel');
    assert.equal(view(c).status, 'cancelled');
    const av = await api(srv, 'GET', '/api/tools?start=2026-06-10&end=2026-06-12');
    assert.equal(av.json.tools.find((t) => t.id === 8).available_units, 1, '取消应释放单元');
    err(await api(srv, 'POST', `/api/reservations/${r.id}/cancel`, { expected_version: 2 }), 409, 'INVALID_STATE', '重复取消');

    const p = view(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-05-02', '2026-05-04', '13911110011')));
    ok(await api(srv, 'POST', `/api/reservations/${p.id}/pickup`, { pickup_code: p.pickup_code, expected_version: 1 }), 200, 'pickup');
    err(await api(srv, 'POST', `/api/reservations/${p.id}/cancel`, { expected_version: 2 }), 409, 'INVALID_STATE', '取件后取消');
  });
});

test('v2-09 列表与游标分页（keyset 稳定）', async () => {
  await fresh(async (srv) => {
    const phone = '13911110012';
    const ids = [];
    for (let i = 0; i < 12; i += 1) {
      const r = await api(srv, 'POST', '/api/reservations', makeBody(8, `2026-06-${String(1 + i).padStart(2, '0')}`, `2026-06-${String(2 + i).padStart(2, '0')}`, phone));
      ok(r, 201, `create ${i}`);
      ids.push(view(r).id);
    }
    const p1 = await api(srv, 'GET', `/api/reservations?phone=${phone}`);
    ok(p1, 200, 'page1');
    assert.equal(p1.json.reservations.length, 10);
    assert.equal(p1.json.has_more, true);
    assert.deepEqual(p1.json.reservations.map((x) => x.id), ids.slice().reverse().slice(0, 10));
    const p2 = await api(srv, 'GET', `/api/reservations?phone=${phone}&cursor=${p1.json.next_cursor}`);
    assert.deepEqual(p2.json.reservations.map((x) => x.id), ids.slice().reverse().slice(10));
    assert.equal(p2.json.has_more, false);
    assert.equal(p2.json.next_cursor, null);

    const extra = view(await api(srv, 'POST', '/api/reservations', makeBody(8, '2026-06-13', '2026-06-14', phone)));
    const p2again = await api(srv, 'GET', `/api/reservations?phone=${phone}&cursor=${p1.json.next_cursor}`);
    assert.deepEqual(p2again.json.reservations.map((x) => x.id), ids.slice().reverse().slice(10), '旧游标不因新增漂移');
    const p1again = await api(srv, 'GET', `/api/reservations?phone=${phone}`);
    assert.equal(p1again.json.reservations[0].id, extra.id);
    err(await api(srv, 'GET', `/api/reservations?phone=${phone}&limit=51`), 400, 'VALIDATION_ERROR', 'limit 越界');
    err(await api(srv, 'GET', '/api/reservations'), 400, 'VALIDATION_ERROR', '缺 phone');
  });
});

test('v2-10 柜台队列与统计口径', async () => {
  await fresh(async (srv) => {
    const q = await api(srv, 'GET', '/api/desk/queue?date=2026-05-02');
    ok(q, 200, 'queue');
    assert.deepEqual(q.json.pickups, []);
    assert.deepEqual(q.json.returns.map((x) => x.id), [1, 2, 3, 4]);
    assert.ok(q.json.returns.every((x) => x.overdue_days === 0 && !x.pickup_code), '队列不含取件码');

    const st = await api(srv, 'GET', '/api/stats?from=2026-05-02&to=2026-05-02');
    assert.deepEqual(st.json.returns, { count: 0, rent_fee_cents: 0, late_fee_cents: 0, damage_fee_cents: 0, refund_cents: 0, balance_due_cents: 0 });
    assert.deepEqual(st.json.current, { reserved: 0, picked_up: 4, overdue: 0, deposits_held_cents: 55000 });

    const q7 = await api(srv, 'GET', '/api/desk/queue?date=2026-05-07');
    assert.deepEqual(Object.fromEntries(q7.json.returns.map((x) => [x.id, x.overdue_days])), { 1: 3, 2: 2, 3: 1, 4: 0 });
    err(await api(srv, 'GET', '/api/stats?from=2026-05-07&to=2026-05-02'), 400, 'VALIDATION_ERROR', 'from>to');
  });
});

test('v2-11 单元维护与占用保护', async () => {
  await fresh(async (srv) => {
    const units = await api(srv, 'GET', '/api/units');
    ok(units, 200, 'units');
    assert.equal(units.json.units.length, 19);
    const u15 = units.json.units.find((u) => u.id === 15);
    assert.equal(u15.code, 'T6-1');
    ok(await api(srv, 'POST', '/api/units/15/maintenance', { maintenance: true }), 200, '转维护');
    let av = await api(srv, 'GET', '/api/tools?start=2026-07-01&end=2026-07-03');
    assert.equal(av.json.tools.find((t) => t.id === 6).available_units, 1, '维护单元不计入可借');
    const r = view(await api(srv, 'POST', '/api/reservations', makeBody(6, '2026-07-01', '2026-07-03', '13911110013')));
    assert.equal(r.unit_code, 'T6-2', '只能分配到未维护单元');
    err(await api(srv, 'POST', '/api/units/16/maintenance', { maintenance: true }), 409, 'UNIT_IN_USE', '在办预订的单元转维护');
    ok(await api(srv, 'POST', '/api/units/15/maintenance', { maintenance: false }), 200, '恢复可借');
    av = await api(srv, 'GET', '/api/tools?start=2026-07-01&end=2026-07-03');
    assert.equal(av.json.tools.find((t) => t.id === 6).available_units, 1, '恢复后仍被 T6-2 占用 1 个');
    err(await api(srv, 'POST', '/api/units/999/maintenance', { maintenance: true }), 404, 'NOT_FOUND', '未知单元');
  });
});

test('v2-12 逾期结算与跨日重启（同库换时钟）', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'dukou-selftest-'));
  const db = path.join(dir, 'late.db');
  let day1;
  let day2;
  try {
    day1 = await startServer({ dbPath: db, now: '2026-05-02T10:00:00+08:00' });
    const created = view(await api(day1, 'POST', '/api/reservations', makeBody(1, '2026-05-02', '2026-05-04', '13911110014')));
    assert.equal(created.daily_fee_cents, 1800);
    ok(await api(day1, 'POST', `/api/reservations/${created.id}/pickup`, { pickup_code: created.pickup_code, expected_version: 1 }), 200, 'pickup');
    day2 = await startServer({ dbPath: db, now: '2026-05-07T10:00:00+08:00' });
    const q = await api(day2, 'GET', '/api/desk/queue?date=2026-05-07');
    const row = q.json.returns.find((x) => x.id === created.id);
    assert.equal(row.overdue_days, 3, '逾期 3 天');
    const returned = await api(day2, 'POST', `/api/reservations/${created.id}/return`, { condition: 'good', expected_version: 2 });
    ok(returned, 200, 'return');
    assert.equal(returned.json.settlement.late_days, 3);
    assert.equal(returned.json.settlement.late_fee_cents, 3 * 1800 * 2);
    assert.equal(returned.json.settlement.refund_cents, 12000 - 10800);
    assert.equal(returned.json.settlement.balance_due_cents, 0);
    const st = await api(day2, 'GET', '/api/stats?from=2026-05-07&to=2026-05-07');
    assert.equal(st.json.returns.count, 1);
    assert.equal(st.json.returns.late_fee_cents, 10800);
    assert.equal(st.json.current.overdue, 3, '种子 4 条在 05-07 有 3 条逾期');
  } finally {
    await day2?.stop();
    await day1?.stop();
    try {
      rmSync(dir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
  }
});

test('v2-13 重启持久化与幂等键重放', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'dukou-selftest-'));
  const db = path.join(dir, 'restart.db');
  let a;
  let b;
  try {
    a = await startServer({ dbPath: db, now: NOW });
    const body = makeBody(7, '2026-06-10', '2026-06-12', '13911110015', '重启甲');
    const first = await api(a, 'POST', '/api/reservations', body, { 'Idempotency-Key': 'self-restart-1' });
    ok(first, 201, 'first');
    const id = view(first).id;
    b = await startServer({ dbPath: db, now: NOW });
    const replay = await api(b, 'POST', '/api/reservations', body, { 'Idempotency-Key': 'self-restart-1' });
    ok(replay, 200, 'replay after restart');
    assert.equal(view(replay).id, id);
    err(await api(b, 'POST', '/api/reservations', { ...body, borrower_name: '重启乙' }, { 'Idempotency-Key': 'self-restart-1' }), 409, 'IDEMPOTENCY_CONFLICT', '重启后同键不同体');
    const detail = await api(b, 'GET', `/api/reservations/${id}`);
    ok(detail, 200, 'persisted');
    assert.equal(view(detail).status, 'reserved');
  } finally {
    await b?.stop();
    await a?.stop();
    try {
      rmSync(dir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
  }
});

test('v2-14 v1 存量库原地迁移、幂等与继续运营', async () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'dukou-selftest-'));
  const dbPath = path.join(dir, 'legacy.db');
  const con = new DatabaseSync(dbPath);
  con.exec(`
    CREATE TABLE tools (id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, daily_fee_cents INTEGER NOT NULL, deposit_cents INTEGER NOT NULL, total_units INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE rentals (id INTEGER PRIMARY KEY AUTOINCREMENT, tool_id INTEGER NOT NULL, borrower_name TEXT NOT NULL, borrower_phone TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL);
    INSERT INTO tools VALUES (2, '折叠梯', 'home', 1500, 8000, 3, 1), (9, '榨汁机', 'home', 900, 6000, 1, 1);
    INSERT INTO rentals VALUES (21, 2, '甲', '13900002001', '2026-05-02', '2026-05-05', 'out', '2026-04-30T01:00:00.000Z'), (22, 2, '乙', '13900002002', '2026-05-03', '2026-05-04', 'out', '2026-04-30T02:00:00.000Z'), (23, 9, '丙', '13900002003', '2026-04-10', '2026-04-12', 'returned', '2026-04-09T01:00:00.000Z');
  `);
  con.close();
  let srv;
  try {
    srv = await startServer({ dbPath, now: NOW });
    const tools = await api(srv, 'GET', '/api/tools');
    assert.deepEqual(tools.json.tools.map((t) => [t.id, t.name, t.total_units]), [[2, '折叠梯', 3], [9, '榨汁机', 1]], '迁移保留 v1 工具，不用种子覆盖');
    const rentals = await api(srv, 'GET', '/api/rentals');
    assert.deepEqual(rentals.json.rentals.map((r) => r.id), [23, 22, 21], 'v1 视图保留原 id 倒序');
    const r21 = view(await api(srv, 'GET', '/api/reservations/21'));
    assert.equal(r21.status, 'picked_up');
    assert.equal(r21.rent_fee_cents, 4500);
    assert.equal(r21.pickup_code.length, 6);
    assert.equal(r21.created_at, '2026-04-30T01:00:00.000Z');
    const r23 = view(await api(srv, 'GET', '/api/reservations/23'));
    assert.equal(r23.status, 'returned');
    assert.equal(r23.returned_on, '2026-04-12');
    assert.equal(r23.refund_cents, 6000);
    const av = await api(srv, 'GET', '/api/tools?start=2026-05-02&end=2026-05-04');
    assert.equal(av.json.tools.find((t) => t.id === 2).available_units, 1, '2 条 out 占用 2 个单元');

    // 重启幂等
    await srv.stop();
    srv = await startServer({ dbPath, now: NOW });
    const again = await api(srv, 'GET', '/api/rentals');
    assert.equal(again.json.rentals.length, 3, '重启不得重复迁移');
    const fresh = view(await api(srv, 'POST', '/api/reservations', makeBody(2, '2026-06-10', '2026-06-12', '13911110016')));
    assert.ok(fresh.id > 23, `新预订 id 应大于旧最大 id：${fresh.id}`);
    const newAv = await api(srv, 'GET', '/api/tools?start=2026-06-10&end=2026-06-12');
    assert.equal(newAv.json.tools.find((t) => t.id === 2).available_units, 2);
  } finally {
    await srv?.stop();
    try {
      rmSync(dir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
  }
});

test('v2-15 v1 兼容层：手工租出映射、归还逾期结算', async () => {
  await fresh(async (srv) => {
    const created = await api(srv, 'POST', '/api/rentals', {
      tool_id: 3,
      borrower_name: '兼容甲',
      borrower_phone: '13911110017',
      start_date: '2026-04-25',
      end_date: '2026-04-28'
    });
    ok(created, 201, 'v1 create');
    const rental = created.json.rental;
    assert.equal(rental.status, 'out');
    const listed = await api(srv, 'GET', '/api/reservations?phone=13911110017');
    const r = listed.json.reservations[0];
    assert.equal(r.id, rental.id);
    assert.equal(r.status, 'picked_up');
    assert.equal(r.picked_up_on, '2026-05-02');
    assert.equal(r.rent_fee_cents, 4500);
    assert.ok(!('pickup_code' in rental), 'v1 视图不泄露取件码');

    // clock 05-02，end 04-28 → 逾期 4 天；1500×4×2=12000 > 押金 8000 → 退 0、补 4000
    const ret = await api(srv, 'POST', `/api/rentals/${rental.id}/return`);
    ok(ret, 200, 'v1 return');
    assert.equal(ret.json.rental.status, 'returned');
    const after = view(await api(srv, 'GET', `/api/reservations/${rental.id}`));
    assert.equal(after.late_fee_cents, 12000);
    assert.equal(after.refund_cents, 0);
    assert.equal(after.balance_due_cents, 4000);
    assert.equal(after.version, 2);
    err(await api(srv, 'POST', `/api/rentals/${rental.id}/return`), 409, 'INVALID_STATE', '重复 v1 归还');

    const reserved = view(await api(srv, 'POST', '/api/reservations', makeBody(7, '2026-06-10', '2026-06-12', '13911110018')));
    err(await api(srv, 'POST', `/api/rentals/${reserved.id}/return`), 409, 'INVALID_STATE', 'v1 归还 reserved');
  });
});
