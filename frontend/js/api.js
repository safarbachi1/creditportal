// Fetch client with automatic CSRF header injection and structured error handling.

let currentCsrfToken = '';

export function setCsrfToken(token) {
  currentCsrfToken = token || '';
}

function readCookie(name) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : '';
}

export class ApiError extends Error {
  constructor(message, status, code, payload) {
    super(message);
    this.status = status;
    this.code = code;
    this.payload = payload;
  }
}

export async function apiRequest(method, path, body = undefined, extraHeaders = {}) {
  const headers = { ...extraHeaders };
  if (body !== undefined && typeof body !== 'string') {
    headers['Content-Type'] = 'application/json';
  }
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method.toUpperCase())) {
    const csrf = currentCsrfToken || readCookie('rasa_csrf');
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }
  const resp = await fetch(path, {
    method,
    headers,
    credentials: 'same-origin',
    body: body === undefined ? undefined : (typeof body === 'string' ? body : JSON.stringify(body)),
  });
  const text = await resp.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { message: text };
  }
  if (!resp.ok) {
    throw new ApiError(
      data.message || `خطا در ارتباط با سرور (${resp.status})`,
      resp.status,
      data.error || 'HTTP_ERROR',
      data,
    );
  }
  return data;
}
