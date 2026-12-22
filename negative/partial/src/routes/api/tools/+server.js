import { json } from '@sveltejs/kit';
import { errorResponse } from '$lib/server/errors.js';
import { listTools } from '$lib/server/service.js';

export function GET({ url }) {
  try {
    const q = url.searchParams.get('q');
    const category = url.searchParams.get('category');
    const start = url.searchParams.get('start');
    const end = url.searchParams.get('end');
    return json(listTools({ q, category, start, end }));
  } catch (err) {
    return errorResponse(err);
  }
}
