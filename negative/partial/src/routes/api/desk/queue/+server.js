import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { getQueue } from '$lib/server/service.js';

export function GET({ url }) {
  try {
    return json(getQueue(url.searchParams.get('date')));
  } catch (err) {
    return errorResponse(err);
  }
}
