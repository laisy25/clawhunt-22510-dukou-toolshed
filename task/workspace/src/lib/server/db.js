import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { TOOLS, DEMO_RENTALS } from './seed.js';

const DEFAULT_DB_PATH = path.resolve(process.cwd(), 'data', 'toolshed.db');
let instance = null;

function open() {
  const dbPath = process.env.TOOLSHED_DB || DEFAULT_DB_PATH;
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new DatabaseSync(dbPath);
  db.exec('PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000; PRAGMA foreign_keys = ON;');
  db.exec(`
    CREATE TABLE IF NOT EXISTS tools (
      id INTEGER PRIMARY KEY,
      name TEXT NOT NULL,
      category TEXT NOT NULL,
      daily_fee_cents INTEGER NOT NULL,
      deposit_cents INTEGER NOT NULL,
      total_units INTEGER NOT NULL,
      active INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS rentals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      tool_id INTEGER NOT NULL REFERENCES tools(id),
      borrower_name TEXT NOT NULL,
      borrower_phone TEXT NOT NULL,
      start_date TEXT NOT NULL,
      end_date TEXT NOT NULL,
      status TEXT NOT NULL CHECK (status IN ('out', 'returned')),
      created_at TEXT NOT NULL
    );
  `);

  const toolCount = db.prepare('SELECT COUNT(*) AS n FROM tools').get().n;
  if (toolCount === 0) {
    // 首次启动：写入演示目录 + 演示租借快照（全部为虚构合成数据）。
    db.exec('BEGIN IMMEDIATE');
    try {
      const insertTool = db.prepare(
        'INSERT INTO tools (id, name, category, daily_fee_cents, deposit_cents, total_units, active) VALUES (?, ?, ?, ?, ?, ?, 1)'
      );
      for (const tool of TOOLS) {
        insertTool.run(tool.id, tool.name, tool.category, tool.daily_fee_cents, tool.deposit_cents, tool.total_units);
      }
      const insertRental = db.prepare(
        'INSERT INTO rentals (id, tool_id, borrower_name, borrower_phone, start_date, end_date, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'
      );
      for (const rental of DEMO_RENTALS) {
        insertRental.run(
          rental.id,
          rental.tool_id,
          rental.borrower_name,
          rental.borrower_phone,
          rental.start_date,
          rental.end_date,
          rental.status,
          rental.created_at
        );
      }
      db.exec('COMMIT');
    } catch (err) {
      db.exec('ROLLBACK');
      throw err;
    }
  }
  return db;
}

export function getDb() {
  if (!instance) instance = open();
  return instance;
}
