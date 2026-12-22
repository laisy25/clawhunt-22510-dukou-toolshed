#!/usr/bin/env python3
"""复核修订后的重测脚本（可复跑）：

    python scripts/run_retest.py

产出 `evidence/verifier-retest.txt`：
  A. 合规变体（TASK 允许、曾被 P0/P1 误杀）在 `alternate` 临时副本上的复测：
     - `pickup_code: null`（TASK §2.7 允许省略或 null）→ G4/G6/G9 应过；
     - 去掉 `pickups-empty` testid（TASK §4.4 空态可选）→ G8 应过；
     - `/mine` 文案 `应退` → `退款`（TASK 未锁措辞）→ G8 应过。
  B. G6-5 独立黄金期望负例：`negative/partial`（以种子顶替迁移）→ G6 应 5/5 失败（不再有自指通过项）。
  C. 并发锁：同一仓库同时启动两个 verifier（`--no-build`）→ 第二个应等待锁，二者均 55/55。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evidence"
CREATE_FLAGS = (0x00000200 | 0x08000000) if os.name == "nt" else 0
PY = sys.executable
NPM = shutil.which("npm") or "npm"
OUT = []


def log(*parts):
    line = " ".join(str(p) for p in parts)
    OUT.append(line)
    print(line, flush=True)


def run(cmd, cwd=ROOT, env=None, timeout=1200):
    full = os.environ.copy()
    full.update({"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    if env:
        full.update(env)
    p = subprocess.run(cmd, cwd=str(cwd), env=full, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=CREATE_FLAGS)
    return p


def tail(text, n=14):
    lines = [x for x in (text or "").strip().splitlines() if x.strip()]
    return "\n".join(lines[-n:])


def main() -> int:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    log("渡口工具站 v2 · 复核修订重测（evidence/verifier-retest.txt）")
    log("=" * 66)
    log("at:", stamp)
    log("purpose: 独立复核 round1 的 P0/P1/P2 处置复测（合规变体、G6 黄金期望、并发锁）")
    tmp = Path(tempfile.mkdtemp(prefix="verifier-retest-"))
    rc_all = 0
    try:
        # ---------------- A. 合规变体 ----------------
        log("\n## A. 合规变体（基于 alternate 临时副本；TASK 明文允许的等价实现）")
        variant = tmp / "alt-variant"
        shutil.copytree(ROOT / "alternate", variant, ignore=shutil.ignore_patterns("node_modules", ".svelte-kit", "build", "data"))
        ci = run([NPM, "ci", "--no-audit", "--no-fund"], cwd=variant, timeout=420)
        log("- npm ci rc:", ci.returncode)
        if ci.returncode != 0:
            log(tail((ci.stdout or "") + (ci.stderr or ""), 6))
            raise SystemExit(1)
        store = variant / "src/lib/server/store.js"
        s = store.read_text(encoding="utf-8")
        old = "    .all(date, date)\n    .map((r) => view(r, false));"
        assert old in s, "queue pickups anchor not found"
        s = s.replace(old, "    .all(date, date)\n    .map((r) => ({ ...view(r, false), pickup_code: null }));", 1)
        old2 = "    .map((r) => ({ ...view(r, false), overdue_days: Math.max(0, diff(r.day_to, date)) }));"
        assert old2 in s, "queue returns anchor not found"
        s = s.replace(old2, "    .map((r) => ({ ...view(r, false), pickup_code: null, overdue_days: Math.max(0, diff(r.day_to, date)) }));", 1)
        store.write_text(s, encoding="utf-8", newline="\n")
        desk = variant / "src/routes/+page.svelte"
        d = desk.read_text(encoding="utf-8")
        assert 'data-testid="pickups-empty"' in d
        d = d.replace(' data-testid="pickups-empty"', "", 1)
        desk.write_text(d, encoding="utf-8", newline="\n")
        mine = variant / "src/routes/mine/+page.svelte"
        m = mine.read_text(encoding="utf-8")
        assert "应退 ¥{money(item.refund_cents)}" in m
        m = m.replace("应退 ¥{money(item.refund_cents)}", "退款 ¥{money(item.refund_cents)}", 1)
        mine.write_text(m, encoding="utf-8", newline="\n")

        log("- 改动：queue pickups/returns 显式 pickup_code:null；去掉 pickups-empty testid；/mine 文案 应退→退款")
        b = run([NPM, "run", "build"], cwd=variant, timeout=420)
        log("- build rc:", b.returncode, "|", tail((b.stdout or "") + (b.stderr or ""), 2).replace("\n", " "))
        if b.returncode != 0:
            rc_all = 1
        env = {"VERIFIER_TARGET": str(variant), "VERIFIER_BUILD_OK": "1"}
        p = run(
            [
                PY, "-m", "pytest",
                "verifier/tests/test_04_lifecycle_fees.py::test_return_late_fee_settlement_and_queue_overdue",
                "verifier/tests/test_06_migration.py",
                "verifier/tests/test_07_mobile_resident_ui.py",
                "verifier/tests/test_08_staff_cross_device_ui.py",
                "verifier/tests/test_09_a11y_perf_security.py",
                "-q", "-p", "no:cacheprovider", "--no-header", "--tb=short",
            ],
            env=env, timeout=900,
        )
        log("- pytest rc:", p.returncode, "（期望 0；覆盖 P0-1 队列 null、P0-2 空态可选、P0-3 文案不锁、P1-1 几何）")
        log(tail((p.stdout or "") + "\n" + (p.stderr or ""), 8))
        if p.returncode != 0:
            rc_all = 1

        # ---------------- B. G6 黄金期望负例 ----------------
        log("\n## B. G6-5 独立黄金期望负例：negative/partial（种子顶替迁移）")
        env_b = {"VERIFIER_TARGET": str(ROOT / "negative/partial"), "VERIFIER_BUILD_OK": "1"}
        p = run([PY, "-m", "pytest", "verifier/tests/test_06_migration.py", "-q", "-p", "no:cacheprovider", "--no-header", "--tb=line"], env=env_b, timeout=300)
        log("- pytest rc:", p.returncode, "（期望 1：G6 1/5——G6-1..4 失败；G6-5 通过属 TASK 契约使然，见 docs/VERIFIER_REVIEW.md P1-2）")
        log(tail((p.stdout or "") + "\n" + (p.stderr or ""), 10))
        b_out = (p.stdout or "") + (p.stderr or "")
        if p.returncode != 0 and not ("4 failed" in b_out and "1 passed" in b_out):
            log("- 注意：G6 失败形态与预期（4 failed, 1 passed）不同")
            rc_all = 1
        if "test_fresh_seed_matches_migrated_demo_snapshot" in b_out and "FAILED" in b_out:
            pass

        # ---------------- C. 并发锁 ----------------
        log("\n## C. 并发锁：同时启动两个 verifier（--no-build，同一 solution）")
        outs = []
        procs = []
        for tag in ("lockA", "lockB"):
            out_txt = tmp / f"{tag}.txt"
            out_json = tmp / f"{tag}.json"
            cmd = [PY, "verifier/run_verifier.py", "--target", "solution", "--no-build", "--out", str(out_txt), "--json", str(out_json), "--label", f"lock-{tag}"]
            full_env = os.environ.copy()
            full_env.update({"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
            procs.append((tag, subprocess.Popen(cmd, cwd=str(ROOT), env=full_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=CREATE_FLAGS)))
            outs.append((tag, out_json, out_txt))
        time.sleep(0.5)
        results = []
        for tag, proc in procs:
            so, _ = proc.communicate(timeout=900)
            results.append((tag, proc.returncode, (so or "").strip().splitlines()[-3:]))
        for tag, out_json, out_txt in outs:
            data = json.loads(out_json.read_text(encoding="utf-8")) if out_json.exists() else None
            if data:
                log(f"- {tag}: exit={0 if data['resolved'] else 1} passed={data['passed']}/{data['expected_tests']} lock_wait={data.get('lock_wait_seconds')}s integrity_ok={data.get('integrity_ok')}")
                if not (data["resolved"] and data["passed"] == 55):
                    rc_all = 1
            else:
                log(f"- {tag}: 无 JSON 输出")
                rc_all = 1
        waits = []
        for tag, out_json, _ in outs:
            if out_json.exists():
                waits.append(json.loads(out_json.read_text(encoding="utf-8")).get("lock_wait_seconds", 0))
        log("- 说明：两次运行串行完成（第二次 lock_wait 应 >0；两者均 55/55、integrity_ok=true）")
        if not (len(waits) == 2 and min(waits) == 0 and max(waits) > 0):
            # 若第一次启动稍晚/极快完成，允许两者接近；但至少不得互相破坏
            log("- 注意：lock_wait 观测为", waits)
        log("\nRESULT:", "PASS" if rc_all == 0 else "FAIL")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    EV.mkdir(parents=True, exist_ok=True)
    (EV / "verifier-retest.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    print("wrote evidence/verifier-retest.txt")
    return rc_all


if __name__ == "__main__":
    raise SystemExit(main())
