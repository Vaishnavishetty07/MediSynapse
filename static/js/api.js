/* Fetch wrapper: CSRF header, JSON errors turned into messages a person can act on. */
let csrf = '';
export const session = { user: null };
export class ApiError extends Error { constructor(msg, status) { super(msg); this.status = status; } }

async function token(force = false) {
  if (!csrf || force) { const j = await (await fetch('/api/csrf', { credentials: 'same-origin' })).json(); csrf = j.token; }
  return csrf;
}
async function call(method, url, body, retry = true) {
  const opts = { method, credentials: 'same-origin', headers: {} };
  if (method !== 'GET') opts.headers['X-CSRF-Token'] = await token();
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  let r;
  try { r = await fetch(url, opts); } catch { throw new ApiError('Could not reach the MediSynapse server. Check that it is running.', 0); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 403 && /session expired/i.test(j.error || '') && retry) { await token(true); return call(method, url, body, false); }
  if (r.status === 401 && session.user) { session.user = null; location.hash = '#/login/' + (session.last || 'patient'); throw new ApiError('You were signed out. Sign in again to continue.', 401); }
  if (!r.ok) throw new ApiError(j.error || 'Something went wrong. Try again.', r.status);
  return j;
}
export const get = u => call('GET', u);
export const post = (u, b) => call('POST', u, b ?? {});
export const put = (u, b) => call('PUT', u, b);
export const patch = (u, b) => call('PATCH', u, b);

export async function boot() {
  const j = await get('/api/me'); csrf = j.csrf; session.user = j.user; return j.user;
}
export async function login(role, email, password) {
  await token(true);
  const j = await post('/api/auth/login', { role, email, password }); csrf = j.csrf; session.user = j.user; session.last = role; return j.user;
}
export async function logout() { const j = await post('/api/auth/logout'); csrf = j.csrf; session.user = null; }
