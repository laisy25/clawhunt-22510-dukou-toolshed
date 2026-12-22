"""verifier 测试夹具：构建产物校验、候选服务器工厂（独立库/端口/时钟）、Chromium 会话。"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import DEFAULT_NOW, FIXTURES, Server  # noqa: E402


@pytest.fixture(scope="session")
def target_dir() -> Path:
    raw = os.environ.get("VERIFIER_TARGET")
    assert raw, "VERIFIER_TARGET 未设置（请通过 verifier/run_verifier.py 运行）"
    return Path(raw).resolve()


@pytest.fixture(scope="session")
def target_ready(target_dir: Path) -> Path:
    build_ok = os.environ.get("VERIFIER_BUILD_OK", "1") == "1"
    if not build_ok:
        note = os.environ.get("VERIFIER_BUILD_NOTE", "").strip()
        pytest.fail("候选构建失败（无 build/index.js）：" + (note[-1400:] if note else "见 verifier 日志"))
    entry = target_dir / "build" / "index.js"
    if not entry.exists():
        pytest.fail(f"候选缺少构建产物 build/index.js（target={target_dir}）")
    return target_dir


@pytest.fixture
def make_server(target_ready: Path, target_dir: Path, tmp_path: Path):
    servers: list[Server] = []

    def _make(db: str = "fresh", now: str = DEFAULT_NOW, db_path=None) -> Server:
        index = len(servers) + 1
        dbp = Path(db_path) if db_path else tmp_path / f"data-{index}.db"
        if db == "legacy":
            shutil.copyfile(FIXTURES / "legacy_v1.db", dbp)
        elif db == "demo_v1":
            shutil.copyfile(FIXTURES / "demo_v1.db", dbp)
        srv = Server(target_dir, dbp, now=now, log_path=tmp_path / f"server-{index}.log")
        servers.append(srv)
        return srv.start()

    yield _make
    for srv in servers:
        srv.stop()


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright

    try:
        pw = sync_playwright().start()
        b = pw.chromium.launch(headless=True, args=["--no-proxy-server"])
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"Chromium/Playwright 不可用：{exc}（G7–G9 应失败，不跳过）")
    yield b
    try:
        b.close()
    except Exception:
        pass
    try:
        pw.stop()
    except Exception:
        pass


@pytest.fixture
def make_page(browser):
    contexts = []

    def _make(width: int = 390, height: int = 844, js: bool = True, reduced_motion: str = "no-preference"):
        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            locale="zh-CN",
            java_script_enabled=js,
            reduced_motion=reduced_motion,
        )
        contexts.append(ctx)
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.set_default_navigation_timeout(20000)
        return page

    yield _make
    for ctx in contexts:
        try:
            ctx.close()
        except Exception:
            pass
