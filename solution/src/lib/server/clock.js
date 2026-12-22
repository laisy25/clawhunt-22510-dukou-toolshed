// 业务时钟：TOOLSHED_NOW 可注入（YYYY-MM-DD 或带时区 ISO 时间）；未设置时用系统时间。
// 业务日期一律按 Asia/Shanghai（UTC+8，无夏令时）取日历日。
const RAW_NOW = (process.env.TOOLSHED_NOW || '').trim();

export function nowDate() {
  if (RAW_NOW) {
    if (/^\d{4}-\d{2}-\d{2}$/.test(RAW_NOW)) {
      const d = new Date(`${RAW_NOW}T00:00:00+08:00`);
      if (!Number.isNaN(d.getTime())) return d;
    }
    const parsed = new Date(RAW_NOW);
    if (!Number.isNaN(parsed.getTime())) return parsed;
  }
  return new Date();
}

export function isoNow() {
  return nowDate().toISOString();
}

export function today() {
  const d = nowDate();
  return new Date(d.getTime() + 8 * 3600 * 1000).toISOString().slice(0, 10);
}
