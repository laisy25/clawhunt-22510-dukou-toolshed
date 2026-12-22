import { queue, stats, legacyList, toolList, unitList, today, plusDays } from '$lib/server/store.js';

export function load() {
  const date = today();
  return {
    date,
    suggestedStart: plusDays(date, 7),
    suggestedEnd: plusDays(date, 9),
    queue: queue(date),
    tools: toolList().tools,
    units: unitList().units,
    stats: stats({ from: date, to: date }),
    rentals: legacyList()
  };
}
