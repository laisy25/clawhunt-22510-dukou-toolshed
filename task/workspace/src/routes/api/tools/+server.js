import { json } from '@sveltejs/kit';
import { listTools } from '$lib/server/service.js';
import { errorResponse } from '$lib/server/errors.js';

export function GET() {
  try {
    return json({ tools: listTools() });
  } catch (err) {
    return errorResponse(err);
  }
}
