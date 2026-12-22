export const CATEGORIES = ['power', 'outdoor', 'home'];

export const CATEGORY_LABELS = {
  power: '电动工具',
  outdoor: '露营户外',
  home: '家居修缮'
};

/** 种子目录：8 件工具、19 个单元（v1 只记录 total_units，v2 才展开为单元）。 */
export const TOOLS = [
  { id: 1, name: '充电式电钻', category: 'power', daily_fee_cents: 1800, deposit_cents: 12000, total_units: 4 },
  { id: 2, name: '角磨机', category: 'power', daily_fee_cents: 2200, deposit_cents: 15000, total_units: 2 },
  { id: 3, name: '折叠人字梯', category: 'home', daily_fee_cents: 1500, deposit_cents: 8000, total_units: 3 },
  { id: 4, name: '家用缝纫机', category: 'home', daily_fee_cents: 1200, deposit_cents: 10000, total_units: 2 },
  { id: 5, name: '双人露营帐篷', category: 'outdoor', daily_fee_cents: 2500, deposit_cents: 20000, total_units: 3 },
  { id: 6, name: '户外移动电源', category: 'outdoor', daily_fee_cents: 2000, deposit_cents: 16000, total_units: 2 },
  { id: 7, name: '手推搬运车', category: 'home', daily_fee_cents: 1000, deposit_cents: 5000, total_units: 2 },
  { id: 8, name: '高压清洗机', category: 'home', daily_fee_cents: 2800, deposit_cents: 18000, total_units: 1 }
];

/** 演示快照：6 条既有租借记录（4 条 out、2 条 returned），全部为合成数据。 */
export const DEMO_RENTALS = [
  { id: 1, tool_id: 1, borrower_name: '王立', borrower_phone: '13800001001', start_date: '2026-05-01', end_date: '2026-05-04', status: 'out', created_at: '2026-04-30T01:00:00.000Z' },
  { id: 2, tool_id: 3, borrower_name: '李禾', borrower_phone: '13800001002', start_date: '2026-05-02', end_date: '2026-05-05', status: 'out', created_at: '2026-04-30T02:00:00.000Z' },
  { id: 3, tool_id: 5, borrower_name: '周岚', borrower_phone: '13800001003', start_date: '2026-05-03', end_date: '2026-05-06', status: 'out', created_at: '2026-04-30T03:00:00.000Z' },
  { id: 4, tool_id: 2, borrower_name: '陈默', borrower_phone: '13800001004', start_date: '2026-05-04', end_date: '2026-05-07', status: 'out', created_at: '2026-04-30T04:00:00.000Z' },
  { id: 5, tool_id: 1, borrower_name: '苏禾', borrower_phone: '13800001005', start_date: '2026-04-20', end_date: '2026-04-22', status: 'returned', created_at: '2026-04-19T02:00:00.000Z' },
  { id: 6, tool_id: 4, borrower_name: '顾青', borrower_phone: '13800001006', start_date: '2026-04-25', end_date: '2026-04-28', status: 'returned', created_at: '2026-04-24T02:00:00.000Z' }
];
