import { orderList } from '$lib/server/store.js';

const PHONE = /^1[3-9]\d{9}$/;

export function load({ url }) {
  const phone = (url.searchParams.get('phone') ?? '').trim();
  const valid = PHONE.test(phone);
  const page = valid ? orderList({ phone, limit: 10 }) : { reservations: [], next_cursor: null, has_more: false };
  return { phone, valid, reservations: page.reservations, nextCursor: page.next_cursor, hasMore: page.has_more };
}
