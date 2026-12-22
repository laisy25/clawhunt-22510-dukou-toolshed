import { getDb } from './db.js';
import { ApiError } from './errors.js';

const PHONE_RE = /^1[3-9]\d{9}$/;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function isValidDate(value) {
  if (typeof value !== 'string' || !DATE_RE.test(value)) return false;
  const [y, m, d] = value.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

export function daysBetween(start, end) {
  const toUtc = (s) => {
    const [y, m, d] = s.split('-').map(Number);
    return Date.UTC(y, m - 1, d);
  };
  return Math.round((toUtc(end) - toUtc(start)) / 86400000);
}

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

export function toRental(row) {
  return {
    id: row.id,
    tool_id: row.tool_id,
    borrower_name: row.borrower_name,
    borrower_phone: row.borrower_phone,
    start_date: row.start_date,
    end_date: row.end_date,
    status: row.status,
    created_at: row.created_at
  };
}

export function listTools() {
  const db = getDb();
  return db.prepare('SELECT * FROM tools ORDER BY id ASC').all().map(toTool);
}

export function listRentals(status = null) {
  if (status !== null && status !== undefined && status !== '') {
    if (status !== 'out' && status !== 'returned') {
      throw new ApiError(400, 'VALIDATION_ERROR', 'status 只能是 out 或 returned', { field: 'status' });
    }
    return getDb().prepare('SELECT * FROM rentals WHERE status = ? ORDER BY id DESC').all(status).map(toRental);
  }
  return getDb().prepare('SELECT * FROM rentals ORDER BY id DESC').all().map(toRental);
}

function validateRentalInput(body) {
  if (!Number.isInteger(body.tool_id) || body.tool_id <= 0) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'tool_id 必须是正整数', { field: 'tool_id' });
  }
  if (typeof body.borrower_name !== 'string' || body.borrower_name.trim().length < 1 || body.borrower_name.trim().length > 20) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'borrower_name 须为 1–20 个字符', { field: 'borrower_name' });
  }
  if (typeof body.borrower_phone !== 'string' || !PHONE_RE.test(body.borrower_phone)) {
    throw new ApiError(400, 'VALIDATION_ERROR', 'borrower_phone 须为 11 位手机号', { field: 'borrower_phone' });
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

export function createRental(body) {
  validateRentalInput(body);
  const db = getDb();
  const tool = db.prepare('SELECT * FROM tools WHERE id = ?').get(body.tool_id);
  if (!tool || !tool.active) {
    throw new ApiError(404, 'NOT_FOUND', '工具不存在或已下架', { field: 'tool_id' });
  }
  const createdAt = new Date().toISOString();
  const info = db
    .prepare(
      'INSERT INTO rentals (tool_id, borrower_name, borrower_phone, start_date, end_date, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)'
    )
    .run(
      tool.id,
      body.borrower_name.trim(),
      body.borrower_phone,
      body.start_date,
      body.end_date,
      'out',
      createdAt
    );
  const row = db.prepare('SELECT * FROM rentals WHERE id = ?').get(Number(info.lastInsertRowid));
  return toRental(row);
}

export function returnRental(id) {
  if (!Number.isInteger(id) || id <= 0) {
    throw new ApiError(404, 'NOT_FOUND', '租借记录不存在');
  }
  const db = getDb();
  const row = db.prepare('SELECT * FROM rentals WHERE id = ?').get(id);
  if (!row) throw new ApiError(404, 'NOT_FOUND', '租借记录不存在');
  if (row.status !== 'out') throw new ApiError(409, 'INVALID_STATE', '该租借记录已归还，不能重复归还');
  db.prepare("UPDATE rentals SET status = 'returned' WHERE id = ?").run(id);
  return toRental(db.prepare('SELECT * FROM rentals WHERE id = ?').get(id));
}
