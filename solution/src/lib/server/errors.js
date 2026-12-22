import { json } from '@sveltejs/kit';

/** 统一业务错误：{ error: { code, message, details? } }。 */
export class ApiError extends Error {
  constructor(status, code, message, details = undefined) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function isBusy(err) {
  return Boolean(err) && (err.errcode === 5 || err.errcode === 6 || /database is locked|SQLITE_BUSY/i.test(String(err.message || '')));
}

export function errorResponse(err) {
  if (err instanceof ApiError) {
    const error = { code: err.code, message: err.message };
    if (err.details !== undefined) error.details = err.details;
    return json({ error }, { status: err.status });
  }
  if (isBusy(err)) {
    return json({ error: { code: 'BUSY', message: '系统繁忙，请稍后重试' } }, { status: 503 });
  }
  console.error('[unhandled]', err);
  return json({ error: { code: 'INTERNAL_ERROR', message: '服务器内部错误' } }, { status: 500 });
}

export async function readJsonObject(request) {
  let body;
  try {
    body = await request.json();
  } catch {
    throw new ApiError(400, 'VALIDATION_ERROR', '请求体必须是合法 JSON 对象');
  }
  if (body === null || typeof body !== 'object' || Array.isArray(body)) {
    throw new ApiError(400, 'VALIDATION_ERROR', '请求体必须是 JSON 对象');
  }
  return body;
}
