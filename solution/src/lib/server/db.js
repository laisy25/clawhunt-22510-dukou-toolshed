import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { TOOLS, DEMO_RENTALS } from './seed.js';
import { daysBetween } from './dates.js';

const DEFAULT_DB_PATH = path.resolve(process.cwd(), 'data', 'toolshed.db');
let instance = null;

function sleepSync(ms) {
  try {
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
  } catch {
    /* ignore */
  }
}

function isBusy(err) {
  return Boolean(err) && (err.errcode === 5 || err.errcode === 6 || /database is locked|SQLITE_BUSY/i.test(String(err.message || '')));
}

const SCHEMA = `
CREATE TABLE IF NOT EXISTS tools (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  daily_fee_cents INTEGER NOT NULL,
  deposit_cents INTEGER NOT NULL,
  total_units INTEGER NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS tool_units (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tool_id INTEGER NOT NULL REFERENCES tools(id),
  code TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'maintenance'))
);
CREATE TABLE IF NOT EXISTS reservations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tool_id INTEGER NOT NULL REFERENCES tools(id),
  unit_id INTEGER NOT NULL REFERENCES tool_units(id),
  borrower_name TEXT NOT NULL,
  borrower_phone TEXT NOT NULL,
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('reserved', 'picked_up', 'returned', 'cancelled')),
  pickup_code TEXT NOT NULL,
  daily_fee_cents INTEGER NOT NULL,
  deposit_cents INTEGER NOT NULL,
  rent_fee_cents INTEGER NOT NULL,
  late_fee_cents INTEGER NOT NULL DEFAULT 0,
  damage_fee_cents INTEGER NOT NULL DEFAULT 0,
  refund_cents INTEGER NOT NULL DEFAULT 0,
  balance_due_cents INTEGER NOT NULL DEFAULT 0,
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  picked_up_on TEXT,
  picked_up_at TEXT,
  returned_on TEXT,
  returned_at TEXT,
  CHECK (end_date > start_date)
);
CREATE INDEX IF NOT EXISTS idx_reservations_phone ON reservations (borrower_phone, id);
CREATE INDEX IF NOT EXISTS idx_reservations_unit ON reservations (unit_id, status, start_date, end_date);
CREATE TABLE IF NOT EXISTS idempotency_keys (
  endpoint TEXT NOT NULL,
  idem_key TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  reservation_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (endpoint, idem_key)
);
CREATE TABLE IF NOT EXISTS schema_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
`;

/** 迁移/种子行的 6 位取件码：确定性生成（新建预订请用随机码）。 */
export function legacyPickupCode(id) {
  return String(100000 + ((Number(id) * 7919 + 137) % 900000));
}

function tableExists(db, name) {
  return Boolean(db.prepare("SELECT 1 AS x FROM sqlite_master WHERE type = 'table' AND name = ?").get(name));
}

function setMeta(db, key, value) {
  db.prepare('INSERT INTO schema_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value').run(key, String(value));
}

function seedCatalog(db) {
  const insert = db.prepare(
    'INSERT INTO tools (id, name, category, daily_fee_cents, deposit_cents, total_units, active) VALUES (?, ?, ?, ?, ?, ?, 1)'
  );
  for (const tool of TOOLS) {
    insert.run(tool.id, tool.name, tool.category, tool.daily_fee_cents, tool.deposit_cents, tool.total_units);
  }
}

function createUnits(db) {
  const existing = db.prepare('SELECT COUNT(*) AS n FROM tool_units').get().n;
  if (existing > 0) return;
  const insert = db.prepare('INSERT INTO tool_units (tool_id, code, status) VALUES (?, ?, ?)');
  const tools = db.prepare('SELECT * FROM tools ORDER BY id ASC').all();
  for (const tool of tools) {
    for (let i = 1; i <= tool.total_units; i += 1) {
      insert.run(tool.id, `T${tool.id}-${i}`, 'available');
    }
  }
}

/**
 * 把一条 v1 租借（或演示种子）按 v2 模型写入 reservations：
 *  - out → picked_up；returned → returned；保留原 id；
 *  - 单元分配：该工具下 id 最小、状态 available、且与已写入的阻塞预订（reserved/picked_up）在 [start, end) 不重叠的单元；
 *    没有空闲则回落到该工具 id 最小的单元（脏数据兜底）；
 *  - 金额快照：rent_fee = daily_fee × 天数；returned 行视作按期归还（late=0、damage=0、refund=deposit、balance=0、returned_on=end_date）。
 */
function insertLegacyLike(db, src) {
  const tool = db.prepare('SELECT * FROM tools WHERE id = ?').get(src.tool_id);
  if (!tool) return false;
  const units = db.prepare('SELECT * FROM tool_units WHERE tool_id = ? ORDER BY id ASC').all(tool.id);
  if (!units.length) return false;
  const clashStmt = db.prepare(
    "SELECT 1 AS x FROM reservations WHERE unit_id = ? AND status IN ('reserved', 'picked_up') AND start_date < ? AND end_date > ?"
  );
  let chosen = units[0].id;
  for (const unit of units) {
    if (unit.status !== 'available') continue;
    if (!clashStmt.get(unit.id, src.end_date, src.start_date)) {
      chosen = unit.id;
      break;
    }
  }
  const returned = src.status === 'returned';
  const status = returned ? 'returned' : 'picked_up';
  const days = Math.max(0, daysBetween(src.start_date, src.end_date));
  const rentFee = tool.daily_fee_cents * days;
  const deposit = tool.deposit_cents;
  db.prepare(
    `INSERT INTO reservations
      (id, tool_id, unit_id, borrower_name, borrower_phone, start_date, end_date, status, pickup_code,
       daily_fee_cents, deposit_cents, rent_fee_cents, late_fee_cents, damage_fee_cents, refund_cents, balance_due_cents,
       version, created_at, updated_at, picked_up_on, picked_up_at, returned_on, returned_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, 0, 1, ?, ?, ?, NULL, ?, NULL)`
  ).run(
    src.id,
    tool.id,
    chosen,
    src.borrower_name,
    src.borrower_phone,
    src.start_date,
    src.end_date,
    status,
    legacyPickupCode(src.id),
    tool.daily_fee_cents,
    deposit,
    rentFee,
    returned ? deposit : 0,
    src.created_at,
    src.created_at,
    src.start_date,
    returned ? src.end_date : null
  );
  return true;
}

function seedDemoReservations(db) {
  let n = 0;
  for (const rental of DEMO_RENTALS) {
    if (insertLegacyLike(db, rental)) n += 1;
  }
  return n;
}

function migrateLegacyRentals(db) {
  let n = 0;
  const rows = db.prepare('SELECT * FROM rentals ORDER BY id ASC').all();
  for (const rental of rows) {
    if (insertLegacyLike(db, rental)) n += 1;
  }
  return n;
}

/**
 * 启动初始化（幂等）：
 *  - 全新库：建表 → 种子工具/单元/演示预订；
 *  - v1 库（有 tools、无 reservations）：建 v2 表 → 展开单元 → 迁移 rentals（原 id 保留）→ 旧表改名归档；
 *  - 已迁移/v2 库：只补齐缺失单元，不动任何已有行。
 * 全程在 BEGIN IMMEDIATE 内完成，两个进程同时首启也不会重复种子或重复迁移。
 */
function initDb(db) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    try {
      db.exec('BEGIN IMMEDIATE');
    } catch (err) {
      if (isBusy(err) && attempt < 39) {
        sleepSync(20 + attempt * 10);
        continue;
      }
      throw err;
    }
    try {
      const hadTools = tableExists(db, 'tools');
      const hadReservations = tableExists(db, 'reservations');
      const hadLegacyRentals = tableExists(db, 'rentals');
      db.exec(SCHEMA);
      if (!hadTools) {
        seedCatalog(db);
        createUnits(db);
        seedDemoReservations(db);
        setMeta(db, 'schema_version', '2');
      } else if (!hadReservations) {
        createUnits(db);
        const migrated = hadLegacyRentals ? migrateLegacyRentals(db) : 0;
        if (migrated === 0) seedDemoReservations(db);
        setMeta(db, 'schema_version', '2');
        if (hadLegacyRentals) db.exec('ALTER TABLE rentals RENAME TO rentals_v1_archive');
      } else {
        createUnits(db);
      }
      db.exec('COMMIT');
      return;
    } catch (err) {
      try {
        db.exec('ROLLBACK');
      } catch {
        /* ignore */
      }
      if (isBusy(err) && attempt < 39) {
        sleepSync(20 + attempt * 10);
        continue;
      }
      throw err;
    }
  }
  throw new Error('数据库初始化超时（持续 BUSY）');
}

function open() {
  const dbPath = process.env.TOOLSHED_DB || DEFAULT_DB_PATH;
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec('PRAGMA busy_timeout = 5000;');
  try {
    db.exec('PRAGMA journal_mode = WAL;');
  } catch {
    /* 已有其他连接时 WAL 切换可能失败；后续重试事务仍受 busy_timeout 保护 */
  }
  db.exec('PRAGMA foreign_keys = ON;');
  initDb(db);
  return db;
}

export function getDb() {
  if (!instance) instance = open();
  return instance;
}

/** 写事务：BEGIN IMMEDIATE + 同步执行 + 遇到 BUSY 退避重试；fn 内不得 await。 */
export function withTx(fn) {
  const db = getDb();
  let lastErr = null;
  for (let attempt = 0; attempt < 40; attempt += 1) {
    try {
      db.exec('BEGIN IMMEDIATE');
    } catch (err) {
      lastErr = err;
      if (isBusy(err) && attempt < 39) {
        sleepSync(15 + attempt * 10);
        continue;
      }
      throw err;
    }
    try {
      const out = fn(db);
      db.exec('COMMIT');
      return out;
    } catch (err) {
      try {
        db.exec('ROLLBACK');
      } catch {
        /* ignore */
      }
      lastErr = err;
      if (isBusy(err) && attempt < 39) {
        sleepSync(15 + attempt * 10);
        continue;
      }
      throw err;
    }
  }
  throw lastErr ?? new Error('写事务失败');
}
