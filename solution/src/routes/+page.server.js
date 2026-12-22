import { getQueue, getStats, listLegacyRentals, listTools, listUnits } from '$lib/server/service.js';
import { today } from '$lib/server/clock.js';
import { addDays } from '$lib/server/dates.js';

export function load() {
  const date = today();
  return {
    date,
    suggestedStart: addDays(date, 7),
    suggestedEnd: addDays(date, 9),
    queue: getQueue(date),
    tools: listTools().tools,
    units: listUnits().units,
    stats: getStats({ from: date, to: date }),
    rentals: listLegacyRentals()
  };
}
