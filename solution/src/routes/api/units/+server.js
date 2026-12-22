import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { listUnits } from '$lib/server/service.js';

export function GET() {
  try {
    return json(listUnits());
  } catch (err) {
    return errorResponse(err);
  }
}
