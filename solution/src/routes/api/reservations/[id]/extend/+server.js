import { json } from '@sveltejs/kit';
import { errorResponse, readJsonObject } from '$lib/server/errors.js';
import { extendReservation } from '$lib/server/service.js';

export async function POST({ params, request }) {
  try {
    const body = await readJsonObject(request);
    return json({ reservation: extendReservation(Number(params.id), body) });
  } catch (err) {
    return errorResponse(err);
  }
}
