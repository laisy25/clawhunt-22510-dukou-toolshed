// 替代实现：单个 catch-all 路由 + 手写分发（不使用 SvelteKit 多文件 REST 路由）。
import { json } from '@sveltejs/kit';
import * as store from '$lib/server/store.js';

function fail(err) {
  if (err instanceof store.ApiError) {
    const error = { code: err.code, message: err.message };
    if (err.details !== undefined) error.details = err.details;
    return json({ error }, { status: err.status });
  }
  if (err && (err.errcode === 5 || err.errcode === 6)) {
    return json({ error: { code: 'BUSY', message: '系统繁忙，请稍后重试' } }, { status: 503 });
  }
  console.error('[alt]', err);
  return json({ error: { code: 'INTERNAL_ERROR', message: '服务器内部错误' } }, { status: 500 });
}

async function readBody(request) {
  let raw;
  try {
    raw = await request.json();
  } catch {
    throw new store.ApiError(400, 'VALIDATION_ERROR', '请求体必须是合法 JSON 对象');
  }
  if (raw === null || typeof raw !== 'object' || Array.isArray(raw)) throw new store.ApiError(400, 'VALIDATION_ERROR', '请求体必须是 JSON 对象');
  return raw;
}

function segments(params) {
  return String(params.path || '')
    .split('/')
    .filter(Boolean)
    .map((s) => decodeURIComponent(s));
}

export function GET({ params, url }) {
  try {
    const p = segments(params);
    const q = url.searchParams;
    if (p.length === 1 && p[0] === 'tools') {
      return json(store.toolList({ q: q.get('q'), section: q.get('category'), from: q.get('start'), to: q.get('end') }));
    }
    if (p.length === 1 && p[0] === 'reservations') {
      return json(store.orderList({ phone: q.get('phone'), status: q.get('status'), limit: q.get('limit'), cursor: q.get('cursor') }));
    }
    if (p.length === 2 && p[0] === 'reservations') return json({ reservation: store.orderGet(Number(p[1])) });
    if (p.length === 2 && p[0] === 'desk' && p[1] === 'queue') return json(store.queue(q.get('date')));
    if (p.length === 1 && p[0] === 'stats') return json(store.stats({ from: q.get('from'), to: q.get('to') }));
    if (p.length === 1 && p[0] === 'units') return json(store.unitList());
    if (p.length === 1 && p[0] === 'rentals') return json({ rentals: store.legacyList(q.get('status')) });
    throw new store.ApiError(404, 'NOT_FOUND', '接口不存在');
  } catch (err) {
    return fail(err);
  }
}

export async function POST({ params, request }) {
  try {
    const p = segments(params);
    if (p.length === 1 && p[0] === 'reservations') {
      const body = await readBody(request);
      const key = request.headers.get('idempotency-key');
      const out = store.orderCreate(body, key);
      return json({ reservation: out.reservation }, { status: out.status });
    }
    if (p.length === 3 && p[0] === 'reservations') {
      const id = Number(p[1]);
      const body = await readBody(request);
      if (p[2] === 'extend') return json({ reservation: store.orderExtend(id, body) });
      if (p[2] === 'cancel') return json({ reservation: store.orderCancel(id, body) });
      if (p[2] === 'pickup') return json({ reservation: store.orderPickup(id, body) });
      if (p[2] === 'return') return json(store.orderReturn(id, body));
    }
    if (p.length === 3 && p[0] === 'units' && p[2] === 'maintenance') {
      const body = await readBody(request);
      return json(store.unitMaintenance(Number(p[1]), body));
    }
    if (p.length === 1 && p[0] === 'rentals') {
      const body = await readBody(request);
      return json({ rental: store.legacyCreate(body) }, { status: 201 });
    }
    if (p.length === 2 && p[0] === 'rentals' && p[1] === 'return') {
      return json({ rental: store.legacyReturn(Number(p[1])) });
    }
    if (p.length === 3 && p[0] === 'rentals' && p[2] === 'return') {
      return json({ rental: store.legacyReturn(Number(p[1])) });
    }
    throw new store.ApiError(404, 'NOT_FOUND', '接口不存在');
  } catch (err) {
    return fail(err);
  }
}
