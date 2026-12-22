export const CATEGORY_LABELS = {
  power: '电动工具',
  outdoor: '露营户外',
  home: '家居修缮'
};

export const STATUS_LABELS = {
  reserved: '待取件',
  picked_up: '使用中',
  returned: '已归还',
  cancelled: '已取消'
};

export const categoryLabel = (key) => CATEGORY_LABELS[key] ?? key;

export const statusLabel = (status) => STATUS_LABELS[status] ?? status;

/** 分 → 元（整数不带小数，非整数保留至多两位）。仅用于展示；断言以 data-value 的整数分为准。 */
export function yuan(cents) {
  const value = Number(cents) / 100;
  if (!Number.isFinite(value)) return '0';
  return Number.isInteger(value) ? String(value) : value.toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
}
