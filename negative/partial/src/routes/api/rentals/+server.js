import { json } from '@sveltejs/kit';
import { errorResponse, readJsonObject } from '$lib/server/errors.js';
import { createLegacyRental, listLegacyRentals } from '$lib/server/service.js';

export function GET({ url }) {
  try {
    return json({ rentals: listLegacyRentals(url.searchParams.get('status')) });
  } catch (err) {
    return errorResponse(err);
  }
}

export async function POST({ request }) {
  try {
    const body = await readJsonObject(request);
    return json({ rental: createLegacyRental(body) }, { status: 201 });
  } catch (err) {
    return errorResponse(err);
  }
}
