"""verifier 公共支撑：隐藏窗口启停候选服务器、HTTP 客户端、随机数据、Playwright 辅助。"""
from __future__ import annotations

import json
import os
import random
import secrets
import shutil
import socket
import subprocess
import time
from pathlib import Path

import httpx

VERIFIER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = VERIFIER_DIR.parent
# 运行器会先把 fixtures 复制到临时只读快照并通过 VERIFIER_FIXTURES 注入（防候选在测试期间改写仓库内夹具）
FIXTURES = Path(os.environ.get("VERIFIER_FIXTURES") or (VERIFIER_DIR / "fixtures"))
CREATE_FLAGS = (0x00000200 | 0x08000000) if os.name == "nt" else 0

DEFAULT_NOW = "2026-05-02T10:00:00+08:00"


def _startupinfo():
    if os.name != "nt":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    return si


def free_port() -> int:
    for _ in range(80):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        if not (55398 <= port <= 55497):
            return port
    raise RuntimeError("no free port available")


_USED_PHONES: set[str] = set()
_FIXED_PHONES = {"13900008888", "13900007777"}
_FIXTURE_PHONES = {f"13900002{i:03d}" for i in range(1, 8)}


def next_phone() -> str:
    """隐藏用例专用随机手机号（139 段，secrets 随机 8 位）：不与演示种子（138000010xx）、夹具（139000020xx）或固定用例号重叠。"""
    for _ in range(200):
        phone = "139" + f"{secrets.randbelow(90_000_000) + 10_000_000:08d}"
        if phone in _USED_PHONES or phone in _FIXED_PHONES or phone in _FIXTURE_PHONES:
            continue
        _USED_PHONES.add(phone)
        return phone
    raise RuntimeError("no unique random phone available")


NAMES = ["林小满", "周予安", "沈听澜", "顾南枝", "陆知远", "许清和", "宋归舟", "唐未晞", "程鹿鸣", "白知夏"]


def next_name() -> str:
    return random.choice(NAMES)


def make_body(tool_id, start, end, phone=None, name=None):
    return {
        "tool_id": tool_id,
        "borrower_name": name or next_name(),
        "borrower_phone": phone or next_phone(),
        "start_date": start,
        "end_date": end,
    }


class Res:
    def __init__(self, status: int, text: str):
        self.status = status
        self.text = text
        try:
            self.json = json.loads(text)
        except Exception:
            self.json = None

    @property
    def code(self):
        try:
            return self.json["error"]["code"]
        except Exception:
            return None

    def __repr__(self):
        return f"Res({self.status}, {self.text[:160]!r})"


class Server:
    """以 `node build/index.js` 启动候选；独立库 + 随机端口 + 注入时钟；子进程隐藏窗口。"""

    def __init__(self, target, db_path, now=DEFAULT_NOW, log_path=None):
        self.target = Path(target)
        self.db_path = Path(db_path)
        self.now = now
        self.log_path = Path(log_path) if log_path else self.db_path.with_suffix(".server.log")
        self.proc = None
        self.port = None
        self.base = None
        self.client = None
        self._log = None

    def start(self, now=None, db_path=None, port=None):
        if now is not None:
            self.now = now
        if db_path is not None:
            self.db_path = Path(db_path)
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
        self.port = port or free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        env = os.environ.copy()
        env.update(
            {
                "PORT": str(self.port),
                "HOST": "127.0.0.1",
                "ORIGIN": self.base,
                "TOOLSHED_DB": str(self.db_path),
                "TOOLSHED_NOW": self.now,
                "NODE_ENV": "production",
            }
        )
        self._log = open(self.log_path, "ab")
        self._log.write(f"\n=== start now={self.now} db={self.db_path} port={self.port} ===\n".encode())
        self._log.flush()
        self.proc = subprocess.Popen(
            ["node", "build/index.js"],
            cwd=str(self.target),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=self._log,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_FLAGS,
            startupinfo=_startupinfo(),
        )
        self.client = httpx.Client(base_url=self.base, trust_env=False, timeout=20.0, follow_redirects=False)
        deadline = time.time() + 30
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited early (rc={self.proc.returncode}):\n{self.tail_log()}")
            try:
                r = self.client.get("/api/tools")
                if r.status_code == 200:
                    return self
            except Exception:
                pass
            time.sleep(0.12)
        raise RuntimeError(f"server did not become ready in 30s:\n{self.tail_log()}")

    def tail_log(self, n=3000):
        try:
            return self.log_path.read_bytes()[-n:].decode("utf-8", errors="replace")
        except Exception:
            return "(no log)"

    def req(self, method, path, body=None, headers=None, timeout=25.0) -> Res:
        kwargs = {"headers": dict(headers or {}), "timeout": timeout}
        if body is not None:
            kwargs["json"] = body
        r = self.client.request(method, path, **kwargs)
        return Res(r.status_code, r.text)

    def get(self, path, **kw) -> Res:
        return self.req("GET", path, **kw)

    def post(self, path, body=None, **kw) -> Res:
        return self.req("POST", path, body=body, **kw)

    def restart(self, now=None):
        self.stop_proc()
        return self.start(now=now if now is not None else self.now)

    def stop_proc(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=6)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None
        if self._log is not None:
            try:
                self._log.close()
            except Exception:
                pass
            self._log = None

    def stop(self):
        self.stop_proc()


# ---------------------------------------------------------------- 断言辅助


def assert_error(res: Res, status: int, code: str, where: str = ""):
    assert res.status == status, f"{where} 期望 HTTP {status} / {code}，实际 {res.status}：{res.text[:280]}"
    assert res.code == code, f"{where} 期望错误码 {code}，实际 {res.code}：{res.text[:280]}"


def detail(res: Res):
    try:
        return res.json["reservation"]
    except Exception:
        raise AssertionError(f"响应缺少 reservation：HTTP {res.status} {res.text[:300]}")


def tool_map(res: Res):
    assert res.status == 200, f"GET /api/tools 失败：{res.status} {res.text[:200]}"
    return {tool["id"]: tool for tool in res.json["tools"]}


def available_map(res: Res):
    return {tid: tool["available_units"] for tid, tool in tool_map(res).items()}


# ---------------------------------------------------------------- Node 测试 / 浏览器辅助


def run_node_tests(test_dir, base_url: str, timeout: int = 120):
    env = os.environ.copy()
    env.update({"BASE_URL": base_url, "PYTHONIOENCODING": "utf-8"})
    return subprocess.run(
        ["node", "--test", "v1.test.mjs"],
        cwd=str(test_dir),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_FLAGS,
        startupinfo=_startupinfo(),
    )


def open_page(page, url: str, wait: str = "load"):
    page.goto(url, wait_until=wait, timeout=20000)
    return page


_CLOSED_JS = """(id) => { const el = document.querySelector(`[data-testid="${id}"]`); return !el || el.getClientRects().length === 0; }"""


def sheet_closed(page, testid: str) -> bool:
    """弹层是否已关闭：兼容「卸载 DOM」与「保留 DOM 但隐藏/关闭」两种正确实现。"""
    return bool(page.evaluate(_CLOSED_JS, testid))


def wait_sheet_closed(page, testid: str, timeout: int = 9000):
    page.wait_for_function(_CLOSED_JS, arg=testid, timeout=timeout)


def shot(page, name: str):
    directory = os.environ.get("VERIFIER_SCREENSHOTS") or ""
    if not directory:
        return
    try:
        Path(directory).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(directory) / f"{name}.png"), full_page=False)
    except Exception:
        pass


def no_overflow(page) -> tuple[bool, int, int]:
    width = page.evaluate("window.innerWidth")
    scroll = page.evaluate("document.documentElement.scrollWidth")
    return scroll <= width + 1, scroll, width


def distinct_lefts(page, selector: str) -> list[int]:
    loc = page.locator(selector)
    lefts = set()
    for i in range(loc.count()):
        box = loc.nth(i).bounding_box()
        if box:
            lefts.add(round(box["x"]))
    return sorted(lefts)


def visible_card_count(page, selector: str) -> int:
    loc = page.locator(selector)
    return sum(1 for i in range(loc.count()) if loc.nth(i).is_visible())


def touch_violations(page) -> list[dict]:
    return page.evaluate(
        """() => {
          const out = [];
          const sels = ['button', 'input:not([type="hidden"])', 'select', '[data-testid="bottom-nav"] a'];
          const seen = new Set();
          for (const sel of sels) {
            for (const el of document.querySelectorAll(sel)) {
              if (seen.has(el)) continue;
              seen.add(el);
              const r = el.getBoundingClientRect();
              if (r.width < 1 || r.height < 1) continue;
              if (r.height < 43.5 || r.width < 43.5) {
                out.push({ tag: el.tagName, id: el.getAttribute('data-testid'), text: (el.textContent || '').trim().slice(0, 16), w: Math.round(r.width), h: Math.round(r.height) });
              }
            }
          }
          return out;
        }"""
    )


def copy_fixture(name: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / name, dest)
    return dest


def node_tests_available() -> bool:
    return shutil.which("node") is not None


def parallel_requests(base: str, method: str, path: str, bodies: list, headers_list: list | None = None, timeout: float = 25.0) -> list[Res]:
    """并发发同一路径请求（每个线程独立 httpx.Client，避免连接池串扰）；返回与 bodies 同序的 Res 列表。"""
    from concurrent.futures import ThreadPoolExecutor

    def fire(index: int) -> Res:
        client = httpx.Client(base_url=base, trust_env=False, timeout=timeout)
        try:
            headers = dict((headers_list or [{}] * len(bodies))[index] or {})
            kwargs = {"headers": headers}
            if bodies[index] is not None:
                kwargs["json"] = bodies[index]
            r = client.request(method, path, **kwargs)
            return Res(r.status_code, r.text)
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
        return list(pool.map(fire, range(len(bodies))))


def parallel_requests_split(targets: list, bodies: list, headers_list: list | None = None) -> list[Res]:
    """并发把请求分摊到多个 (base, method, path)（用于双进程共享库测试）。"""
    from concurrent.futures import ThreadPoolExecutor

    def fire(index: int) -> Res:
        base, method, path = targets[index]
        client = httpx.Client(base_url=base, trust_env=False, timeout=30.0)
        try:
            headers = dict((headers_list or [{}] * len(bodies))[index] or {})
            kwargs = {"headers": headers}
            if bodies[index] is not None:
                kwargs["json"] = bodies[index]
            r = client.request(method, path, **kwargs)
            return Res(r.status_code, r.text)
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
        return list(pool.map(fire, range(len(bodies))))
