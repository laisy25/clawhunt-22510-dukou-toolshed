import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { returnRental } from '$lib/server/service.js';

export function POST({ params }) {
  try {
    const id = Number(params.id);
    const rental = returnRental(id);
    return json({ rental });
  } catch (err) {
    return errorResponse(err);
  }
}
