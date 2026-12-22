import { json } from '@sveltejs/kit';
import { errorResponse, readJsonObject } from '$lib/server/errors.js';
import { createReservation, listReservations } from '$lib/server/service.js';

export function GET({ url }) {
  try {
    return json(
      listReservations({
        phone: url.searchParams.get('phone'),
        status: url.searchParams.get('status'),
        limit: url.searchParams.get('limit'),
        cursor: url.searchParams.get('cursor')
      })
    );
  } catch (err) {
    return errorResponse(err);
  }
}

export async function POST({ request }) {
  try {
    const body = await readJsonObject(request);
    const key = request.headers.get('idempotency-key');
    const result = createReservation(body, key);
    return json({ reservation: result.reservation }, { status: result.status });
  } catch (err) {
    return errorResponse(err);
  }
}
