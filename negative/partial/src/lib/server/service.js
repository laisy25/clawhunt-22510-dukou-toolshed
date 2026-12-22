import { createHash, randomInt } from 'node:crypto';
import { getDb, withTx } from './db.js';
import { ApiError } from './errors.js';
import { today, isoNow } from './clock.js';
import { CATEGORIES } from './seed.js';
import { addDays, daysBetween, isValidDate } from './dates.js';

const PHONE_RE = /^1[3-9]\d{9}$/;
const IDEM_ENDPOINT = 'POST /api/reservations';
const RESERVATION_STATUSES = ['reserved', 'picked_up', 'returned', 'cancelled'];

const RESERVATION_SELECT = `
  SELECT r.*, t.name AS tool_name, t.category AS tool_category, u.code AS unit_code
  FROM reservations r
  JOIN tools t ON t.id = r.tool_id
  JOIN tool_units u ON u.id = r.unit_id
`;

// ---------------------------------------------------------------- 视图映射

export function toTool(row) {
  return {
    id: row.id,
    name: row.name,
    category: row.category,
    daily_fee_cents: row.daily_fee_cents,
    deposit_cents: row.deposit_cents,
    total_units: row.total_units,
    active: row.active
  };
}

export function reservationView(row, { includeCode = true } = {}) {
  const view = {
    id: row.id,
    tool_id: row.tool_id,
    tool_name: row.tool_name,
    tool_category: row.tool_category,
    unit_id: row.unit_id,
    unit_code: row.unit_code,
    borrower_name: row.borrower_name,
    borrower_phone: row.borrower_phone,
    start_date: row.start_date,
    end_date: row.end_date,
    status: row.status,
    daily_fee_cents: row.daily_fee_cents,
    deposit_cents: row.deposit_cents,
    rent_fee_cents: row.rent_fee_cents,
    late_fee_cents: row.late_fee_cents,
    damage_fee_cents: row.damage_fee_cents,
    refund_cents: row.refund_cents,
    balance_due_cents: row.balance_due_cents,
    version: row.version,
    created_at: row.created_at,
    updated_at: row.updated_at,
    picked_up_on: row.picked_up_on,
    returned_on: row.returned_on
  };
  if (includeCode) view.pickup_code = row.pickup_code;
  return view;
}

/** v1 兼容视图：只暴露 out / returned 两种状态。 */
export function toV1Rental(row) {
  return {
    id: row.id,
    tool_id: row.tool_id,
    borrower_name: row.borrower_name,
    borrower_phone: row.borrower_phone,
    start_date: row.start_date,
    end_date: row.end_date,
    status: row.status === 'picked_up' ? 'out' : 'returned',
    created_at: row.created_at
  };
}

function getReservationRow(db, id) {
  return db.prepare(`${RESERVATION_SELECT} WHERE r.id = ?`).get(id);
}

function rowOr404(db, id) {
  if (!Number.isInteger(id) || id <= 0) throw new ApiError(404, 'NOT_FOUND', '预订不存在');
  const row = getReservationRow(db, id);
  if (!row) throw new ApiError(404, 'NOT_FOUND', '预订不存在');
  return row;
}

// ---------------------------------------------------------------- 校验

function validateIdentity(body) {
  if (!Number.isInteger(body.tool_id) || body.tool_id <= 0) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'tool_id 必须是正整数', { field: 'tool_id' });
  }
  if (typeof body.borrower_name !== 'string' || body.borrower_name.trim().length < 1 || body.borrower_name.trim().length > 20) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'borrower_name 须为 1–20 个字符', { field: 'borrower_name' });
  }
  if (typeof body.borrower_phone !== 'string' || !PHONE_RE.test(body.borrower_phone)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'borrower_phone 须为 11 位大陆手机号', { field: 'borrower_phone' });
  }
  if (!isValidDate(body.start_date)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'start_date 须为 YYYY-MM-DD 合法日期', { field: 'start_date' });
  }
  if (!isValidDate(body.end_date)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'end_date 须为 YYYY-MM-DD 合法日期', { field: 'end_date' });
  }
  if (daysBetween(body.start_date, body.end_date) <= 0) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'end_date 必须晚于 start_date', { field: 'end_date' });
  }
}

function requireVersion(body) {
  if (!Number.isInteger(body.expected_version) || body.expected_version < 1) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'expected_version 必须是正整数', { field: 'expected_version' });
  }
}

function validateDateRange(start, end) {
  if (!isValidDate(start)) throw new ApiError(400, 'VALIDATION_ERROR', 'start 须为 YYYY-MM-DD 合法日期', { field: 'start' });
  if (!isValidDate(end)) throw new ApiError(400, 'VALIDATION_ERROR', 'end 须为 YYYY-MM-DD 合法日期', { field: 'end' });
  const days = daysBetween(start, end);
  if (days <= 0) throw new ApiError(400, 'VALIDATION_ERROR', 'end 必须晚于 start', { field: 'end' });
  return days;
}

function validateIdemKey(rawKey) {
  if (rawKey === null || rawKey === undefined || rawKey === '') return null;
  if (typeof rawKey !== 'string' || rawKey.length < 1 || rawKey.length > 128 || !/^[\x21-\x7e]+$/.test(rawKey)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'Idempotency-Key 须为 1–128 位可见 ASCII 字符', { field: 'Idempotency-Key' });
  }
  return rawKey;
}

function requestHash(body) {
  const normalized = JSON.stringify({
    tool_id: body.tool_id,
    start_date: body.start_date,
    end_date: body.end_date,
    borrower_name: body.borrower_name.trim(),
    borrower_phone: body.borrower_phone
  });
  return createHash('sha256').update(normalized).digest('hex');
}

// ---------------------------------------------------------------- 可借查询

function countAvailable(db, toolId, start, end) {
  const row = db
    .prepare(
      `SELECT COUNT(*) AS n FROM tool_units u
       WHERE u.tool_id = ? AND u.status = 'available'
         AND NOT EXISTS (
           SELECT 1 FROM reservations r
           WHERE r.unit_id = u.id AND r.status IN ('reserved', 'picked_up')
             AND r.start_date < ? AND r.end_date > ?
         )`
    )
    .get(toolId, end, start);
  return row.n;
}

function findFreeUnit(db, toolId, start, end) {
  const units = db.prepare("SELECT * FROM tool_units WHERE tool_id = ? AND status = 'available' ORDER BY id ASC").all(toolId);
  const clash = db.prepare(
    "SELECT 1 AS x FROM reservations WHERE unit_id = ? AND status IN ('reserved', 'picked_up') AND start_date < ? AND end_date > ?"
  );
  for (const unit of units) {
    if (!clash.get(unit.id, end, start)) return unit;
  }
  return null;
}

export function listTools({ q = null, category = null, start = null, end = null } = {}) {
  const hasStart = start !== null && start !== '';
  const hasEnd = end !== null && end !== '';
  if (hasStart !== hasEnd) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'start 与 end 必须同时提供', { field: hasStart ? 'end' : 'start' });
  }
  let withAvailability = false;
  if (hasStart) {
    const days = validateDateRange(start, end);
    if (days > 31) throw new ApiError(400, 'VALIDATION_ERROR', '查询区间最长 31 天', { field: 'end' });
    withAvailability = true;
  }
  const db = getDb();
  const qq = String(q ?? '').trim().toLowerCase();
  const cat = String(category ?? '').trim();
  const rows = db.prepare('SELECT * FROM tools WHERE active = 1 ORDER BY id ASC').all();
  const tools = rows
    .filter((t) => (!cat || t.category === cat) && (!qq || t.name.toLowerCase().includes(qq)))
    .map((t) => {
      const view = toTool(t);
      if (withAvailability) view.available_units = countAvailable(db, t.id, start, end);
      return view;
    });
  return { tools, categories: CATEGORIES };
}

// ---------------------------------------------------------------- 预订

export function createReservation(body, rawKey = null) {
  validateIdemKey(rawKey);
  const key = null; // 半成品：幂等键未接入
  validateIdentity(body);
  const hash = requestHash(body);
  return withTx((db) => {
    if (key) {
      const existing = db.prepare('SELECT * FROM idempotency_keys WHERE endpoint = ? AND idem_key = ?').get(IDEM_ENDPOINT, key);
      if (existing) {
        if (existing.request_hash !== hash) {
          throw new ApiError(409, 'IDEMPOTENCY_CONFLICT', '相同 Idempotency-Key 对应的请求内容不一致');
        }
        const row = getReservationRow(db, existing.reservation_id);
        if (row) return { status: 200, reservation: reservationView(row) };
      }
    }
    const days = daysBetween(body.start_date, body.end_date);
    if (days > 14) throw new ApiError(400, 'VALIDATION_ERROR', '单次借用最长 14 天', { field: 'end_date' });
    const todayStr = today();
    if (body.start_date < todayStr) {
      throw new ApiError(400, 'VALIDATION_ERROR', 'start_date 不能早于今天', { field: 'start_date' });
    }
    if (daysBetween(todayStr, body.start_date) > 60) {
      throw new ApiError(400, 'VALIDATION_ERROR', 'start_date 不能晚于今天起 60 天', { field: 'start_date' });
    }
    const tool = db.prepare('SELECT * FROM tools WHERE id = ?').get(body.tool_id);
    if (!tool) throw new ApiError(404, 'NOT_FOUND', '工具不存在', { field: 'tool_id' });
    if (!tool.active) throw new ApiError(409, 'TOOL_INACTIVE', '该工具已下架，暂不可借');
    const unit = findFreeUnit(db, tool.id, body.start_date, body.end_date);
    if (!unit) throw new ApiError(409, 'NO_UNIT_AVAILABLE', '所选日期内该工具暂无可借单元');
    const nowIso = isoNow();
    const info = db
      .prepare(
        `INSERT INTO reservations
          (tool_id, unit_id, borrower_name, borrower_phone, start_date, end_date, status, pickup_code,
           daily_fee_cents, deposit_cents, rent_fee_cents, version, created_at, updated_at)
         VALUES (?, ?, ?, ?, ?, ?, 'reserved', ?, ?, ?, ?, 1, ?, ?)`
      )
      .run(
        tool.id,
        unit.id,
        body.borrower_name.trim(),
        body.borrower_phone,
        body.start_date,
        body.end_date,
        String(randomInt(100000, 1000000)),
        tool.daily_fee_cents,
        tool.deposit_cents,
        tool.daily_fee_cents * days,
        nowIso,
        nowIso
      );
    const id = Number(info.lastInsertRowid);
    if (key) {
      db.prepare('INSERT INTO idempotency_keys (endpoint, idem_key, request_hash, reservation_id, created_at) VALUES (?, ?, ?, ?, ?)').run(
        IDEM_ENDPOINT,
        key,
        hash,
        id,
        nowIso
      );
    }
    return { status: 201, reservation: reservationView(getReservationRow(db, id)) };
  });
}

export function getReservation(id) {
  return reservationView(rowOr404(getDb(), id));
}

export function listReservations({ phone = null, status = null, limit = null, cursor = null } = {}) {
  if (typeof phone !== 'string' || !PHONE_RE.test(phone)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'phone 须为 11 位大陆手机号', { field: 'phone' });
  }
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
  let statusFilter = null;
  if (status !== null && status !== undefined && status !== '') {
    if (!RESERVATION_STATUSES.includes(status)) throw new ApiError(400, 'VALIDATION_ERROR', 'status 取值非法', { field: 'status' });
    statusFilter = status;
  }
  const db = getDb();
  const where = ['r.borrower_phone = ?'];
  const params = [phone];
  if (statusFilter) {
    where.push('r.status = ?');
    params.push(statusFilter);
  }
  if (cur !== null) {
    where.push('r.id < ?');
    params.push(cur);
  }
  const rows = db
    .prepare(`${RESERVATION_SELECT} WHERE ${where.join(' AND ')} ORDER BY r.id DESC LIMIT ?`)
    .all(...params, lim + 1);
  const hasMore = rows.length > lim;
  const page = rows.slice(0, lim);
  return {
    reservations: page.map((row) => reservationView(row)),
    next_cursor: hasMore ? page[page.length - 1].id : null,
    has_more: hasMore
  };
}

export function extendReservation(id, body) {
  requireVersion(body);
  if (!isValidDate(body.new_end_date)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'new_end_date 须为 YYYY-MM-DD 合法日期', { field: 'new_end_date' });
  }
  return withTx((db) => {
    const row = rowOr404(db, id);
    if (false && row.version !== body.expected_version) {
      throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.version });
    }
    if (row.status !== 'reserved' && row.status !== 'picked_up') {
      throw new ApiError(409, 'INVALID_STATE', '仅待取件或在借的预订可以续期');
    }
    const delta = daysBetween(row.end_date, body.new_end_date);
    if (delta <= 0) {
      throw new ApiError(400, 'VALIDATION_ERROR', 'new_end_date 必须晚于当前 end_date', { field: 'new_end_date' });
    }
    if (daysBetween(row.start_date, body.new_end_date) > 14) {
      throw new ApiError(400, 'VALIDATION_ERROR', '续期后总时长不能超过 14 天', { field: 'new_end_date' });
    }
    const clash = db
      .prepare(
        "SELECT 1 AS x FROM reservations WHERE unit_id = ? AND id != ? AND status IN ('reserved', 'picked_up') AND start_date < ? AND end_date > ?"
      )
      .get(row.unit_id, row.id, body.new_end_date, row.end_date);
    if (clash) throw new ApiError(409, 'NO_UNIT_AVAILABLE', '续期时段已被占用，无法续期');
    const nowIso = isoNow();
    db.prepare(
      'UPDATE reservations SET end_date = ?, rent_fee_cents = rent_fee_cents + ?, version = version + 1, updated_at = ? WHERE id = ?'
    ).run(body.new_end_date, row.daily_fee_cents * delta, nowIso, row.id);
    return reservationView(getReservationRow(db, row.id));
  });
}

export function cancelReservation(id, body) {
  requireVersion(body);
  return withTx((db) => {
    const row = rowOr404(db, id);
    if (false && row.version !== body.expected_version) {
      throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.version });
    }
    if (row.status !== 'reserved') {
      throw new ApiError(409, 'INVALID_STATE', '仅待取件的预订可以取消');
    }
    const nowIso = isoNow();
    db.prepare("UPDATE reservations SET status = 'cancelled', version = version + 1, updated_at = ? WHERE id = ?").run(nowIso, row.id);
    return reservationView(getReservationRow(db, row.id));
  });
}

export function pickupReservation(id, body) {
  requireVersion(body);
  if (typeof body.pickup_code !== 'string' || body.pickup_code.length < 1) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'pickup_code 必须是字符串', { field: 'pickup_code' });
  }
  return withTx((db) => {
    const row = rowOr404(db, id);
    if (false && row.version !== body.expected_version) {
      throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.version });
    }
    if (row.pickup_code !== body.pickup_code) {
      throw new ApiError(403, 'INVALID_PICKUP_CODE', '取件码不正确');
    }
    if (row.status !== 'reserved') {
      throw new ApiError(409, 'INVALID_STATE', '该预订当前状态不可取件');
    }
    const todayStr = today();
    if (todayStr < row.start_date || todayStr > row.end_date) {
      throw new ApiError(409, 'PICKUP_WINDOW_CLOSED', '不在可取件日期范围内（start_date 至 end_date 之间）');
    }
    const nowIso = isoNow();
    db.prepare(
      "UPDATE reservations SET status = 'picked_up', picked_up_on = ?, picked_up_at = ?, version = version + 1, updated_at = ? WHERE id = ?"
    ).run(todayStr, nowIso, nowIso, row.id);
    return reservationView(getReservationRow(db, row.id));
  });
}

function settleReturn(row, returnedOn, damageFee) {
  const lateDays = Math.max(0, daysBetween(row.end_date, returnedOn));
  const lateFee = lateDays * row.daily_fee_cents * 2;
  const total = lateFee + damageFee;
  return {
    lateDays,
    lateFee,
    damageFee,
    refund: Math.max(0, row.deposit_cents - total),
    balanceDue: Math.max(0, total - row.deposit_cents)
  };
}

export function returnReservation(id, body) {
  requireVersion(body);
  if (body.condition !== 'good' && body.condition !== 'damaged') {
    throw new ApiError(400, 'VALIDATION_ERROR', 'condition 只能是 good 或 damaged', { field: 'condition' });
  }
  let damageFee = 0;
  if (body.condition === 'damaged') {
    if (!Number.isInteger(body.damage_fee_cents) || body.damage_fee_cents < 100 || body.damage_fee_cents > 1000000) {
      throw new ApiError(400, 'VALIDATION_ERROR', 'damaged 时 damage_fee_cents 须为 100–1000000 的整数（分）', { field: 'damage_fee_cents' });
    }
    damageFee = body.damage_fee_cents;
  } else if (body.damage_fee_cents !== undefined && body.damage_fee_cents !== null && body.damage_fee_cents !== 0) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'condition=good 时不得填写 damage_fee_cents', { field: 'damage_fee_cents' });
  }
  return withTx((db) => {
    const row = rowOr404(db, id);
    if (false && row.version !== body.expected_version) {
      throw new ApiError(409, 'STALE_VERSION', '预订已被更新，请刷新后重试', { current_version: row.version });
    }
    if (row.status !== 'picked_up') {
      throw new ApiError(409, 'INVALID_STATE', '仅已取出的预订可以归还');
    }
    const returnedOn = today();
    const nowIso = isoNow();
    const s = settleReturn(row, returnedOn, damageFee);
    db.prepare(
      `UPDATE reservations
       SET status = 'returned', late_fee_cents = ?, damage_fee_cents = ?, refund_cents = ?, balance_due_cents = ?,
           returned_on = ?, returned_at = ?, version = version + 1, updated_at = ?
       WHERE id = ?`
    ).run(s.lateFee, s.damageFee, s.refund, s.balanceDue, returnedOn, nowIso, nowIso, row.id);
    const updated = getReservationRow(db, row.id);
    return {
      reservation: reservationView(updated),
      settlement: {
        returned_on: returnedOn,
        late_days: s.lateDays,
        late_fee_cents: s.lateFee,
        damage_fee_cents: s.damageFee,
        deposit_cents: updated.deposit_cents,
        refund_cents: s.refund,
        balance_due_cents: s.balanceDue
      }
    };
  });
}

// ---------------------------------------------------------------- 柜台 / 运营

export function getQueue(dateParam = null) {
  const date = dateParam === null || dateParam === undefined || dateParam === '' ? today() : dateParam;
  if (!isValidDate(date)) throw new ApiError(400, 'VALIDATION_ERROR', 'date 须为 YYYY-MM-DD 合法日期', { field: 'date' });
  const db = getDb();
  const pickups = db
    .prepare(
      `${RESERVATION_SELECT} WHERE r.status = 'reserved' AND r.start_date <= ? AND r.end_date >= ? ORDER BY r.start_date ASC, r.id ASC`
    )
    .all(date, date)
    .map((row) => reservationView(row, { includeCode: false }));
  const returns = db
    .prepare(`${RESERVATION_SELECT} WHERE r.status = 'picked_up' ORDER BY r.end_date ASC, r.id ASC`)
    .all()
    .map((row) => ({
      ...reservationView(row, { includeCode: false }),
      overdue_days: Math.max(0, daysBetween(row.end_date, date))
    }));
  return { date, pickups, returns };
}

export function getStats({ from = null, to = null } = {}) {
  const fromDate = from === null || from === undefined || from === '' ? today() : from;
  const toDate = to === null || to === undefined || to === '' ? today() : to;
  if (!isValidDate(fromDate)) throw new ApiError(400, 'VALIDATION_ERROR', 'from 须为 YYYY-MM-DD 合法日期', { field: 'from' });
  if (!isValidDate(toDate)) throw new ApiError(400, 'VALIDATION_ERROR', 'to 须为 YYYY-MM-DD 合法日期', { field: 'to' });
  const span = daysBetween(fromDate, toDate);
  if (span < 0) throw new ApiError(400, 'VALIDATION_ERROR', 'to 不能早于 from', { field: 'to' });
  if (span > 90) throw new ApiError(400, 'VALIDATION_ERROR', '统计区间最长 90 天', { field: 'to' });
  const db = getDb();
  const agg = db
    .prepare(
      `SELECT COUNT(*) AS count,
              COALESCE(SUM(rent_fee_cents), 0) AS rent_fee_cents,
              COALESCE(SUM(late_fee_cents), 0) AS late_fee_cents,
              COALESCE(SUM(damage_fee_cents), 0) AS damage_fee_cents,
              COALESCE(SUM(refund_cents), 0) AS refund_cents,
              COALESCE(SUM(balance_due_cents), 0) AS balance_due_cents
       FROM reservations WHERE status = 'returned' AND returned_on >= ? AND returned_on <= ?`
    )
    .get(fromDate, toDate);
  const asOf = today();
  const reserved = db.prepare("SELECT COUNT(*) AS n FROM reservations WHERE status = 'reserved'").get().n;
  const pickedUp = db.prepare("SELECT COUNT(*) AS n FROM reservations WHERE status = 'picked_up'").get().n;
  const overdue = db.prepare("SELECT COUNT(*) AS n FROM reservations WHERE status = 'picked_up' AND end_date < ?").get(asOf).n;
  const depositsHeld = db.prepare("SELECT COALESCE(SUM(deposit_cents), 0) AS n FROM reservations WHERE status = 'picked_up'").get().n;
  return {
    from: fromDate,
    to: toDate,
    as_of: asOf,
    returns: {
      count: agg.count,
      rent_fee_cents: agg.rent_fee_cents,
      late_fee_cents: agg.late_fee_cents,
      damage_fee_cents: agg.damage_fee_cents,
      refund_cents: agg.refund_cents,
      balance_due_cents: agg.balance_due_cents
    },
    current: {
      reserved,
      picked_up: pickedUp,
      overdue,
      deposits_held_cents: depositsHeld
    }
  };
}

export function listUnits() {
  const rows = getDb()
    .prepare('SELECT u.*, t.name AS tool_name FROM tool_units u JOIN tools t ON t.id = u.tool_id ORDER BY u.tool_id ASC, u.id ASC')
    .all();
  return {
    units: rows.map((u) => ({ id: u.id, tool_id: u.tool_id, tool_name: u.tool_name, code: u.code, status: u.status }))
  };
}

export function setUnitMaintenance(id, body) {
  if (typeof body.maintenance !== 'boolean') {
    throw new ApiError(400, 'VALIDATION_ERROR', 'maintenance 必须是布尔值', { field: 'maintenance' });
  }
  return withTx((db) => {
    if (!Number.isInteger(id) || id <= 0) throw new ApiError(404, 'NOT_FOUND', '单元不存在');
    const unit = db.prepare('SELECT * FROM tool_units WHERE id = ?').get(id);
    if (!unit) throw new ApiError(404, 'NOT_FOUND', '单元不存在');
    if (body.maintenance) {
      const active = db
        .prepare("SELECT COUNT(*) AS n FROM reservations WHERE unit_id = ? AND status IN ('reserved', 'picked_up')")
        .get(unit.id).n;
      if (active > 0) throw new ApiError(409, 'UNIT_IN_USE', '该单元仍有待取件或在借记录，不能转为维护');
    }
    db.prepare('UPDATE tool_units SET status = ? WHERE id = ?').run(body.maintenance ? 'maintenance' : 'available', unit.id);
    const updated = db.prepare('SELECT * FROM tool_units WHERE id = ?').get(unit.id);
    return { unit: { id: updated.id, tool_id: updated.tool_id, code: updated.code, status: updated.status } };
  });
}

// ---------------------------------------------------------------- v1 兼容层

export function listLegacyRentals(status = null) {
  const db = getDb();
  let where = "r.status IN ('picked_up', 'returned')";
  const params = [];
  if (status !== null && status !== undefined && status !== '') {
    if (status === 'out') {
      where = "r.status = 'picked_up'";
    } else if (status === 'returned') {
      where = "r.status = 'returned'";
    } else {
      throw new ApiError(400, 'VALIDATION_ERROR', 'status 只能是 out 或 returned', { field: 'status' });
    }
  }
  const rows = db.prepare(`${RESERVATION_SELECT} WHERE ${where} ORDER BY r.id DESC`).all(...params);
  return rows.map((row) => toV1Rental(row));
}

export function createLegacyRental(body) {
  validateIdentity(body);
  return withTx((db) => {
    const tool = db.prepare('SELECT * FROM tools WHERE id = ?').get(body.tool_id);
    if (!tool) throw new ApiError(404, 'NOT_FOUND', '工具不存在', { field: 'tool_id' });
    if (!tool.active) throw new ApiError(409, 'TOOL_INACTIVE', '该工具已下架，暂不可借');
    const unit = findFreeUnit(db, tool.id, body.start_date, body.end_date);
    if (!unit) throw new ApiError(409, 'NO_UNIT_AVAILABLE', '所选日期内该工具暂无可借单元');
    const days = daysBetween(body.start_date, body.end_date);
    const nowIso = isoNow();
    const todayStr = today();
    const info = db
      .prepare(
        `INSERT INTO reservations
          (tool_id, unit_id, borrower_name, borrower_phone, start_date, end_date, status, pickup_code,
           daily_fee_cents, deposit_cents, rent_fee_cents, version, created_at, updated_at, picked_up_on, picked_up_at)
         VALUES (?, ?, ?, ?, ?, ?, 'picked_up', ?, ?, ?, ?, 1, ?, ?, ?, ?)`
      )
      .run(
        tool.id,
        unit.id,
        body.borrower_name.trim(),
        body.borrower_phone,
        body.start_date,
        body.end_date,
        String(randomInt(100000, 1000000)),
        tool.daily_fee_cents,
        tool.deposit_cents,
        tool.daily_fee_cents * days,
        nowIso,
        nowIso,
        todayStr,
        nowIso
      );
    return toV1Rental(getReservationRow(db, Number(info.lastInsertRowid)));
  });
}

export function legacyReturnRental(id) {
  return withTx((db) => {
    const row = rowOr404(db, id);
    if (row.status !== 'picked_up') {
      throw new ApiError(409, 'INVALID_STATE', '该租借记录当前状态不可归还');
    }
    const returnedOn = today();
    const nowIso = isoNow();
    const s = settleReturn(row, returnedOn, 0);
    db.prepare(
      `UPDATE reservations
       SET status = 'returned', late_fee_cents = ?, damage_fee_cents = 0, refund_cents = ?, balance_due_cents = ?,
           returned_on = ?, returned_at = ?, version = version + 1, updated_at = ?
       WHERE id = ?`
    ).run(s.lateFee, s.refund, s.balanceDue, returnedOn, nowIso, nowIso, row.id);
    return toV1Rental(getReservationRow(db, row.id));
  });
}

// 供 SSR/页面 load 复用的小工具
export { addDays };
