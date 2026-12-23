/* App shell and hash router. Each role gets its own navigation, accent colour and home page. */
import { h, icon, logoMark, mount, toast, initials, skeleton } from './ui.js';
import * as api from './api.js';

const root = document.getElementById('app');
const NAV = {
  patient: [['#/p', 'home', 'Overview'], ['#/p/history', 'file', 'My X-rays and reports'], ['#/p/new', 'plus', 'Upload an X-ray'], ['#/p/profile', 'user', 'My details']],
  doctor: [['#/d', 'home', 'Overview'], ['#/d/queue', 'xray', 'Review queue'], ['#/d/patients', 'users', 'Patients'], ['#/d/new', 'plus', 'New study']],
  admin: [['#/a', 'home', 'Overview'], ['#/a/users', 'users', 'People'], ['#/a/audit', 'shield', 'Audit log'], ['#/a/metrics', 'chart', 'Model accuracy']],
};
const HOME = { patient: '#/p', doctor: '#/d', admin: '#/a' };
const V = n => () => import(`./views/${n}.js`);

/* [pattern, roles allowed (null = public), loader, export name, page title] */
const ROUTES = [
  [/^\/?$/, null, V('landing'), 'landing', 'MediSynapse'],
  [/^\/login\/(patient|doctor|admin)$/, null, V('auth'), 'login', 'Sign in'],
  [/^\/register\/(patient|doctor)$/, null, V('auth'), 'register', 'Create account'],
  [/^\/p$/, ['patient'], V('patient'), 'home', 'Overview'],
  [/^\/p\/history$/, ['patient'], V('patient'), 'history', 'My X-rays and reports'],
  [/^\/p\/new$/, ['patient'], V('study_form'), 'patientNew', 'Upload an X-ray'],
  [/^\/p\/profile$/, ['patient'], V('patient'), 'profile', 'My details'],
  [/^\/p\/report\/([\w]+)$/, ['patient'], V('patient'), 'report', 'Report'],
  [/^\/d$/, ['doctor'], V('doctor'), 'home', 'Overview'],
  [/^\/d\/queue$/, ['doctor'], V('doctor'), 'queue', 'Review queue'],
  [/^\/d\/patients$/, ['doctor'], V('doctor'), 'patients', 'Patients'],
  [/^\/d\/patient\/(\d+)$/, ['doctor'], V('doctor'), 'patient', 'Patient record'],
  [/^\/d\/new$/, ['doctor'], V('study_form'), 'doctorNew', 'New study'],
  [/^\/d\/study\/([\w]+)$/, ['doctor'], V('review'), 'review', 'Review'],
  [/^\/a$/, ['admin'], V('admin'), 'home', 'Overview'],
  [/^\/a\/users$/, ['admin'], V('admin'), 'users', 'People'],
  [/^\/a\/audit$/, ['admin'], V('admin'), 'audit', 'Audit log'],
  [/^\/a\/metrics$/, ['admin'], V('admin'), 'metrics', 'Model accuracy'],
  [/^\/account$/, ['patient', 'doctor', 'admin'], V('auth'), 'account', 'Account'],
];

let navCount = {};
export function setNavCount(href, n) { navCount[href] = n; const el = document.querySelector(`.nav a[href="${href}"] .count`); if (el) { el.textContent = n; el.hidden = !n; } }

function shell(user, path) {
  document.body.dataset.role = user.role;
  const el = h('div', { class: 'shell' });
  const nav = h('nav', { class: 'nav', 'aria-label': 'Main' }, NAV[user.role].map(([href, ic, text]) => {
    const here = path === href.slice(1) || (href.length > 4 && path.startsWith(href.slice(1) + '/')) || (href === '#/d/queue' && path.startsWith('/d/study')) || (href === '#/d/patients' && path.startsWith('/d/patient')) || (href === '#/p/history' && path.startsWith('/p/report'));
    return h('a', { href, 'aria-current': here ? 'page' : null, onclick: () => el.classList.remove('open') }, icon(ic, 19), text,
      h('span', { class: 'count', hidden: !navCount[href] }, navCount[href] || ''));
  }));
  const side = h('aside', { class: 'side' },
    h('a', { class: 'brand', href: HOME[user.role], style: { color: 'var(--ink)' } }, logoMark(30), 'MediSynapse'), nav,
    h('div', { class: 'foot' },
      h('a', { class: 'me', href: '#/account', style: { textDecoration: 'none', color: 'inherit' }, title: 'Account and password' },
        h('span', { class: 'avatar' }, initials(user.name)), h('span', { class: 'grow' }, h('b', { style: { display: 'block', fontSize: '14px', lineHeight: 1.2 } }, user.name), h('span', { class: 'tiny muted', style: { textTransform: 'capitalize' } }, user.role))),
      h('button', { class: 'btn ghost sm block', style: { justifyContent: 'flex-start', marginTop: '6px' }, onclick: async () => { await api.logout(); delete document.body.dataset.role; navCount = {}; location.hash = '#/'; } }, icon('logout', 17), 'Sign out')));
  const top = h('div', { class: 'mtop' }, h('button', { class: 'btn ghost sm', 'aria-label': 'Open menu', onclick: () => el.classList.toggle('open') }, icon('menu', 20)), h('b', { style: { fontFamily: 'var(--head)' } }, 'MediSynapse'));
  const main = h('main', { class: 'main', id: 'main', tabIndex: -1 });
  el.append(side, h('div', null, top, main));
  return { el, main };
}

let token = 0;
async function render() {
  const my = ++token;
  const path = (location.hash.replace(/^#/, '') || '/').split('?')[0];
  const user = api.session.user;
  let hit = null, params = [];
  for (const r of ROUTES) { const m = path.match(r[0]); if (m) { hit = r; params = m.slice(1); break; } }
  if (!hit) { location.hash = user ? HOME[user.role] : '#/'; return; }
  const [, roles, loader, name, title] = hit;
  if (roles && !user) { location.hash = '#/login/patient'; return; }
  if (roles && !roles.includes(user.role)) { location.hash = HOME[user.role]; return; }
  if (!roles && user && /^\/(login|register|)/.test(path) && path !== '/account') { location.hash = HOME[user.role]; return; }
  document.title = (title === 'MediSynapse' ? '' : title + ' · ') + 'MediSynapse';
  window.scrollTo(0, 0);

  let host = root;
  if (roles) {
    const existing = root.querySelector(':scope > .shell');
    const s = shell(user, path);
    if (existing && existing.dataset.role === user.role) {
      // keep the shell mounted so the sidebar does not flash; only refresh the current-page marker
      existing.replaceWith(s.el); s.el.dataset.role = user.role;
    } else { mount(root, s.el); s.el.dataset.role = user.role; }
    host = s.main; mount(host, h('div', { class: 'page' }, skeleton(3, 90)));
  } else { delete document.body.dataset.role; mount(root, h('div', { class: 'page', style: { padding: 40 } }, skeleton(2, 120))); }

  try {
    const mod = await loader();
    const node = await mod[name](params.length > 1 ? params : params[0], { user, setNavCount });
    if (my !== token) return;
    mount(host, node);
    if (roles) { const hd = host.querySelector('h1,h2'); hd?.setAttribute('tabindex', '-1'); }
  } catch (e) {
    if (my !== token) return;
    console.error(e);
    const bad = h('div', { class: 'page' }, h('div', { class: 'card' }, h('h2', null, e.status === 404 ? 'We could not find that' : 'Something went wrong'), h('p', { class: 'muted' }, e.message || 'Try again.'),
      h('button', { class: 'btn', onclick: () => render() }, 'Try again')));
    mount(host, bad);
  }
}

window.addEventListener('hashchange', render);
(async () => {
  try { await api.boot(); } catch (e) { mount(root, h('div', { class: 'page', style: { padding: 40 } }, h('div', { class: 'card' }, h('h2', null, 'MediSynapse is not reachable'), h('p', { class: 'muted' }, e.message)))); return; }
  render();
})();
export { render };
