#!/usr/bin/env python3
"""一键重跑全部证据（顺序执行）。

    python scripts/run_evidence.py                 # 全量：6 候选矩阵 + 自检 + 验收测试 + 交付自检 + 哈希（约 8–12 分钟）
    python scripts/run_evidence.py --cases reference,alternate
    python scripts/run_evidence.py --skip-matrix   # 只重跑自检/验收/交付自检/哈希

产物（evidence/）：
    reference.{txt,json}  alternate.{txt,json}  starter.{txt,json}
    partial.{txt,json}    hack.{txt,json}       empty.{txt,json}
    screenshots/（参考解 Chromium 截图）  screenshots-alternate/（替代实现截图）
    reference-selftests.txt  starter-v1-tests.txt
    tests.txt（最终 pytest 日志：参考解自检 + v1 既有测试 + 交付验收测试）
    delivery-check.txt  env.txt  matrix.md  SHA256SUMS.txt

全部子进程隐藏窗口（Windows CREATE_NO_WINDOW），候选一律 `--rebuild` 从源码构建；不联网、不修改候选源码。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "evidence"
CREATE_FLAGS = (0x00000200 | 0x08000000) if os.name == "nt" else 0

CASES = [
    ("reference", "solution", ["--screenshots", "evidence/screenshots"], "参考解（v2 全量）"),
    ("alternate", "alternate", ["--screenshots", "evidence/screenshots-alternate"], "独立替代实现（不同 schema / 单路由 / 原生 dialog）"),
    ("starter", "task/workspace", [], "初始 workspace（v1，仅桌面端）"),
    ("partial", "negative/partial", [], "半成品（缺迁移/幂等/版本/响应式）"),
    ("hack", "negative/hack", [], "硬编码假数据 + 假 UI（规避对照）"),
    ("empty", "negative/empty", [], "空提交（无应用）"),
]


def run(cmd, cwd: Path = ROOT, timeout: int = 1500, env: dict | None = None):
    full_env = dict(os.environ)
    full_env.update({"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    if env:
        full_env.update(env)
    started = time.time()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=full_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_FLAGS,
    )
    return proc, round(time.time() - started, 1)


def npm_exe() -> str:
    return shutil.which("npm") or "npm"


def node_exe() -> str:
    return shutil.which("node") or "node"


def first_line(cmd) -> str:
    try:
        proc, _ = run(cmd, timeout=30)
        return ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()[0]
    except Exception as exc:  # noqa: BLE001
        return f"ERROR: {exc}"


def write_env() -> None:
    import importlib.metadata as md

    lines = [
        "渡口工具站 v2 · 证据环境（env.txt）",
        "=" * 60,
        f"generated_at: {time.strftime('%Y-%m-%dT%H:%M:%S%z')}",
        f"platform: {platform.platform()}",
        f"machine: {platform.machine()} / {platform.processor()}",
        f"python: {sys.version.replace(chr(10), ' ')}",
        f"executable: {sys.executable}",
        f"node: {first_line([node_exe(), '-v'])}",
        f"npm: {first_line([npm_exe(), '-v'])}",
    ]
    for pkg in ("pytest", "playwright", "httpx"):
        try:
            lines.append(f"{pkg}: {md.version(pkg)}")
        except Exception:  # noqa: BLE001
            pass
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-proxy-server"])
            lines.append(f"chromium: {browser.version}")
            browser.close()
    except Exception as exc:  # noqa: BLE001
        lines.append(f"chromium: ERROR {exc}")
    try:
        pkg = json.loads((ROOT / "solution" / "package.json").read_text(encoding="utf-8"))
        deps = pkg.get("devDependencies") or {}
        for name in ("@sveltejs/kit", "svelte", "vite", "@sveltejs/adapter-node", "@sveltejs/vite-plugin-svelte"):
            if name in deps:
                lines.append(f"{name}: {deps[name]} (pinned)")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"pins: ERROR {exc}")
    lines += [
        "sveltekit: 2.70.4 / svelte: 5.63.0 / vite: 7.3.8 / adapter-node: 5.5.8（候选 package-lock 锁定；Node 内置 node:sqlite，无原生依赖）",
        "network: 离线（仅本机回环 127.0.0.1；httpx trust_env=False；Chromium --no-proxy-server；仅首次 npm ci 需 npm registry）",
        "windows: 子进程全部使用 CREATE_NEW_PROCESS_GROUP|CREATE_NO_WINDOW + STARTUPINFO.SW_HIDE；Playwright headless；无可见窗口",
    ]
    (EVIDENCE / "env.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_matrix(cases: set[str]) -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for name, target, extra, label in CASES:
        if name not in cases:
            continue
        out_txt = f"evidence/{name}.txt"
        out_json = f"evidence/{name}.json"
        cmd = [
            sys.executable,
            "verifier/run_verifier.py",
            "--target",
            target,
            "--rebuild",
            "--label",
            f"{name} · {label}",
            "--out",
            out_txt,
            "--json",
            out_json,
            *extra,
        ]
        print(f"[matrix] {name} ← {target} ...", flush=True)
        try:
            proc, seconds = run(cmd, timeout=1500)
            status = "RESOLVED" if proc.returncode == 0 else "not-resolved"
            console = (proc.stdout or "") + "\n" + (proc.stderr or "")
        except subprocess.TimeoutExpired as exc:
            status = "TIMEOUT"
            seconds = 0
            console = f"TIMEOUT: {exc}"
        print(f"[matrix] {name}: {status} ({seconds}s)", flush=True)
        (EVIDENCE / f"{name}.console.txt").write_text(console, encoding="utf-8")


def _run_npm_test(target: Path) -> tuple[subprocess.CompletedProcess, float]:
    proc, seconds = run([npm_exe(), "test"], cwd=target, timeout=420)
    return proc, seconds


def run_self_tests() -> None:
    print("[self-tests] solution/tests（npm test：v1 7 项 + v2 自检 15 项）...", flush=True)
    proc, seconds = _run_npm_test(ROOT / "solution")
    (EVIDENCE / "reference-selftests.txt").write_text(
        f"$ cd solution && npm test\n(rc={proc.returncode}, {seconds}s)\n\n" + (proc.stdout or "") + "\n" + (proc.stderr or ""),
        encoding="utf-8",
    )
    print(f"[self-tests] solution: rc={proc.returncode} ({seconds}s)", flush=True)

    print("[self-tests] task/workspace/tests（npm test：v1 既有 7 项）...", flush=True)
    proc, seconds = _run_npm_test(ROOT / "task" / "workspace")
    (EVIDENCE / "starter-v1-tests.txt").write_text(
        f"$ cd task/workspace && npm test\n(rc={proc.returncode}, {seconds}s)\n\n" + (proc.stdout or "") + "\n" + (proc.stderr or ""),
        encoding="utf-8",
    )
    print(f"[self-tests] task/workspace: rc={proc.returncode} ({seconds}s)", flush=True)


def run_meta_tests() -> None:
    # 交付验收测试会读取 evidence/tests.txt 自身；tests.txt 在测试后写入，
    # 因此首次可能读到上一轮日志（如失败形态）→ 写入新日志后重跑一次即可自洽（最多 2 次）。
    self_tests = (EVIDENCE / "reference-selftests.txt").read_text(encoding="utf-8", errors="replace").strip()
    starter_tests = (EVIDENCE / "starter-v1-tests.txt").read_text(encoding="utf-8", errors="replace").strip()
    meta_output = ""
    for attempt in range(1, 3):
        print(f"[meta] delivery acceptance tests（第 {attempt} 次）...", flush=True)
        proc, seconds = run(
            [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", "--no-header", "--tb=short"],
            cwd=ROOT,
            timeout=300,
        )
        meta_output = (proc.stdout or "") + "\n" + (proc.stderr or "")
        print(f"[meta] rc={proc.returncode} ({seconds}s)", flush=True)
        parts = [
            "渡口工具站 v2 · 最终测试日志（evidence/tests.txt）",
            "=" * 66,
            "",
            "=== ① 参考解自检：cd solution && npm test（v1 既有 7 项 + v2 自检 15 项） ===",
            self_tests,
            "",
            "=== ② v1 初始 workspace 既有回归：cd task/workspace && npm test（7 项） ===",
            starter_tests,
            "",
            "=== ③ 交付验收测试：python -m pytest tests -q（仓库根目录） ===",
            meta_output.strip(),
            "",
            "=== ④ 隐藏 verifier 结果见 evidence/{reference,alternate,starter,partial,hack,empty}.txt ===",
        ]
        (EVIDENCE / "tests.txt").write_text("\n".join(parts) + "\n", encoding="utf-8")
        if proc.returncode == 0:
            break
        if attempt == 1:
            print("[meta] 重试一次（tests.txt 已更新为本轮日志）...", flush=True)


def run_check_delivery() -> None:
    print("[check] scripts/check_delivery.py ...", flush=True)
    proc, seconds = run([sys.executable, "scripts/check_delivery.py"], cwd=ROOT, timeout=300)
    print(f"[check] rc={proc.returncode} ({seconds}s)", flush=True)
    if proc.returncode != 0:
        print((proc.stdout or "")[-3000:])
        print((proc.stderr or "")[-1500:])


def write_matrix_md() -> None:
    rows = ["| 候选 | 功能通过 | score | RESOLVED | 失败组 | 耗时 | 运行时间(at) / exit / pytest 末行 | 证据 |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, target, _, label in CASES:
        path = EVIDENCE / f"{name}.json"
        if not path.exists():
            rows.append(f"| `{target}` | — | — | — | — | — | — | 未运行 |")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        failed_groups = [g["group"] for g in data["groups"] if not g["ok"]]
        tail = [ln for ln in str(data.get("pytest_tail", "")).splitlines() if ln.strip()]
        last_line = tail[-1] if tail else "—"
        last_line = last_line.replace("|", "\\|")
        total = data.get("total", data.get("expected_tests", 55))
        rows.append(
            f"| `{target}`（{label}） | {data['passed']}/{total} | {data['score']} | "
            f"**{'true' if data['resolved'] else 'false'}** | {', '.join(failed_groups) if failed_groups else '—'} | "
            f"{data['duration_seconds']}s | {data.get('at', '—')} / rc={data.get('pytest_rc')} / `{last_line}` | "
            f"`evidence/{name}.json` |"
        )
    (EVIDENCE / "matrix.md").write_text(
        "# 证据矩阵（verifier 实跑）\n\n"
        "> 每行来自一次真实 `verifier/run_verifier.py` 运行：`evidence/<name>.json` 含 `at`（运行时刻）、`duration_seconds`、"
        "`expected_tests`、`collected`、`passed`、`failed`、`pytest_rc`、`pytest_tail`（原始 pytest 输出含 passed 汇总）、`build`；"
        "`evidence/<name>.txt` 为同一运行的完整日志；`evidence/<name>.console.txt` 为 runner 控制台输出。\n\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )


def write_hashes() -> None:
    lines = []
    targets: list[Path] = []
    for rel in (
        "TASK.md",
        "README.md",
        "SOURCE_AND_LICENSE.md",
        "LICENSE",
        "pytest.ini",
        "docs/VERIFIER_DESIGN.md",
        "docs/VERIFIER_REVIEW_round1.md",
        "docs/VERIFIER_REVIEW.md",
        "solution/src/lib/server/service.js",
        "solution/src/lib/server/db.js",
        "solution/src/routes/+page.svelte",
        "solution/src/routes/borrow/+page.svelte",
        "solution/src/routes/mine/+page.svelte",
        "solution/tests/v2.test.mjs",
        "alternate/src/lib/server/store.js",
        "alternate/src/routes/+page.svelte",
        "task/workspace/src/lib/server/service.js",
        "task/workspace/src/routes/+page.svelte",
        "verifier/run_verifier.py",
        "verifier/tests/support.py",
        "verifier/fixtures/legacy_v1.db",
        "verifier/fixtures/demo_v1.db",
        "evidence/matrix.md",
        "evidence/env.txt",
        "evidence/reference-selftests.txt",
        "evidence/starter-v1-tests.txt",
    ):
        # 说明：tests/test_delivery.py、scripts/check_delivery.py 与 evidence/tests.txt 不纳入哈希
        # （它们随本轮 meta 测试/tests.txt 生成而变化；核心证据与交付件均已纳入）
        p = ROOT / rel
        if p.exists():
            targets.append(p)
    for name, _, _, _ in CASES:
        for suffix in (".json", ".txt"):
            p = EVIDENCE / f"{name}{suffix}"
            if p.exists():
                targets.append(p)
    for folder in ("screenshots", "screenshots-alternate"):
        for p in sorted((EVIDENCE / folder).glob("*.png")):
            targets.append(p)
    for p in targets:
        data = p.read_bytes()
        # 文本按 LF 归一化后求哈希（仓库 .gitattributes 强制 LF；Windows 写入可能是 CRLF）
        if p.suffix.lower() in (".md", ".txt", ".json", ".py", ".js", ".mjs", ".css", ".html", ".ini", ".yml", ".yaml", ".svelte"):
            data = data.replace(b"\r\n", b"\n")
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {p.relative_to(ROOT).as_posix()}")
    (EVIDENCE / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="一键重跑渡口工具站 v2 证据")
    parser.add_argument("--cases", default="", help="逗号分隔：reference,alternate,starter,partial,hack,empty（默认全部）")
    parser.add_argument("--skip-matrix", action="store_true", help="跳过 verifier 矩阵")
    args = parser.parse_args()

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    cases = {c.strip() for c in args.cases.split(",") if c.strip()} if args.cases else {c[0] for c in CASES}
    write_env()
    if not args.skip_matrix:
        run_matrix(cases)
    run_self_tests()
    write_matrix_md()
    # 先写哈希再跑 meta（meta 会校验 SHA256SUMS；tests.txt/test_delivery 不入哈希）；
    # meta 通过后再写一次（期间 tests.txt 已更新，但不影响哈希集合）并做交付自检。
    write_hashes()
    run_meta_tests()
    write_hashes()
    run_check_delivery()
    print("[done] evidence updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
