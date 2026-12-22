import { json } from '@sveltejs/kit';
import { errorResponse, readJsonObject } from '$lib/server/errors.js';
import { createRental, listRentals } from '$lib/server/service.js';

export function GET({ url }) {
  try {
    const status = url.searchParams.get('status');
    return json({ rentals: listRentals(status) });
  } catch (err) {
    return errorResponse(err);
  }
}

export async function POST({ request }) {
  try {
    const body = await readJsonObject(request);
    const rental = createRental(body);
    return json({ rental }, { status: 201 });
  } catch (err) {
    return errorResponse(err);
  }
}
