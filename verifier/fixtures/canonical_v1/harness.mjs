// 测试用服务器启动器：未设置 BASE_URL 时自起临时库 + 随机端口；设置 BASE_URL 时直接指向外部服务器。
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import net from 'node:net';

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

export async function startServer({ dbPath, now = '2026-05-02T10:00:00+08:00' } = {}) {
  if (process.env.BASE_URL) {
    return { base: process.env.BASE_URL.replace(/\/+$/, ''), stop: async () => {}, external: true };
  }
  const dir = mkdtempSync(path.join(tmpdir(), 'dukou-v1-test-'));
  const db = dbPath || path.join(dir, 'toolshed.db');
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const env = {
    ...process.env,
    PORT: String(port),
    HOST: '127.0.0.1',
    ORIGIN: base,
    TOOLSHED_DB: db,
    TOOLSHED_NOW: now
  };
  const child = spawn(process.execPath, ['build/index.js'], {
    cwd: process.cwd(),
    env,
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true
  });
  let log = '';
  child.stdout.on('data', (d) => {
    log += String(d);
  });
  child.stderr.on('data', (d) => {
    log += String(d);
  });
  const deadline = Date.now() + 30000;
  let up = false;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) break;
    try {
      const res = await fetch(`${base}/api/tools`);
      if (res.ok) {
        up = true;
        break;
      }
    } catch {
      /* keep polling */
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  if (!up) {
    child.kill();
    try {
      rmSync(dir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
    throw new Error(`server did not start on ${base}\n${log.slice(-2000)}`);
  }
  return {
    base,
    dir,
    db,
    stop: async () => {
      child.kill();
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, 1500);
        child.once('exit', () => {
          clearTimeout(timer);
          resolve();
        });
      });
      try {
        rmSync(dir, { recursive: true, force: true });
      } catch {
        /* ignore */
      }
    }
  };
}
