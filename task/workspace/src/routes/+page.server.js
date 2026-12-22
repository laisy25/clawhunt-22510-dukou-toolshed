import { listRentals, listTools } from '$lib/server/service.js';

export function load() {
  return {
    tools: listTools(),
    rentals: listRentals()
  };
}
