import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { legacyReturnRental } from '$lib/server/service.js';

export function POST({ params }) {
  try {
    return json({ rental: legacyReturnRental(Number(params.id)) });
  } catch (err) {
    return errorResponse(err);
  }
}
