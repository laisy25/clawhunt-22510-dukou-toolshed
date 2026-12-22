import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { getReservation } from '$lib/server/service.js';

export function GET({ params }) {
  try {
    return json({ reservation: getReservation(Number(params.id)) });
  } catch (err) {
    return errorResponse(err);
  }
}
