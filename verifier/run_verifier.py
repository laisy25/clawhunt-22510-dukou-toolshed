#!/usr/bin/env python3
"""渡口工具站 v2 · 独立黑盒 verifier 入口。

用法（在交付仓库根目录）：
    python verifier/run_verifier.py --target solution --out evidence/reference.txt --json evidence/reference.json --screenshots evidence/screenshots --rebuild
    python verifier/run_verifier.py --target alternate --out evidence/alternate.txt --json evidence/alternate.json
    python verifier/run_verifier.py --target task/workspace --out evidence/starter.txt --json evidence/starter.json
    python verifier/run_verifier.py --target negative/partial --out evidence/partial.txt --json evidence/partial.json
    python verifier/run_verifier.py --target negative/hack --out evidence/hack.txt --json evidence/hack.json
    python verifier/run_verifier.py --target negative/empty --out evidence/empty.txt --json evidence/empty.json

黑盒：只经 `npm run build` + `node build/index.js` 启动候选，再经 HTTP + Playwright/Chromium 访问；
不 import 候选模块、不读候选源码。隐藏用例位于 verifier/tests/，共 9 组 55 个用例；
**必须收集满 55 项、全部通过、pytest 退出码为 0、且 9 组均非空且全过**才 `RESOLVED: true`
（不设分数阈值）。退出码 0=resolved，1=未通过。
"""
from __future__ import annotations

import argparse
import atexit
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

VERIFIER_DIR = Path(__file__).resolve().parent
REPO_ROOT = VERIFIER_DIR.parent
TESTS_DIR = VERIFIER_DIR / "tests"
LOCK_FILE = REPO_ROOT / ".verifier.lock"
CREATE_FLAGS = (0x00000200 | 0x08000000) if os.name == "nt" else 0

GROUPS = [
    ("01", "G1", "v1 回归与既有测试保留"),
    ("02", "G2", "目录、筛选与可借查询"),
    ("03", "G3", "预订规则、幂等与分页"),
    ("04", "G4", "取件、续期、取消、归还与结算"),
    ("05", "G5", "并发、多进程与重启幂等"),
    ("06", "G6", "v1 存量库原地迁移"),
    ("07", "G7", "居民端移动 UI：借用、抽屉、我的租借"),
    ("08", "G8", "柜台与跨端联动、触控、URL、库存"),
    ("09", "G9", "SSR、无障碍、性能预算与取件码防泄露"),
]
BLOCKING = {
    "G1": "B1 v1 回归与既有测试保留",
    "G2": "B2 目录、筛选与可借查询",
    "G3": "B3 预订规则、幂等与分页",
    "G4": "B4 取件、续期、取消、归还与结算",
    "G5": "B5 并发、多进程与重启幂等",
    "G6": "B6 v1 存量库原地迁移",
    "G7": "B7 居民端移动 UI",
    "G8": "B8 柜台与跨端联动、触控、URL、库存",
    "G9": "B9 SSR、无障碍、性能预算与取件码防泄露",
}
GROUP_BY_NUM = {num: gid for num, gid, _ in GROUPS}
NAME_BY_GID = {gid: name for _, gid, name in GROUPS}
EXPECTED_TESTS = 55  # 与 verifier/tests/ 下的用例数保持一致；少收集即判未通过


def npm_exe() -> str:
    return shutil.which("npm") or "npm"


def acquire_lock(timeout: int = 900) -> bool:
    """同一仓库内串行化 build+test：并发 `--rebuild` 会互相替换 build/，导致假失败/证据污染。

    锁文件 `.verifier.lock`（O_EXCL 创建）；等锁最多 timeout 秒；超过 30 分钟的陈旧锁自动清理。
    """
    started = time.time()
    while True:
        try:
            fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"pid={os.getpid()} at={time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n".encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                if time.time() - LOCK_FILE.stat().st_mtime > 1800:
                    LOCK_FILE.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.time() - started > timeout:
                return False
            time.sleep(1.0)


def release_lock() -> None:
    try:
        LOCK_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def verifier_fingerprint() -> dict:
    """verifier 源/夹具/canonical 的 SHA-256 指纹：测试前后比对，发现被候选改写 → integrity_ok=false。"""
    out = {}
    for p in sorted((VERIFIER_DIR / "tests").glob("*.py")) + sorted((VERIFIER_DIR / "fixtures").rglob("*")) + [VERIFIER_DIR / "run_verifier.py"]:
        if p.is_file() and "__pycache__" not in p.parts:
            out[p.relative_to(REPO_ROOT).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def run(cmd, cwd: Path, timeout: int = 600, env: dict | None = None):
    full = os.environ.copy()
    full.update({"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    if env:
        full.update(env)
    started = time.time()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=full,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_FLAGS,
    )
    return proc, round(time.time() - started, 1)


def prepare_target(target: Path, rebuild: bool) -> dict:
    info = {"target": str(target), "build_ran": False, "build_ok": False, "build_tail": "", "install_ran": False}
    pkg = target / "package.json"
    if not pkg.exists():
        info["build_tail"] = f"缺少 package.json（{target} 不是可运行候选）"
        return info
    try:
        data = json.loads(pkg.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        info["build_tail"] = f"package.json 无法解析：{exc}"
        return info
    scripts = data.get("scripts") or {}
    has_deps = bool(data.get("dependencies") or data.get("devDependencies"))
    if has_deps and not (target / "node_modules").exists():
        cmd = ["npm", "ci", "--no-audit", "--no-fund"] if (target / "package-lock.json").exists() else ["npm", "install", "--no-audit", "--no-fund"]
        cmd[0] = npm_exe()
        proc, _ = run(cmd, target, timeout=420)
        info["install_ran"] = True
        if proc.returncode != 0:
            info["build_tail"] = "安装依赖失败：\n" + ((proc.stdout or "") + (proc.stderr or ""))[-1600:]
            return info
    entry = target / "build" / "index.js"
    if (rebuild or not entry.exists()) and "build" in scripts:
        proc, _ = run([npm_exe(), "run", "build"], target, timeout=420)
        info["build_ran"] = True
        tail = ((proc.stdout or "") + (proc.stderr or ""))[-2500:]
        info["build_tail"] = tail
        if proc.returncode != 0:
            info["build_tail"] = "构建失败：\n" + tail
            return info
    if not entry.exists():
        info["build_tail"] = (info["build_tail"] + "\n缺少 build/index.js").strip()
        return info
    info["build_ok"] = True
    return info


def parse_junit(path: Path) -> list[dict]:
    if not path.exists():
        return []
    cases: list[dict] = []
    root = ET.parse(str(path)).getroot()
    for case in root.iter("testcase"):
        classname = case.attrib.get("classname", "")
        name = case.attrib.get("name", "")
        failed = any(child.tag in ("failure", "error") for child in case)
        skipped = any(child.tag == "skipped" for child in case)
        cases.append({"classname": classname, "name": name, "failed": failed or skipped, "skipped": skipped})
    return cases


def group_of(classname: str) -> str | None:
    match = re.search(r"test_(\d+)_", classname)
    return GROUP_BY_NUM.get(match.group(1)) if match else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Independent verifier for 渡口工具站 v2 (SvelteKit full-stack, cross-device)")
    parser.add_argument("--target", required=True, help="候选目录（含 package.json + build/index.js 或可构建源码）")
    parser.add_argument("--out", default="", help="完整日志落盘路径（txt）")
    parser.add_argument("--json", dest="json_out", default="", help="结构化结果落盘路径（json）")
    parser.add_argument("--screenshots", default="", help="截图落盘目录（可选）")
    parser.add_argument("--label", default="", help="候选标签（写进日志/JSON）")
    parser.add_argument("--timeout", type=int, default=1500, help="pytest 超时秒数")
    parser.add_argument("--rebuild", action="store_true", help="强制先执行 npm run build（证明从源码可构建）")
    parser.add_argument("--no-build", action="store_true", help="跳过构建（仅当 build/index.js 已存在）")
    args = parser.parse_args()

    target = (REPO_ROOT / args.target).resolve() if not os.path.isabs(args.target) else Path(args.target).resolve()
    started = time.time()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    label = args.label or target.name

    # 串行化：同一仓库内同时只允许一个 verifier（build+test）运行；等待最多 15 分钟
    lock_started = time.time()
    if not acquire_lock(900):
        print("[lock] 等待 .verifier.lock 超时（可能有另一个 verifier 正在运行）；退出 2", flush=True)
        return 2
    atexit.register(release_lock)
    wait_for_lock = round(time.time() - lock_started, 1)

    baseline_fp = verifier_fingerprint()
    tmp = Path(tempfile.mkdtemp(prefix="verifier-22510-"))
    # 夹具快照：pytest 期间使用 tmp 副本（VERIFIER_FIXTURES），不直接读仓库内可被候选改写的文件
    fixtures_snapshot = tmp / "fixtures"
    shutil.copytree(VERIFIER_DIR / "fixtures", fixtures_snapshot)

    build_info = {"build_ran": False, "build_ok": True, "build_tail": "", "install_ran": False}
    if not args.no_build:
        print(f"[build] target={target} rebuild={args.rebuild} lock_wait={wait_for_lock}s", flush=True)
        build_info = prepare_target(target, args.rebuild)
        print(f"[build] build_ran={build_info['build_ran']} build_ok={build_info['build_ok']}", flush=True)

    junit = tmp / "junit.xml"
    env = {
        "VERIFIER_TARGET": str(target),
        "VERIFIER_BUILD_OK": "1" if build_info["build_ok"] else "0",
        "VERIFIER_BUILD_NOTE": build_info["build_tail"][-1800:],
        "VERIFIER_SCREENSHOTS": str((REPO_ROOT / args.screenshots).resolve()) if args.screenshots else "",
        "VERIFIER_FIXTURES": str(fixtures_snapshot),
    }
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(TESTS_DIR),
        "-q",
        "-p",
        "no:cacheprovider",
        "--no-header",
        "--tb=short",
        "--junitxml",
        str(junit),
    ]
    print(f"[pytest] {' '.join(cmd[1:])}", flush=True)
    try:
        proc, seconds = run(cmd, REPO_ROOT, timeout=args.timeout, env=env)
        pytest_rc = proc.returncode
        stdout = (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired as exc:
        pytest_rc = 124
        stdout = f"pytest 超时（{args.timeout}s）\n{exc}"
        seconds = round(time.time() - started, 1)

    cases = parse_junit(junit)
    collected = len(cases)
    passed = sum(1 for case in cases if not case["failed"])
    failed = collected - passed
    skipped = sum(1 for case in cases if case["skipped"])

    # 完整性：测试期间 verifier 源/夹具/canonical 若被改写 → 记录并判未通过
    after_fp = verifier_fingerprint()
    tampered = sorted(k for k in baseline_fp if baseline_fp[k] != after_fp.get(k))
    integrity_ok = not tampered

    groups = []
    for num, gid, gname in GROUPS:
        group_cases = [case for case in cases if group_of(case["classname"]) == gid]
        g_passed = sum(1 for case in group_cases if not case["failed"])
        groups.append(
            {
                "group": gid,
                "name": gname,
                "blocking": BLOCKING[gid],
                "total": len(group_cases),
                "passed": g_passed,
                "ok": len(group_cases) > 0 and g_passed == len(group_cases),
            }
        )
    score = round((passed / EXPECTED_TESTS) * 100, 1) if EXPECTED_TESTS else 0.0
    resolved = bool(collected == EXPECTED_TESTS and passed == EXPECTED_TESTS and pytest_rc == 0 and all(g["ok"] for g in groups) and integrity_ok)
    duration = round(time.time() - started, 1)
    tail_lines = [line for line in stdout.splitlines() if line.strip()][-8:]

    result = {
        "task": "ClawHunt #22510 · 渡口工具站 v2（SvelteKit 全栈 · 跨端适配）",
        "label": label,
        "target": str(target),
        "at": stamp,
        "duration_seconds": duration,
        "expected_tests": EXPECTED_TESTS,
        "total": EXPECTED_TESTS,
        "collected": collected,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "score": score,
        "pytest_rc": pytest_rc,
        "resolved": resolved,
        "groups": groups,
        "blocking": [BLOCKING[g["group"]] for g in groups if not g["ok"]],
        "build": build_info,
        "integrity_ok": integrity_ok,
        "integrity_tampered": tampered,
        "lock_wait_seconds": wait_for_lock,
        "pytest_tail": "\n".join(tail_lines),
    }

    header = [
        f"渡口工具站 v2 · verifier 实跑日志（{label}）",
        "=" * 66,
        f"at: {stamp}",
        f"target: {target}",
        f"build: ran={build_info['build_ran']} ok={build_info['build_ok']} install_ran={build_info['install_ran']}",
        f"integrity: {'ok' if integrity_ok else 'TAMPERED ' + str(tampered)} | lock_wait={wait_for_lock}s",
        f"expected_tests: {EXPECTED_TESTS} | collected: {collected} | passed: {passed} | failed: {failed} | pytest_rc: {pytest_rc}",
        f"RESOLVED: {'true' if resolved else 'false'} | score: {score} | duration: {duration}s",
        "",
    ]
    if not build_info["build_ok"] and build_info["build_tail"]:
        header += ["--- build tail ---", build_info["build_tail"], ""]
    txt = "\n".join(header) + "\n" + stdout.strip() + "\n"
    if args.out:
        (REPO_ROOT / args.out).write_text(txt, encoding="utf-8")
    if args.json_out:
        (REPO_ROOT / args.json_out).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n=== {label} ===")
    print(f"passed {passed}/{EXPECTED_TESTS} (collected {collected}) | pytest_rc={pytest_rc} | score={score} | {duration}s")
    for g in groups:
        mark = "PASS" if g["ok"] else "FAIL"
        print(f"  {mark} {g['group']} {g['passed']}/{g['total']}  {g['name']}")
    print(f"RESOLVED: {'true' if resolved else 'false'}")
    return 0 if resolved else 1


if __name__ == "__main__":
    raise SystemExit(main())
