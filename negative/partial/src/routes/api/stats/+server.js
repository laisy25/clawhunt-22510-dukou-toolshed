import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { getStats } from '$lib/server/service.js';

export function GET({ url }) {
  try {
    return json(getStats({ from: url.searchParams.get('from'), to: url.searchParams.get('to') }));
  } catch (err) {
    return errorResponse(err);
  }
}
