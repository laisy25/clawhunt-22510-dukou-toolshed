export const SECTION_NAMES = { power: '电动工具', outdoor: '露营户外', home: '家居修缮' };
export const STAGE_NAMES = { reserved: '待取件', picked_up: '使用中', returned: '已归还', cancelled: '已取消' };

export const secName = (key) => SECTION_NAMES[key] ?? key;
export const stageName = (stage) => STAGE_NAMES[stage] ?? stage;

export function money(cents) {
  const value = Number(cents) / 100;
  if (!Number.isFinite(value)) return '0';
  return Number.isInteger(value) ? String(value) : value.toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
}
