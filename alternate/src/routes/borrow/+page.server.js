import { toolList } from '$lib/server/store.js';
import { today, plusDays } from '$lib/server/store.js';

const DAY = /^\d{4}-\d{2}-\d{2}$/;
function dayOk(v) {
  if (typeof v !== 'string' || !DAY.test(v)) return false;
  const [y, m, d] = v.split('-').map(Number);
  const t = new Date(Date.UTC(y, m - 1, d));
  return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d;
}
function span(a, b) {
  const [y1, m1, d1] = a.split('-').map(Number);
  const [y2, m2, d2] = b.split('-').map(Number);
  return Math.round((Date.UTC(y2, m2 - 1, d2) - Date.UTC(y1, m1 - 1, d1)) / 86400000);
}

export function load({ url }) {
  const q = (url.searchParams.get('q') ?? '').trim();
  let category = (url.searchParams.get('category') ?? '').trim();
  if (category && !['power', 'outdoor', 'home'].includes(category)) category = '';
  const now = today();
  let start = (url.searchParams.get('start') ?? '').trim();
  let end = (url.searchParams.get('end') ?? '').trim();
  let ok = false;
  if (dayOk(start) && dayOk(end)) {
    const n = span(start, end);
    if (n > 0 && n <= 31) ok = true;
  }
  if (!ok) {
    start = now;
    end = plusDays(now, 2);
  }
  const dated = toolList({ from: start, to: end }).tools;
  const tools = toolList({ q, section: category, from: start, to: end }).tools;
  const reserveRaw = url.searchParams.get('reserve');
  const rid = Number(reserveRaw);
  const reserveTool = Number.isInteger(rid) ? dated.find((t) => t.id === rid) ?? null : null;
  return {
    q,
    category,
    start,
    end,
    tools,
    reserveTool,
    sections: [
      { key: '', label: '全部分类' },
      { key: 'power', label: '电动工具' },
      { key: 'outdoor', label: '露营户外' },
      { key: 'home', label: '家居修缮' }
    ]
  };
}
