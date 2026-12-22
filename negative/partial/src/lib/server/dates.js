const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function isValidDate(value) {
  if (typeof value !== 'string' || !DATE_RE.test(value)) return false;
  const [y, m, d] = value.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

export function toUtcMs(dateStr) {
  const [y, m, d] = dateStr.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

/** 两个 YYYY-MM-DD 之间的整数天数（end - start）。 */
export function daysBetween(start, end) {
  return Math.round((toUtcMs(end) - toUtcMs(start)) / 86400000);
}

export function addDays(dateStr, n) {
  const dt = new Date(toUtcMs(dateStr) + n * 86400000);
  return dt.toISOString().slice(0, 10);
}
