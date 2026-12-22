#!/usr/bin/env python3
"""重建 verifier 的独立夹具（确定性；不依赖候选代码）。

- fixtures/legacy_v1.db：独立的 v1 存量库（4 件工具、7 条租借；id 有意与演示种子不同），
  用来验证迁移是数据驱动而非硬编码种子。
- fixtures/demo_v1.db：与 TASK §1.3 演示快照一致的 v1 库（8 件工具、6 条租借），
  用来验证“全新库种子 == v1 演示库迁移”的一致性。
- fixtures/canonical_v1/：v1 既有测试的权威副本（从 task/workspace/tests 复制，防候选掏空测试）。

用法（仓库根目录）：python verifier/data/make_fixtures.py
"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

VERIFIER = Path(__file__).resolve().parent.parent
FIXTURES = VERIFIER / "fixtures"
REPO = VERIFIER.parent

V1_SCHEMA = """
CREATE TABLE tools (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  daily_fee_cents INTEGER NOT NULL,
  deposit_cents INTEGER NOT NULL,
  total_units INTEGER NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE rentals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tool_id INTEGER NOT NULL REFERENCES tools(id),
  borrower_name TEXT NOT NULL,
  borrower_phone TEXT NOT NULL,
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('out', 'returned')),
  created_at TEXT NOT NULL
);
"""

# ---- 独立存量库（与演示种子不同；全部为虚构合成数据）
LEGACY_TOOLS = [
    (1, "电锤", "power", 2600, 16000, 2),
    (2, "折叠梯", "home", 1500, 8000, 3),
    (3, "单反相机", "outdoor", 3500, 30000, 1),
    (7, "榨汁机", "home", 900, 6000, 2),
]
LEGACY_RENTALS = [
    (11, 1, "赵一", "13900002001", "2026-05-01", "2026-05-04", "out", "2026-04-30T01:00:00.000Z"),
    (12, 2, "钱二", "13900002002", "2026-05-02", "2026-05-05", "out", "2026-04-30T02:00:00.000Z"),
    (13, 2, "孙三", "13900002003", "2026-05-02", "2026-05-04", "out", "2026-04-30T03:00:00.000Z"),
    (14, 3, "李四", "13900002004", "2026-05-03", "2026-05-06", "out", "2026-04-30T04:00:00.000Z"),
    (15, 1, "周五", "13900002005", "2026-04-10", "2026-04-12", "returned", "2026-04-09T01:00:00.000Z"),
    (16, 7, "吴六", "13900002006", "2026-04-15", "2026-04-17", "returned", "2026-04-14T01:00:00.000Z"),
    (17, 2, "郑七", "13900002007", "2026-04-20", "2026-04-22", "returned", "2026-04-19T01:00:00.000Z"),
]

# ---- 演示快照（与 TASK §1.3 一致）
DEMO_TOOLS = [
    (1, "充电式电钻", "power", 1800, 12000, 4),
    (2, "角磨机", "power", 2200, 15000, 2),
    (3, "折叠人字梯", "home", 1500, 8000, 3),
    (4, "家用缝纫机", "home", 1200, 10000, 2),
    (5, "双人露营帐篷", "outdoor", 2500, 20000, 3),
    (6, "户外移动电源", "outdoor", 2000, 16000, 2),
    (7, "手推搬运车", "home", 1000, 5000, 2),
    (8, "高压清洗机", "home", 2800, 18000, 1),
]
DEMO_RENTALS = [
    (1, 1, "王立", "13800001001", "2026-05-01", "2026-05-04", "out", "2026-04-30T01:00:00.000Z"),
    (2, 3, "李禾", "13800001002", "2026-05-02", "2026-05-05", "out", "2026-04-30T02:00:00.000Z"),
    (3, 5, "周岚", "13800001003", "2026-05-03", "2026-05-06", "out", "2026-04-30T03:00:00.000Z"),
    (4, 2, "陈默", "13800001004", "2026-05-04", "2026-05-07", "out", "2026-04-30T04:00:00.000Z"),
    (5, 1, "苏禾", "13800001005", "2026-04-20", "2026-04-22", "returned", "2026-04-19T02:00:00.000Z"),
    (6, 4, "顾青", "13800001006", "2026-04-25", "2026-04-28", "returned", "2026-04-24T02:00:00.000Z"),
]


def build_db(path: Path, tools, rentals) -> None:
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    try:
        con.executescript(V1_SCHEMA)
        con.executemany("INSERT INTO tools (id, name, category, daily_fee_cents, deposit_cents, total_units, active) VALUES (?,?,?,?,?,?,1)", tools)
        con.executemany(
            "INSERT INTO rentals (id, tool_id, borrower_name, borrower_phone, start_date, end_date, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
            rentals,
        )
        con.commit()
    finally:
        con.close()


def sync_canonical() -> None:
    src = REPO / "task" / "workspace" / "tests"
    dst = FIXTURES / "canonical_v1"
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("v1.test.mjs", "harness.mjs"):
        shutil.copyfile(src / name, dst / name)


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    build_db(FIXTURES / "legacy_v1.db", LEGACY_TOOLS, LEGACY_RENTALS)
    build_db(FIXTURES / "demo_v1.db", DEMO_TOOLS, DEMO_RENTALS)
    sync_canonical()
    for name in ("legacy_v1.db", "demo_v1.db", "canonical_v1/v1.test.mjs", "canonical_v1/harness.mjs"):
        p = FIXTURES / name
        print(f"fixture: {p.relative_to(REPO).as_posix()}  ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
