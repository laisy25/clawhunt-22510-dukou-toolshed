import { listTools } from '$lib/server/service.js';
import { today } from '$lib/server/clock.js';
import { addDays, daysBetween, isValidDate } from '$lib/server/dates.js';
import { CATEGORIES } from '$lib/server/seed.js';
import { CATEGORY_LABELS } from '$lib/labels.js';

export function load({ url }) {
  const q = (url.searchParams.get('q') ?? '').trim();
  let category = (url.searchParams.get('category') ?? '').trim();
  if (category && !CATEGORIES.includes(category)) category = '';

  const todayStr = today();
  let start = (url.searchParams.get('start') ?? '').trim();
  let end = (url.searchParams.get('end') ?? '').trim();
  let rangeOk = false;
  if (isValidDate(start) && isValidDate(end)) {
    const span = daysBetween(start, end);
    if (span > 0 && span <= 31) rangeOk = true;
  }
  if (!rangeOk) {
    start = todayStr;
    end = addDays(todayStr, 2);
  }

  const dateTools = listTools({ start, end }).tools;
  const tools = listTools({ q, category, start, end }).tools;

  const reserveParam = url.searchParams.get('reserve');
  const reserveId = Number(reserveParam);
  const reserveTool = Number.isInteger(reserveId) ? dateTools.find((tool) => tool.id === reserveId) ?? null : null;

  return {
    q,
    category,
    start,
    end,
    today: todayStr,
    tools,
    reserveTool,
    categories: [{ key: '', label: '全部分类' }, ...CATEGORIES.map((key) => ({ key, label: CATEGORY_LABELS[key] }))]
  };
}
