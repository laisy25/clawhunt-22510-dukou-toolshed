import { listReservations } from '$lib/server/service.js';

const PHONE_RE = /^1[3-9]\d{9}$/;

export function load({ url }) {
  const phone = (url.searchParams.get('phone') ?? '').trim();
  const valid = PHONE_RE.test(phone);
  let page = { reservations: [], next_cursor: null, has_more: false };
  if (valid) {
    page = listReservations({ phone, limit: 10 });
  }
  return {
    phone,
    valid,
    reservations: page.reservations,
    nextCursor: page.next_cursor,
    hasMore: page.has_more
  };
}
