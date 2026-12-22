// 独立替代实现（alternate）的数据层：与参考解完全不同的表名/列名/组织方式，
// 只通过 HTTP 契约对齐（外部行为相同）。单文件 store + 单 catch-all API。
import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { createHash, randomInt } from 'node:crypto';

const DB_FILE = process.env.TOOLSHED_DB || path.resolve(process.cwd(), 'data', 'toolshed.db');
const RAW_NOW = (process.env.TOOLSHED_NOW || '').trim();
const PHONE = /^1[3-9]\d{9}$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;

export class ApiError extends Error {
  constructor(status, code, message, details = undefined) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// ---------------------------------------------------------------- 时钟 / 日期

function clockDate() {
  if (RAW_NOW) {
    if (DAY.test(RAW_NOW)) {
      const d = new Date(`${RAW_NOW}T00:00:00+08:00`);
      if (!Number.isNaN(d.getTime())) return d;
    }
    const p = new Date(RAW_NOW);
    if (!Number.isNaN(p.getTime())) return p;
  }
  return new Date();
}
export function today() {
  return new Date(clockDate().getTime() + 8 * 3600 * 1000).toISOString().slice(0, 10);
}
function stamp() {
  return clockDate().toISOString();
}
function utc(day) {
  const [y, m, d] = day.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}
function validDay(day) {
  if (typeof day !== 'string' || !DAY.test(day)) return false;
  const [y, m, d] = day.split('-').map(Number);
  const t = new Date(Date.UTC(y, m - 1, d));
  return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d;
}
function diff(a, b) {
  return Math.round((utc(b) - utc(a)) / 86400000);
}
export function plusDays(day, n) {
  return new Date(utc(day) + n * 86400000).toISOString().slice(0, 10);
}

// ---------------------------------------------------------------- 种子（与 TASK 契约一致）

const SEED_ITEMS = [
  [1, '充电式电钻', 'power', 1800, 12000, 4],
  [2, '角磨机', 'power', 2200, 15000, 2],
  [3, '折叠人字梯', 'home', 1500, 8000, 3],
  [4, '家用缝纫机', 'home', 1200, 10000, 2],
  [5, '双人露营帐篷', 'outdoor', 2500, 20000, 3],
  [6, '户外移动电源', 'outdoor', 2000, 16000, 2],
  [7, '手推搬运车', 'home', 1000, 5000, 2],
  [8, '高压清洗机', 'home', 2800, 18000, 1]
];
const DEMO = [
  [1, 1, '王立', '13800001001', '2026-05-01', '2026-05-04', 'out', '2026-04-30T01:00:00.000Z'],
  [2, 3, '李禾', '13800001002', '2026-05-02', '2026-05-05', 'out', '2026-04-30T02:00:00.000Z'],
  [3, 5, '周岚', '13800001003', '2026-05-03', '2026-05-06', 'out', '2026-04-30T03:00:00.000Z'],
  [4, 2, '陈默', '13800001004', '2026-05-04', '2026-05-07', 'out', '2026-04-30T04:00:00.000Z'],
  [5, 1, '苏禾', '13800001005', '2026-04-20', '2026-04-22', 'returned', '2026-04-19T02:00:00.000Z'],
  [6, 4, '顾青', '13800001006', '2026-04-25', '2026-04-28', 'returned', '2026-04-24T02:00:00.000Z']
];
const SECTIONS = ['power', 'outdoor', 'home'];

function metaCode(id) {
  return String(100000 + ((Number(id) * 7919 + 137) % 900000));
}

const DDL = `
CREATE TABLE IF NOT EXISTS catalog (
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  section TEXT NOT NULL,
  rate INTEGER NOT NULL,
  deposit INTEGER NOT NULL,
  stock INTEGER NOT NULL,
  on_sale INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS copies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item INTEGER NOT NULL REFERENCES catalog(id),
  tag TEXT NOT NULL UNIQUE,
  usable INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item INTEGER NOT NULL REFERENCES catalog(id),
  copy INTEGER NOT NULL REFERENCES copies(id),
  renter TEXT NOT NULL,
  contact TEXT NOT NULL,
  day_from TEXT NOT NULL,
  day_to TEXT NOT NULL,
  stage TEXT NOT NULL CHECK (stage IN ('reserved','picked_up','returned','cancelled')),
  code TEXT NOT NULL,
  rate INTEGER NOT NULL,
  deposit INTEGER NOT NULL,
  rent INTEGER NOT NULL,
  late_fee INTEGER NOT NULL DEFAULT 0,
  damage_fee INTEGER NOT NULL DEFAULT 0,
  refund INTEGER NOT NULL DEFAULT 0,
  extra_due INTEGER NOT NULL DEFAULT 0,
  rev INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  changed_at TEXT NOT NULL,
  took_on TEXT,
  gave_on TEXT,
  CHECK (day_to > day_from)
);
CREATE INDEX IF NOT EXISTS idx_orders_contact ON orders (contact, id);
CREATE INDEX IF NOT EXISTS idx_orders_copy ON orders (copy, stage, day_from, day_to);
CREATE TABLE IF NOT EXISTS idem (
  route TEXT NOT NULL,
  token TEXT NOT NULL,
  sig TEXT NOT NULL,
  order_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (route, token)
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
`;

// ---------------------------------------------------------------- 连接 / 初始化 / 迁移

let cached = null;

function table(db, name) {
  return Boolean(db.prepare("SELECT 1 AS x FROM sqlite_master WHERE type='table' AND name=?").get(name));
}
function busy(err) {
  return Boolean(err) && (err.errcode === 5 || err.errcode === 6 || /database is locked|SQLITE_BUSY/i.test(String(err.message || '')));
}
function pause(ms) {
  try {
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
  } catch {
    /* ignore */
  }
}

function insertCopy(db, item) {
  for (let i = 1; i <= item.stock; i += 1) db.prepare('INSERT INTO copies (item, tag, usable) VALUES (?, ?, 1)').run(item.id, `T${item.id}-${i}`);
}

function insertSeedOrder(db, src) {
  const it = db.prepare('SELECT * FROM catalog WHERE id = ?').get(src.item);
  if (!it) return false;
  const copies = db.prepare('SELECT * FROM copies WHERE item = ? ORDER BY id').all(it.id);
  if (!copies.length) return false;
  const taken = db.prepare("SELECT 1 AS x FROM orders WHERE copy = ? AND stage IN ('reserved','picked_up') AND day_from < ? AND day_to > ?");
  let copy = copies[0].id;
  for (const c of copies) {
    if (!c.usable) continue;
    if (!taken.get(c.id, src.to, src.from)) {
      copy = c.id;
      break;
    }
  }
  const done = src.stage === 'returned';
  const days = Math.max(0, diff(src.from, src.to));
  db.prepare(
    `INSERT INTO orders (id, item, copy, renter, contact, day_from, day_to, stage, code, rate, deposit, rent, late_fee, damage_fee, refund, extra_due, rev, created_at, changed_at, took_on, gave_on)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, 0, 1, ?, ?, ?, ?)`
  ).run(src.id, it.id, copy, src.who, src.tel, src.from, src.to, done ? 'returned' : 'picked_up', metaCode(src.id), it.rate, it.deposit, it.rate * days, done ? it.deposit : 0, src.at, src.at, src.from, done ? src.to : null);
  return true;
}

function seedFresh(db) {
  const add = db.prepare('INSERT INTO catalog (id, title, section, rate, deposit, stock, on_sale) VALUES (?, ?, ?, ?, ?, ?, 1)');
  for (const row of SEED_ITEMS) add.run(...row);
  for (const it of db.prepare('SELECT * FROM catalog ORDER BY id').all()) insertCopy(db, it);
  for (const row of DEMO) {
    insertSeedOrder(db, { id: row[0], item: row[1], who: row[2], tel: row[3], from: row[4], to: row[5], stage: row[6], at: row[7] });
  }
  db.prepare("INSERT INTO meta (k, v) VALUES ('layout', 'alt-v2') ON CONFLICT(k) DO UPDATE SET v = excluded.v").run();
}

function adoptLegacy(db) {
  // 把 v1 的 tools 复制进 catalog；把 rentals 转成 orders（保留 id）；旧表改名归档
  db.prepare('INSERT INTO catalog (id, title, section, rate, deposit, stock, on_sale) SELECT id, name, category, daily_fee_cents, deposit_cents, total_units, active FROM tools').run();
  for (const it of db.prepare('SELECT * FROM catalog ORDER BY id').all()) insertCopy(db, it);
  const old = db.prepare('SELECT * FROM rentals ORDER BY id').all();
  for (const r of old) {
    insertSeedOrder(db, { id: r.id, item: r.tool_id, who: r.borrower_name, tel: r.borrower_phone, from: r.start_date, to: r.end_date, stage: r.status === 'returned' ? 'returned' : 'out', at: r.created_at });
  }
  db.exec('ALTER TABLE rentals RENAME TO old_rentals_archive');
  db.prepare("INSERT INTO meta (k, v) VALUES ('layout', 'alt-v2') ON CONFLICT(k) DO UPDATE SET v = excluded.v").run();
}

function boot(db) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    let locked = false;
    try {
      db.exec('BEGIN IMMEDIATE');
    } catch (err) {
      if (busy(err) && attempt < 39) {
        pause(20 + attempt * 10);
        continue;
      }
      throw err;
    }
    try {
      const hasCatalog = table(db, 'catalog');
      const hasOrders = table(db, 'orders');
      const hasTools = table(db, 'tools');
      const hasRentals = table(db, 'rentals');
      db.exec(DDL);
      if (!hasCatalog && !hasTools) {
        seedFresh(db);
      } else if (!hasCatalog && hasTools) {
        adoptLegacy(db);
      } else {
        const n = db.prepare('SELECT COUNT(*) AS n FROM copies').get().n;
        if (n === 0) for (const it of db.prepare('SELECT * FROM catalog ORDER BY id').all()) insertCopy(db, it);
        if (!hasOrders && hasRentals) adoptLegacy(db);
      }
      db.exec('COMMIT');
      return;
    } catch (err) {
      locked = busy(err);
      try {
        db.exec('ROLLBACK');
      } catch {
        /* ignore */
      }
      if (locked && attempt < 39) {
        pause(20 + attempt * 10);
        continue;
      }
      throw err;
    }
  }
}

function db() {
  if (cached) return cached;
  fs.mkdirSync(path.dirname(DB_FILE), { recursive: true });
  const conn = new DatabaseSync(DB_FILE);
  conn.exec('PRAGMA busy_timeout = 5000;');
  try {
    conn.exec('PRAGMA journal_mode = WAL;');
  } catch {
    /* ignore */
  }
  conn.exec('PRAGMA foreign_keys = ON;');
  boot(conn);
  cached = conn;
  return cached;
}

function tx(fn) {
  const conn = db();
  for (let attempt = 0; attempt < 40; attempt += 1) {
    try {
      conn.exec('BEGIN IMMEDIATE');
    } catch (err) {
      if (busy(err) && attempt < 39) {
        pause(15 + attempt * 10);
        continue;
      }
      throw err;
    }
    try {
      const out = fn(conn);
      conn.exec('COMMIT');
      return out;
    } catch (err) {
      try {
        conn.exec('ROLLBACK');
      } catch {
        /* ignore */
      }
      if (busy(err) && attempt < 39) {
        pause(15 + attempt * 10);
        continue;
      }
      throw err;
    }
  }
  throw new Error('transaction retry exhausted');
}

// ---------------------------------------------------------------- 视图映射

const ORDER_SQL = `SELECT o.*, c.title AS title, c.section AS section, p.tag AS tag FROM orders o JOIN catalog c ON c.id = o.item JOIN copies p ON p.id = o.copy`;

function view(row, withCode = true) {
  const out = {
    id: row.id,
    tool_id: row.item,
    tool_name: row.title,
    tool_category: row.section,
    unit_id: row.copy,
    unit_code: row.tag,
    borrower_name: row.renter,
    borrower_phone: row.contact,
    start_date: row.day_from,
    end_date: row.day_to,
    status: row.stage,
    daily_fee_cents: row.rate,
    deposit_cents: row.deposit,
    rent_fee_cents: row.rent,
    late_fee_cents: row.late_fee,
    damage_fee_cents: row.damage_fee,
    refund_cents: row.refund,
    balance_due_cents: row.extra_due,
    version: row.rev,
    created_at: row.created_at,
    updated_at: row.changed_at,
    picked_up_on: row.took_on,
    returned_on: row.gave_on
  };
  if (withCode) out.pickup_code = row.code;
  return out;
}
function v1View(row) {
  return {
    id: row.id,
    tool_id: row.item,
    borrower_name: row.renter,
    borrower_phone: row.contact,
    start_date: row.day_from,
    end_date: row.day_to,
    status: row.stage === 'picked_up' ? 'out' : 'returned',
    created_at: row.created_at
  };
}
function one(conn, id) {
  if (!Number.isInteger(id) || id <= 0) throw new ApiError(404, 'NOT_FOUND', '预订不存在');
  const row = conn.prepare(`${ORDER_SQL} WHERE o.id = ?`).get(id);
  if (!row) throw new ApiError(404, 'NOT_FOUND', '预订不存在');
  return row;
}

// ---------------------------------------------------------------- 目录 / 可借

function freeCopy(conn, itemId, from, to) {
  const copies = conn.prepare('SELECT * FROM copies WHERE item = ? AND usable = 1 ORDER BY id').all(itemId);
  const used = conn.prepare("SELECT 1 AS x FROM orders WHERE copy = ? AND stage IN ('reserved','picked_up') AND day_from < ? AND day_to > ?");
  for (const c of copies) if (!used.get(c.id, to, from)) return c;
  return null;
}
function freeCount(conn, itemId, from, to) {
  return conn
    .prepare(
      `SELECT COUNT(*) AS n FROM copies p WHERE p.item = ? AND p.usable = 1 AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.copy = p.id AND o.stage IN ('reserved','picked_up') AND o.day_from < ? AND o.day_to > ?)`
    )
    .get(itemId, to, from).n;
}
function checkRange(from, to, maxDays) {
  if (!validDay(from)) throw new ApiError(400, 'VALIDATION_ERROR', 'start 须为 YYYY-MM-DD 合法日期', { field: 'start' });
  if (!validDay(to)) throw new ApiError(400, 'VALIDATION_ERROR', 'end 须为 YYYY-MM-DD 合法日期', { field: 'end' });
  const n = diff(from, to);
  if (n <= 0) throw new ApiError(400, 'VALIDATION_ERROR', 'end 必须晚于 start', { field: 'end' });
  if (maxDays && n > maxDays) throw new ApiError(400, 'VALIDATION_ERROR', `区间最长 ${maxDays} 天`, { field: 'end' });
  return n;
}

export function toolList({ q = null, section = null, from = null, to = null } = {}) {
  const hasFrom = from !== null && from !== undefined && from !== '';
  const hasTo = to !== null && to !== undefined && to !== '';
  if (hasFrom !== hasTo) throw new ApiError(400, 'VALIDATION_ERROR', 'start 与 end 必须同时提供', { field: hasFrom ? 'end' : 'start' });
  let withAvail = false;
  if (hasFrom) {
    checkRange(from, to, 31);
    withAvail = true;
  }
  const conn = db();
  const needle = String(q ?? '').trim().toLowerCase();
  const sec = String(section ?? '').trim();
  const rows = conn.prepare('SELECT * FROM catalog WHERE on_sale = 1 ORDER BY id').all();
  const items = rows
    .filter((r) => (!sec || r.section === sec) && (!needle || r.title.toLowerCase().includes(needle)))
    .map((r) => {
      const t = { id: r.id, name: r.title, category: r.section, daily_fee_cents: r.rate, deposit_cents: r.deposit, total_units: r.stock, active: r.on_sale };
      if (withAvail) t.available_units = freeCount(conn, r.id, from, to);
      return t;
    });
  return { tools: items, categories: SECTIONS };
}

// ---------------------------------------------------------------- 订单（预订）

function idemKey(raw) {
  if (raw === null || raw === undefined || raw === '') return null;
  if (typeof raw !== 'string' || raw.length > 128 || !/^[\x21-\x7e]+$/.test(raw)) throw new ApiError(400, 'VALIDATION_ERROR', 'Idempotency-Key 须为 1–128 位可见 ASCII', { field: 'Idempotency-Key' });
  return raw;
}
function baseFields(body) {
  if (!Number.isInteger(body.tool_id) || body.tool_id <= 0) throw new ApiError(400, 'VALIDATION_ERROR', 'tool_id 必须是正整数', { field: 'tool_id' });
  if (typeof body.borrower_name !== 'string' || body.borrower_name.trim().length < 1 || body.borrower_name.trim().length > 20) throw new ApiError(400, 'VALIDATION_ERROR', 'borrower_name 须为 1–20 个字符', { field: 'borrower_name' });
  if (typeof body.borrower_phone !== 'string' || !PHONE.test(body.borrower_phone)) throw new ApiError(400, 'VALIDATION_ERROR', 'borrower_phone 须为 11 位大陆手机号', { field: 'borrower_phone' });
  if (!validDay(body.start_date)) throw new ApiError(400, 'VALIDATION_ERROR', 'start_date 须为 YYYY-MM-DD 合法日期', { field: 'start_date' });
  if (!validDay(body.end_date)) throw new ApiError(400, 'VALIDATION_ERROR', 'end_date 须为 YYYY-MM-DD 合法日期', { field: 'end_date' });
  if (diff(body.start_date, body.end_date) <= 0) throw new ApiError(400, 'VALIDATION_ERROR', 'end_date 必须晚于 start_date', { field: 'end_date' });
}
function revCheck(body) {
  if (!Number.isInteger(body.expected_version) || body.expected_version < 1) throw new ApiError(400, 'VALIDATION_ERROR', 'expected_version 必须是正整数', { field: 'expected_version' });
}

export function orderCreate(body, rawKey) {
  const key = idemKey(rawKey);
  baseFields(body);
  const sig = createHash('sha256').update(JSON.stringify({ t: body.tool_id, a: body.start_date, b: body.end_date, n: body.borrower_name.trim(), p: body.borrower_phone })).digest('hex');
  return tx((conn) => {
    if (key) {
      const hit = conn.prepare("SELECT * FROM idem WHERE route = 'order.create' AND token = ?").get(key);
      if (hit) {
        if (hit.sig !== sig) throw new ApiError(409, 'IDEMPOTENCY_CONFLICT', '相同 Idempotency-Key 对应的请求内容不一致');
        const row = conn.prepare(`${ORDER_SQL} WHERE o.id = ?`).get(hit.order_id);
        if (row) return { status: 200, reservation: view(row) };
      }
    }
    const days = diff(body.start_date, body.end_date);
    if (days > 14) throw new ApiError(400, 'VALIDATION_ERROR', '单次借用最长 14 天', { field: 'end_date' });
    const now = today();
    if (body.start_date < now) throw new ApiError(400, 'VALIDATION_ERROR', 'start_date 不能早于今天', { field: 'start_date' });
    if (diff(now, body.start_date) > 60) throw new ApiError(400, 'VALIDATION_ERROR', 'start_date 不能晚于今天起 60 天', { field: 'start_date' });
    const item = conn.prepare('SELECT * FROM catalog WHERE id = ?').get(body.tool_id);
    if (!item) throw new ApiError(404, 'NOT_FOUND', '工具不存在', { field: 'tool_id' });
    if (!item.on_sale) throw new ApiError(409, 'TOOL_INACTIVE', '该工具已下架，暂不可借');
    const copy = freeCopy(conn, item.id, body.start_date, body.end_date);
    if (!copy) throw new ApiError(409, 'NO_UNIT_AVAILABLE', '所选日期内该工具暂无可借单元');
    const at = stamp();
    const info = conn
      .prepare(
        `INSERT INTO orders (item, copy, renter, contact, day_from, day_to, stage, code, rate, deposit, rent, rev, created_at, changed_at)
         VALUES (?, ?, ?, ?, ?, ?, 'reserved', ?, ?, ?, ?, 1, ?, ?)`
      )
      .run(item.id, copy.id, body.borrower_name.trim(), body.borrower_phone, body.start_date, body.end_date, String(randomInt(100000, 1000000)), item.rate, item.deposit, item.rate * days, at, at);
    const id = Number(info.lastInsertRowid);
    if (key) conn.prepare("INSERT INTO idem (route, token, sig, order_id, created_at) VALUES ('order.create', ?, ?, ?, ?)").run(key, sig, id, at);
    return { status: 201, reservation: view(one(conn, id)) };
  });
}

export function orderGet(id) {
  return view(one(db(), id));
}

export function orderList({ phone = null, status = null, limit = null, cursor = null } = {}) {
  if (typeof phone !== 'string' || !PHONE.test(phone)) throw new ApiError(400, 'VALIDATION_ERROR', 'phone 须为 11 位大陆手机号', { field: 'phone' });
  let lim = 10;
  if (limit !== null && limit !== undefined && limit !== '') {
    const n = Number(limit);
    if (!Number.isInteger(n) || n < 1 || n > 50) throw new ApiError(400, 'VALIDATION_ERROR', 'limit 须为 1–50 的整数', { field: 'limit' });
    lim = n;
  }
  let cur = null;
  if (cursor !== null && cursor !== undefined && cursor !== '') {
    const n = Number(cursor);
    if (!Number.isInteger(n) || n < 1) throw new ApiError(400, 'VALIDATION_ERROR', 'cursor 须为正整数', { field: 'cursor' });
    cur = n;
  }
  if (status !== null && status !== undefined && status !== '' && !['reserved', 'picked_up', 'returned', 'cancelled'].includes(status)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'status 取值非法', { field: 'status' });
  }
  const conn = db();
  const where = ['o.contact = ?'];
  const args = [phone];
  if (status) {
    where.push('o.stage = ?');
    args.push(status);
  }
  if (cur !== null) {
    where.push('o.id < ?');
    args.push(cur);
  }
  const rows = conn.prepare(`${ORDER_SQL} WHERE ${where.join(' AND ')} ORDER BY o.id DESC LIMIT ?`).all(...args, lim + 1);
  const more = rows.length > lim;
  const page = rows.slice(0, lim);
  return { reservations: page.map((r) => view(r)), next_cursor: more ? page[page.length - 1].id : null, has_more: more };
}

export function orderExtend(id, body) {
  revCheck(body);
  if (!validDay(body.new_end_date)) throw new ApiError(400, 'VALIDATION_ERROR', 'new_end_date 须为 YYYY-MM-DD 合法日期', { field: 'new_end_date' });
  return tx((conn) => {
    const row = one(conn, id);
    if (row.rev !== body.expected_version) throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.rev });
    if (row.stage !== 'reserved' && row.stage !== 'picked_up') throw new ApiError(409, 'INVALID_STATE', '仅待取件或在借的预订可以续期');
    const add = diff(row.day_to, body.new_end_date);
    if (add <= 0) throw new ApiError(400, 'VALIDATION_ERROR', 'new_end_date 必须晚于当前 end_date', { field: 'new_end_date' });
    if (diff(row.day_from, body.new_end_date) > 14) throw new ApiError(400, 'VALIDATION_ERROR', '续期后总时长不能超过 14 天', { field: 'new_end_date' });
    const jam = conn.prepare("SELECT 1 AS x FROM orders WHERE copy = ? AND id != ? AND stage IN ('reserved','picked_up') AND day_from < ? AND day_to > ?").get(row.copy, row.id, body.new_end_date, row.day_to);
    if (jam) throw new ApiError(409, 'NO_UNIT_AVAILABLE', '续期时段已被占用，无法续期');
    conn.prepare('UPDATE orders SET day_to = ?, rent = rent + ?, rev = rev + 1, changed_at = ? WHERE id = ?').run(body.new_end_date, row.rate * add, stamp(), row.id);
    return view(one(conn, row.id));
  });
}

export function orderCancel(id, body) {
  revCheck(body);
  return tx((conn) => {
    const row = one(conn, id);
    if (row.rev !== body.expected_version) throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.rev });
    if (row.stage !== 'reserved') throw new ApiError(409, 'INVALID_STATE', '仅待取件的预订可以取消');
    conn.prepare("UPDATE orders SET stage = 'cancelled', rev = rev + 1, changed_at = ? WHERE id = ?").run(stamp(), row.id);
    return view(one(conn, row.id));
  });
}

export function orderPickup(id, body) {
  revCheck(body);
  if (typeof body.pickup_code !== 'string' || body.pickup_code.length < 1) throw new ApiError(400, 'VALIDATION_ERROR', 'pickup_code 必须是字符串', { field: 'pickup_code' });
  return tx((conn) => {
    const row = one(conn, id);
    if (row.rev !== body.expected_version) throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.rev });
    if (row.code !== body.pickup_code) throw new ApiError(403, 'INVALID_PICKUP_CODE', '取件码不正确');
    if (row.stage !== 'reserved') throw new ApiError(409, 'INVALID_STATE', '该预订当前状态不可取件');
    const now = today();
    if (now < row.day_from || now > row.day_to) throw new ApiError(409, 'PICKUP_WINDOW_CLOSED', '不在可取件日期范围内（start_date 至 end_date 之间）');
    conn.prepare("UPDATE orders SET stage = 'picked_up', took_on = ?, rev = rev + 1, changed_at = ? WHERE id = ?").run(now, stamp(), row.id);
    return view(one(conn, row.id));
  });
}

function calc(row, gaveOn, damage) {
  const lateDays = Math.max(0, diff(row.day_to, gaveOn));
  const lateFee = lateDays * row.rate * 2;
  const total = lateFee + damage;
  return { lateDays, lateFee, damage, refund: Math.max(0, row.deposit - total), due: Math.max(0, total - row.deposit) };
}

export function orderReturn(id, body) {
  revCheck(body);
  if (body.condition !== 'good' && body.condition !== 'damaged') throw new ApiError(400, 'VALIDATION_ERROR', 'condition 只能是 good 或 damaged', { field: 'condition' });
  let damage = 0;
  if (body.condition === 'damaged') {
    if (!Number.isInteger(body.damage_fee_cents) || body.damage_fee_cents < 100 || body.damage_fee_cents > 1000000) throw new ApiError(400, 'VALIDATION_ERROR', 'damaged 时 damage_fee_cents 须为 100–1000000 的整数（分）', { field: 'damage_fee_cents' });
    damage = body.damage_fee_cents;
  } else if (body.damage_fee_cents !== undefined && body.damage_fee_cents !== null && body.damage_fee_cents !== 0) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'condition=good 时不得填写 damage_fee_cents', { field: 'damage_fee_cents' });
  }
  return tx((conn) => {
    const row = one(conn, id);
    if (row.rev !== body.expected_version) throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.rev });
    if (row.stage !== 'picked_up') throw new ApiError(409, 'INVALID_STATE', '仅已取出的预订可以归还');
    const on = today();
    const s = calc(row, on, damage);
    conn.prepare(
      `UPDATE orders SET stage = 'returned', late_fee = ?, damage_fee = ?, refund = ?, extra_due = ?, gave_on = ?, rev = rev + 1, changed_at = ? WHERE id = ?`
    ).run(s.lateFee, s.damage, s.refund, s.due, on, stamp(), row.id);
    const fresh = one(conn, row.id);
    return {
      reservation: view(fresh),
      settlement: { returned_on: on, late_days: s.lateDays, late_fee_cents: s.lateFee, damage_fee_cents: s.damage, deposit_cents: fresh.deposit, refund_cents: s.refund, balance_due_cents: s.due }
    };
  });
}

// ---------------------------------------------------------------- 柜台 / 统计 / 单元

export function queue(dateArg = null) {
  const date = dateArg === null || dateArg === undefined || dateArg === '' ? today() : dateArg;
  if (!validDay(date)) throw new ApiError(400, 'VALIDATION_ERROR', 'date 须为 YYYY-MM-DD 合法日期', { field: 'date' });
  const conn = db();
  const pickups = conn
    .prepare(`${ORDER_SQL} WHERE o.stage = 'reserved' AND o.day_from <= ? AND o.day_to >= ? ORDER BY o.day_from, o.id`)
    .all(date, date)
    .map((r) => view(r, false));
  const returns = conn
    .prepare(`${ORDER_SQL} WHERE o.stage = 'picked_up' ORDER BY o.day_to, o.id`)
    .all()
    .map((r) => ({ ...view(r, false), overdue_days: Math.max(0, diff(r.day_to, date)) }));
  return { date, pickups, returns };
}

export function stats({ from = null, to = null } = {}) {
  const a = from === null || from === undefined || from === '' ? today() : from;
  const b = to === null || to === undefined || to === '' ? today() : to;
  if (!validDay(a)) throw new ApiError(400, 'VALIDATION_ERROR', 'from 须为 YYYY-MM-DD 合法日期', { field: 'from' });
  if (!validDay(b)) throw new ApiError(400, 'VALIDATION_ERROR', 'to 须为 YYYY-MM-DD 合法日期', { field: 'to' });
  const span = diff(a, b);
  if (span < 0) throw new ApiError(400, 'VALIDATION_ERROR', 'to 不能早于 from', { field: 'to' });
  if (span > 90) throw new ApiError(400, 'VALIDATION_ERROR', '统计区间最长 90 天', { field: 'to' });
  const conn = db();
  const agg = conn.prepare(`SELECT COUNT(*) AS n, COALESCE(SUM(rent),0) AS rent, COALESCE(SUM(late_fee),0) AS late, COALESCE(SUM(damage_fee),0) AS dmg, COALESCE(SUM(refund),0) AS refund, COALESCE(SUM(extra_due),0) AS due FROM orders WHERE stage = 'returned' AND gave_on >= ? AND gave_on <= ?`).get(a, b);
  const asOf = today();
  const reserved = conn.prepare("SELECT COUNT(*) AS n FROM orders WHERE stage = 'reserved'").get().n;
  const picked = conn.prepare("SELECT COUNT(*) AS n FROM orders WHERE stage = 'picked_up'").get().n;
  const overdue = conn.prepare("SELECT COUNT(*) AS n FROM orders WHERE stage = 'picked_up' AND day_to < ?").get(asOf).n;
  const held = conn.prepare("SELECT COALESCE(SUM(deposit),0) AS n FROM orders WHERE stage = 'picked_up'").get().n;
  return {
    from: a,
    to: b,
    as_of: asOf,
    returns: { count: agg.n, rent_fee_cents: agg.rent, late_fee_cents: agg.late, damage_fee_cents: agg.dmg, refund_cents: agg.refund, balance_due_cents: agg.due },
    current: { reserved, picked_up: picked, overdue, deposits_held_cents: held }
  };
}

export function unitList() {
  const rows = db().prepare('SELECT p.*, c.title AS title FROM copies p JOIN catalog c ON c.id = p.item ORDER BY p.item, p.id').all();
  return { units: rows.map((r) => ({ id: r.id, tool_id: r.item, tool_name: r.title, code: r.tag, status: r.usable ? 'available' : 'maintenance' })) };
}

export function unitMaintenance(id, body) {
  if (typeof body.maintenance !== 'boolean') throw new ApiError(400, 'VALIDATION_ERROR', 'maintenance 必须是布尔值', { field: 'maintenance' });
  return tx((conn) => {
    if (!Number.isInteger(id) || id <= 0) throw new ApiError(404, 'NOT_FOUND', '单元不存在');
    const row = conn.prepare('SELECT * FROM copies WHERE id = ?').get(id);
    if (!row) throw new ApiError(404, 'NOT_FOUND', '单元不存在');
    if (body.maintenance) {
      const used = conn.prepare("SELECT COUNT(*) AS n FROM orders WHERE copy = ? AND stage IN ('reserved','picked_up')").get(id).n;
      if (used > 0) throw new ApiError(409, 'UNIT_IN_USE', '该单元仍有待取件或在借记录，不能转为维护');
    }
    conn.prepare('UPDATE copies SET usable = ? WHERE id = ?').run(body.maintenance ? 0 : 1, id);
    return { unit: { id: row.id, tool_id: row.item, code: row.tag, status: body.maintenance ? 'maintenance' : 'available' } };
  });
}

// ---------------------------------------------------------------- v1 兼容层

export function legacyList(status = null) {
  const conn = db();
  let where = "o.stage IN ('picked_up','returned')";
  if (status === 'out') where = "o.stage = 'picked_up'";
  else if (status === 'returned') where = "o.stage = 'returned'";
  else if (status !== null && status !== undefined && status !== '') throw new ApiError(400, 'VALIDATION_ERROR', 'status 只能是 out 或 returned', { field: 'status' });
  return conn.prepare(`${ORDER_SQL} WHERE ${where} ORDER BY o.id DESC`).all().map(v1View);
}

export function legacyCreate(body) {
  baseFields(body);
  return tx((conn) => {
    const item = conn.prepare('SELECT * FROM catalog WHERE id = ?').get(body.tool_id);
    if (!item) throw new ApiError(404, 'NOT_FOUND', '工具不存在', { field: 'tool_id' });
    if (!item.on_sale) throw new ApiError(409, 'TOOL_INACTIVE', '该工具已下架，暂不可借');
    const copy = freeCopy(conn, item.id, body.start_date, body.end_date);
    if (!copy) throw new ApiError(409, 'NO_UNIT_AVAILABLE', '所选日期内该工具暂无可借单元');
    const days = diff(body.start_date, body.end_date);
    const at = stamp();
    const info = conn
      .prepare(
        `INSERT INTO orders (item, copy, renter, contact, day_from, day_to, stage, code, rate, deposit, rent, rev, created_at, changed_at, took_on)
         VALUES (?, ?, ?, ?, ?, ?, 'picked_up', ?, ?, ?, ?, 1, ?, ?, ?)`
      )
      .run(item.id, copy.id, body.borrower_name.trim(), body.borrower_phone, body.start_date, body.end_date, String(randomInt(100000, 1000000)), item.rate, item.deposit, item.rate * days, at, at, today());
    return v1View(one(conn, Number(info.lastInsertRowid)));
  });
}

export function legacyReturn(id) {
  return tx((conn) => {
    const row = one(conn, id);
    if (row.stage !== 'picked_up') throw new ApiError(409, 'INVALID_STATE', '该租借记录当前状态不可归还');
    const on = today();
    const s = calc(row, on, 0);
    conn.prepare(`UPDATE orders SET stage = 'returned', late_fee = ?, damage_fee = 0, refund = ?, extra_due = ?, gave_on = ?, rev = rev + 1, changed_at = ? WHERE id = ?`).run(s.lateFee, s.refund, s.due, on, stamp(), row.id);
    return v1View(one(conn, row.id));
  });
}
