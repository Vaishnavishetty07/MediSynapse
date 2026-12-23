/* Small DOM helpers. Text is always set with textContent, so patient data can never run as markup. */
const SVG = 'http://www.w3.org/2000/svg';

export function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k === 'style' && typeof v === 'object') { for (const [a, b] of Object.entries(v)) { if (a.startsWith('--')) el.style.setProperty(a, b); else el.style[a] = b; } }
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k in el && k !== 'list' && k !== 'form') { try { el[k] = v; } catch { el.setAttribute(k, v); } }
    else el.setAttribute(k, v === true ? '' : v);
  }
  add(el, kids);
  return el;
}
function add(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    el.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
}
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }
export function mount(el, ...kids) { clear(el); add(el, kids); return el; }

/* Icons are fixed strings written in this file, never data from the server. */
const P = {
  home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10', user: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6', users: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2 20c0-3.5 3-5.5 7-5.5s7 2 7 5.5M16 4.5a3.5 3.5 0 010 6.5M18 14.5c2.5.5 4 2.3 4 5',
  plus: 'M12 5v14M5 12h14', file: 'M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6', xray: 'M5 3h14v18H5zM9 8c0 3-1 6-3 9M15 8c0 3 1 6 3 9M12 6v14', check: 'M5 12.5l4.5 4.5L19 7.5', x: 'M6 6l12 12M18 6L6 18',
  edit: 'M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4', arrow: 'M5 12h14M13 6l6 6-6 6', search: 'M11 18a7 7 0 100-14 7 7 0 000 14zM20 20l-4-4', logout: 'M10 4H5v16h5M15 8l4 4-4 4M19 12H9',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', stetho: 'M6 3v6a4 4 0 008 0V3M10 13v2a5 5 0 0010 0v-2M20 11a2 2 0 100 4 2 2 0 000-4z', clock: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2',
  download: 'M12 4v11M7 11l5 5 5-5M5 20h14', link: 'M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3A4 4 0 0011 18.7l1-1', menu: 'M4 7h16M4 12h16M4 17h16',
  zoomin: 'M11 18a7 7 0 100-14 7 7 0 000 14zM20 20l-4-4M11 8v6M8 11h6', zoomout: 'M11 18a7 7 0 100-14 7 7 0 000 14zM20 20l-4-4M8 11h6', fit: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z', sun: 'M12 16a4 4 0 100-8 4 4 0 000 8zM12 2v2M12 20v2M4 12H2M22 12h-2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5',
  split: 'M4 4h7v16H4zM13 4h7v16h-7z', alert: 'M12 3l10 18H2zM12 10v5M12 18h.01', info: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v5M12 8h.01', pulse: 'M3 12h4l2-6 4 12 2-6h6',
  activity: 'M3 12h4l3-8 4 16 3-8h4', folder: 'M3 6h6l2 2h10v11H3z', key: 'M14 10a4 4 0 11-3 6.7L4 17v-3l2-1v-2l2-1 2.3-2.3A4 4 0 0114 10z', chart: 'M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3', refresh: 'M20 11a8 8 0 00-14-4L4 9M4 4v5h5M4 13a8 8 0 0014 4l2-2M20 20v-5h-5',
  save: 'M5 3h12l3 3v15H5zM8 3v5h8V3M8 21v-7h8v7', lock: 'M6 11h12v10H6zM8 11V8a4 4 0 018 0v3', send: 'M4 12l16-8-6 16-3-7z', bell: 'M6 9a6 6 0 0112 0c0 6 2 7 2 7H4s2-1 2-7zM10 20a2 2 0 004 0',
};
export function icon(name, size = 20, sw = 1.8) {
  const s = document.createElementNS(SVG, 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', size); s.setAttribute('height', size); s.setAttribute('fill', 'none');
  s.setAttribute('stroke', 'currentColor'); s.setAttribute('stroke-width', sw); s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round');
  s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS(SVG, 'path'); p.setAttribute('d', P[name] || P.info); s.append(p);
  return s;
}

export function logoMark(size = 30) {
  const s = document.createElementNS(SVG, 'svg'); s.setAttribute('viewBox', '0 0 32 32'); s.setAttribute('width', size); s.setAttribute('height', size); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = '<rect width="32" height="32" rx="9" fill="currentColor" opacity=".12"/><path d="M8 10 L20 16 L8 22" fill="none" stroke="currentColor" stroke-width="1.7" opacity=".5"/><circle cx="8" cy="10" r="3" fill="currentColor"/><circle cx="8" cy="22" r="3" fill="currentColor"/><circle cx="22" cy="16" r="5" fill="#f5a524"/>';
  return s;
}

/* ---------- feedback ---------- */
let toasts;
export function toast(msg, kind = 'ok') {
  if (!toasts) { toasts = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.append(toasts); }
  const t = h('div', { class: 'toast ' + kind }, icon(kind === 'err' ? 'alert' : 'check', 18), msg);
  toasts.append(t);
  setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 260); }, kind === 'err' ? 6000 : 3200);
}

export function modal({ title, body, actions = [], wide = false, onClose }) {
  const prev = document.activeElement;
  const close = () => { scrim.remove(); document.removeEventListener('keydown', key); prev?.focus?.(); onClose?.(); };
  const key = e => { if (e.key === 'Escape') close(); };
  const box = h('div', { class: 'modal' + (wide ? ' wide' : ''), role: 'dialog', 'aria-modal': 'true', 'aria-label': title, tabIndex: -1 },
    title && h('h3', null, title), body,
    actions.length ? h('div', { class: 'actions' }, actions.map(a => h('button', { class: 'btn ' + (a.kind || 'sec'), onclick: async e => {
      if (a.run) await a.run(e, close); if (a.close !== false) close();
    } }, a.label))) : null);
  const scrim = h('div', { class: 'scrim', onmousedown: e => { if (e.target === scrim) close(); } }, box);
  document.body.append(scrim); document.addEventListener('keydown', key); box.focus();
  return { close, box };
}
export function confirmBox(title, text, okLabel = 'Confirm', kind = 'danger') {
  return new Promise(res => {
    let done = false; const fin = v => { if (!done) { done = true; res(v); } };
    modal({ title, body: h('p', { class: 'muted' }, text), onClose: () => fin(false),
      actions: [{ label: 'Cancel', run: () => fin(false) }, { label: okLabel, kind, run: () => fin(true) }] });
  });
}

/* ---------- formatting ---------- */
export const pct = v => v == null ? 'n/a' : Math.round(v * 100) + '%';
export function date(s, time = false) {
  if (!s) return '';
  const d = new Date(s); if (isNaN(d)) return s;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) + (time ? ', ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : '');
}
export function ago(s) {
  const d = new Date(s); if (isNaN(d)) return '';
  const m = (Date.now() - d) / 60000;
  if (m < 1) return 'just now'; if (m < 60) return Math.round(m) + ' min ago'; if (m < 1440) return Math.round(m / 60) + ' h ago';
  if (m < 43200) return Math.round(m / 1440) + ' d ago'; return date(s);
}
export const initials = n => (n || '?').replace(/^(dr|mr|mrs|ms)\.?\s+/i, '').split(/\s+/).slice(0, 2).map(x => x[0]?.toUpperCase()).join('');
export const STATUS = { pending_review: 'Awaiting review', in_review: 'In review', finalized: 'Report signed', pending: 'Awaiting approval', active: 'Active', disabled: 'Disabled' };
export const badge = (st, text) => h('span', { class: 'badge ' + st }, h('i'), text || STATUS[st] || st);
export const REDUCE = matchMedia('(prefers-reduced-motion: reduce)').matches;

export function countUp(el, to, ms = 900) {
  if (REDUCE || to < 2) { el.textContent = to; return; }
  const t0 = performance.now();
  (function f(t) { const k = Math.min(1, (t - t0) / ms); el.textContent = Math.round(to * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(f); })(t0);
}
export function skeleton(n = 3, height = 60) {
  return h('div', { class: 'stack', 'aria-busy': 'true', 'aria-label': 'Loading' }, Array.from({ length: n }, () => h('div', { class: 'sk', style: { height: height + 'px' } })));
}
export function empty(iconName, title, text, action) {
  return h('div', { class: 'empty' }, icon(iconName, 40, 1.4), h('b', null, title), text && h('div', null, text), action && h('div', { style: { marginTop: '14px' } }, action));
}
export async function withBusy(btn, fn) {
  const label = [...btn.childNodes]; btn.disabled = true; btn.prepend(h('span', { class: 'spin' }));
  try { return await fn(); } finally { btn.disabled = false; btn.querySelector('.spin')?.remove(); void label; }
}
export function debounce(fn, ms = 300) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
export function download(blob, name) {
  const a = h('a', { href: URL.createObjectURL(blob), download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
