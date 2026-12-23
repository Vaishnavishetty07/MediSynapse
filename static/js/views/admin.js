import { h, icon, countUp, date, badge, empty, toast, modal, confirmBox, debounce, ago, mount, skeleton, withBusy, initials, REDUCE } from '../ui.js';
import * as api from '../api.js';

function stat(ic, label, value, cls = '') {
  const b = h('b', null, '0'); queueMicrotask(() => countUp(b, value));
  return h('div', { class: 'stat ' + cls }, h('span', { class: 'ic' }, icon(ic, 21)), h('div', null, b, h('span', null, label)));
}
const ACTION = { login: 'Signed in', logout: 'Signed out', login_failed: 'Failed sign-in', register: 'Registered', register_request: 'Asked for doctor access', study_created: 'Uploaded an X-ray', study_opened: 'Opened a study', patient_opened: 'Opened a patient record',
  draft_saved: 'Saved a review draft', report_finalized: 'Signed a report', report_downloaded: 'Downloaded a report', profile_update: 'Updated patient details', patient_update: 'Updated patient details', patient_created: 'Registered a patient',
  user_approve: 'Approved an account', user_reject: 'Rejected a request', user_disable: 'Disabled an account', user_enable: 'Enabled an account', user_created: 'Created an account', password_changed: 'Changed password', password_reset: 'Reset a password', seed: 'Loaded demo data' };

function tempPassword(pw, who) {
  modal({ title: 'Temporary password', body: h('div', { class: 'stack' }, h('p', null, 'Give this to ', h('b', null, who), '. It is shown only once.'),
    h('div', { class: 'card tint', style: { fontFamily: 'ui-monospace, monospace', fontSize: '18px', letterSpacing: '.04em', textAlign: 'center', userSelect: 'all' } }, pw)),
    actions: [{ label: 'Copy', close: false, run: async () => { try { await navigator.clipboard.writeText(pw); toast('Copied'); } catch { toast('Select the password and copy it.', 'err'); } } }, { label: 'Done', kind: 'primary' }] });
}

export async function home(_, { setNavCount }) {
  const d = await api.get('/api/admin/dashboard'), c = d.counts;
  setNavCount('#/a/users', c.pending_doctors);
  const max = Math.max(1, ...d.daily.map(x => x.n));
  const pend = h('div', { class: 'card' }, h('h3', null, 'Doctor requests'),
    d.pending.length ? h('div', { class: 'list' }, d.pending.map(u => h('div', { class: 'item' }, h('span', { class: 'ico' }, icon('stetho', 19)),
      h('span', { class: 'grow' }, h('div', { class: 't' }, u.name), h('div', { class: 's' }, u.email, ' · Reg. ', u.license_no || 'none', u.specialty ? ' · ' + u.specialty : '', u.hospital ? ' · ' + u.hospital : '')),
      h('button', { class: 'btn sm ok', onclick: async e => { await withBusy(e.currentTarget, () => api.patch('/api/admin/users/' + u.id, { action: 'approve' })); toast(u.name + ' approved'); window.dispatchEvent(new HashChangeEvent('hashchange')); } }, 'Approve'),
      h('button', { class: 'btn sec sm', onclick: async () => { if (await confirmBox('Reject this request?', 'The account request from ' + u.name + ' is deleted.', 'Reject')) { await api.patch('/api/admin/users/' + u.id, { action: 'reject' }); toast('Request rejected'); window.dispatchEvent(new HashChangeEvent('hashchange')); } } }, 'Reject'))))
      : empty('check', 'No requests waiting', 'New doctor registrations appear here for approval.'));
  const uploads = h('div', { class: 'card' }, h('h3', null, 'Uploads by day'),
    d.daily.length ? h('div', { class: 'spark', role: 'img', 'aria-label': 'Uploads per day' }, d.daily.map((x, i) => h('div', { class: 'col', title: x.day + ': ' + x.n + ' upload(s)' },
      h('span', { class: 'tiny' }, x.n), h('i', { style: { height: Math.max(6, x.n / max * 100) + '%', animationDelay: (REDUCE ? 0 : i * 40) + 'ms' } }), h('span', { class: 'tiny muted' }, x.day.slice(5))))) : empty('chart', 'No uploads yet'));
  const recent = h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h3', null, 'Recent activity'), h('a', { class: 'small', href: '#/a/audit' }, 'Audit log')),
    h('div', { class: 'list' }, d.recent_audit.map(a => h('div', { class: 'item' }, h('span', { class: 'grow' }, h('div', { class: 't', style: { fontSize: '14px' } }, ACTION[a.action] || a.action), h('div', { class: 's' }, (a.user_name || 'Unknown') + ' · ' + ago(a.ts)))))));
  return h('div', { class: 'page' },
    h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Platform overview'), h('p', null, 'Counts and account activity. Administrators do not see X-rays or clinical content.'))),
    h('div', { class: 'stats' }, stat('user', 'Patients', c.patients), stat('stetho', 'Active doctors', c.doctors), stat('clock', 'Doctor requests', c.pending_doctors, c.pending_doctors ? 'warn' : ''),
      stat('xray', 'X-rays uploaded', c.studies), stat('file', 'Reports signed', c.finalized, 'ok'), stat('activity', 'Awaiting review', c.awaiting_review)),
    h('div', { class: 'cols' }, h('div', { class: 'stack' }, pend, uploads), recent));
}

export async function users() {
  let role = '', q = '';
  const body = h('div');
  const load = async () => {
    mount(body, skeleton(4, 50));
    const rows = await api.get(`/api/admin/users?role=${role}&q=${encodeURIComponent(q)}`);
    const act = async (u, action, ok) => { try { const r = await api.patch('/api/admin/users/' + u.id, { action }); if (r.temporary_password) tempPassword(r.temporary_password, u.name); else toast(ok); load(); } catch (x) { toast(x.message, 'err'); } };
    mount(body, rows.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['Person', 'Role', 'Status', 'Last sign-in', ''].map(t => h('th', null, t)))),
      h('tbody', null, rows.map(u => h('tr', null,
        h('td', null, h('span', { class: 'row' }, h('span', { class: 'avatar' }, initials(u.name)), h('span', null, h('b', null, u.name), h('div', { class: 'tiny muted' }, u.email)))),
        h('td', null, h('span', { class: 'badge role-' + u.role }, u.role)), h('td', null, badge(u.status)), h('td', null, u.last_login ? ago(u.last_login) : 'Never'),
        h('td', { style: { textAlign: 'right', whiteSpace: 'nowrap' } },
          u.status === 'pending' ? h('button', { class: 'btn ok sm', onclick: () => act(u, 'approve', u.name + ' approved') }, 'Approve') : null,
          u.status === 'active' ? h('button', { class: 'btn ghost sm', onclick: async () => { if (await confirmBox('Disable ' + u.name + '?', 'They will not be able to sign in until you enable the account again.', 'Disable')) act(u, 'disable', 'Account disabled'); } }, 'Disable') : null,
          u.status === 'disabled' ? h('button', { class: 'btn sec sm', onclick: () => act(u, 'enable', 'Account enabled') }, 'Enable') : null,
          u.status !== 'pending' ? h('button', { class: 'btn ghost sm', title: 'Reset password', onclick: async () => { if (await confirmBox('Reset the password for ' + u.name + '?', 'A temporary password is created and shown once. Their current password stops working.', 'Reset password', 'primary')) act(u, 'reset_password'); } }, icon('key', 15)) : null))))))
      : h('div', { class: 'card' }, empty('users', 'No people match', 'Change the filter or search.')));
  };
  const tabs = h('div', { class: 'tabs', role: 'tablist' }, [['', 'Everyone'], ['patient', 'Patients'], ['doctor', 'Doctors'], ['admin', 'Administrators']].map(([v, t]) => h('button', { role: 'tab', 'aria-selected': String(v === role), onclick: e => { role = v; [...tabs.children].forEach(b => b.setAttribute('aria-selected', String(b === e.currentTarget))); load(); } }, t)));
  const add = () => {
    const f = n => h('input', { name: n }), role2 = h('select', null, h('option', { value: 'doctor' }, 'Doctor'), h('option', { value: 'admin' }, 'Administrator'));
    const inp = { name: f('name'), email: Object.assign(f('email'), { type: 'email' }), license_no: f('license_no'), specialty: f('specialty'), hospital: f('hospital'), password: Object.assign(f('password'), { type: 'password', autocomplete: 'new-password' }) };
    const err = h('div', { class: 'alert err', hidden: true }), L = (t, i, hint) => h('label', { class: 'field' }, h('span', null, t), i, hint && h('div', { class: 'hint' }, hint));
    modal({ title: 'Add a person', body: h('div', { class: 'stack' }, err, L('Role', role2), L('Full name', inp.name), L('Email', inp.email), h('div', { class: 'grid2' }, L('Registration no.', inp.license_no), L('Specialty', inp.specialty)), L('Hospital or clinic', inp.hospital), L('Password', inp.password, 'Leave empty to generate a temporary one.')),
      actions: [{ label: 'Cancel' }, { label: 'Create account', kind: 'primary', close: false, run: async (e, close) => {
        try { const r = await api.post('/api/admin/users', { role: role2.value, ...Object.fromEntries(Object.entries(inp).map(([k, v]) => [k, v.value])) }); close(); toast('Account created'); load(); if (r.temporary_password) tempPassword(r.temporary_password, inp.name.value); }
        catch (x) { err.textContent = x.message; err.hidden = false; } } }] });
  };
  const page = h('div', { class: 'page' }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'People'), h('p', null, 'Patients register themselves. Doctors are approved here.')), h('button', { class: 'btn', onclick: add }, icon('plus', 18), 'Add a person')), tabs,
    h('div', { class: 'toolbar' }, h('input', { class: 'in', type: 'search', placeholder: 'Search name or email', 'aria-label': 'Search people', oninput: debounce(e => { q = e.target.value; load(); }) })), body);
  load(); return page;
}

export async function audit() {
  const rows = await api.get('/api/admin/audit?limit=300');
  const body = h('tbody');
  const draw = term => { body.replaceChildren(...rows.filter(r => !term || JSON.stringify(r).toLowerCase().includes(term)).map(r => h('tr', null, h('td', { style: { whiteSpace: 'nowrap' } }, date(r.ts, true)), h('td', null, r.user_name || h('span', { class: 'muted' }, 'Not signed in')), h('td', null, r.role ? h('span', { class: 'badge role-' + r.role }, r.role) : ''), h('td', null, ACTION[r.action] || r.action),
    h('td', { class: 'small muted' }, [r.target, r.detail].filter(Boolean).join(' · ')), h('td', { class: 'tiny muted' }, r.ip)))); };
  draw('');
  return h('div', { class: 'page' }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Audit log'), h('p', null, 'Who signed in, opened records, signed reports and changed accounts. The most recent 300 entries.'))),
    h('div', { class: 'toolbar' }, h('input', { class: 'in', type: 'search', placeholder: 'Filter the log', 'aria-label': 'Filter', oninput: debounce(e => draw(e.target.value.toLowerCase()), 200) })),
    h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['When', 'Who', 'Role', 'What', 'Details', 'Address'].map(t => h('th', null, t)))), body)));
}

/* ---------- model accuracy (was the standalone metrics page) ---------- */
const LABEL = { consolidation: 'Consolidation or pneumonia', effusion: 'Pleural effusion', cardiomegaly: 'Cardiomegaly', edema: 'Pulmonary oedema', nodule: 'Pulmonary nodule', pneumothorax: 'Pneumothorax', mass: 'Lung mass', atelectasis: 'Atelectasis', emphysema: 'Emphysema', fibrosis: 'Fibrosis' };
const nm = k => LABEL[k] || k.replace(/_/g, ' ');
export async function metrics() {
  let mode = 'demo', last = null;
  const out = h('div', { 'aria-live': 'polite' });
  const n = h('input', { type: 'number', min: 10, max: 150, value: 60, 'aria-label': 'Number of cases' }), folder = h('input', { placeholder: 'iu_cxr', 'aria-label': 'Folder name' }), poss = h('input', { type: 'checkbox' });
  const fDemo = h('label', { class: 'field' }, h('span', null, 'Number of cases'), n), fFolder = h('label', { class: 'field', hidden: true }, h('span', null, 'Folder inside the project, with a labels.csv'), folder);
  const seg = h('div', { class: 'seg' }, [['demo', 'Synthetic drawings'], ['folder', 'My own folder']].map(([v, t]) => h('button', { type: 'button', 'aria-pressed': String(v === mode), onclick: e => { mode = v; [...seg.children].forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget))); fDemo.hidden = v !== 'demo'; fFolder.hidden = v !== 'folder'; } }, t)));
  const go = h('button', { class: 'btn', type: 'submit' }, icon('chart', 17), 'Run evaluation');
  const form = h('form', { class: 'card stack', onsubmit: async e => {
    e.preventDefault(); mount(out, skeleton(3, 70));
    try { const r = await withBusy(go, () => api.post('/api/evaluate', { mode, n: +n.value || 60, folder: folder.value, include_possible: poss.checked })); last = r; mount(out, results(r)); }
    catch (x) { mount(out, h('div', { class: 'alert err' }, x.message)); }
  } }, h('div', { class: 'row wrap' }, h('div', null, h('div', { class: 'small', style: { fontWeight: 600, marginBottom: '5px' } }, 'Source'), seg), fDemo, fFolder), h('label', { class: 'row small', style: { cursor: 'pointer' } }, poss, 'Count “possible” findings as positive'), h('div', null, go));
  const bar = v => h('span', null, h('span', { class: 'mb' }, h('i', { dataset: { w: (v * 100).toFixed(1) } })), v.toFixed(3));
  function results(r) {
    const demo = r.source === 'synthetic drawings', m = r.micro;
    const caution = demo ? 'These are synthetic drawings, and the demo engine was tuned on them. The scores show that the code runs. They are not real accuracy.' : r.engine.kind === 'heuristic' ? 'The demo engine is not a trained model, so these scores on real films have no clinical meaning. Install the trained models first.' : 'Accuracy is only as good as the labels. Labels read from reports are weak labels, so describe this as agreement with those labels.';
    const el = h('div', { class: 'stack', style: { marginTop: '18px' } }, h('div', { class: 'note-box' }, h('b', null, 'Read this first'), h('p', { style: { margin: '4px 0 0' } }, caution)),
      h('p', { class: 'small muted' }, `${r.cases} cases from ${r.source}. Positive means ${r.threshold}. ${r.note || ''}`),
      h('div', { class: 'stats' }, [['Accuracy', m.accuracy], ['Precision', m.precision], ['Recall', m.recall], ['F1', m.f1]].map(([l, v]) => { const b = h('b', null, '0.000'); queueMicrotask(() => { const t0 = performance.now(); (function f(t) { const k = Math.min(1, (t - t0) / (REDUCE ? 1 : 1000)); b.textContent = (v * (1 - Math.pow(1 - k, 3))).toFixed(3); if (k < 1) requestAnimationFrame(f); })(t0); }); return h('div', { class: 'stat' }, h('div', null, b, h('span', null, l))); })),
      h('p', { class: 'small muted' }, 'Pooled across every finding and case (micro average). Every label right in ', h('b', null, (r.exact_match * 100).toFixed(1) + '%'), ' of cases.'),
      h('h3', null, 'By finding'), h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['Finding', 'Cases', 'Accuracy', 'Precision', 'Recall', 'F1', 'TP / FP / FN / TN'].map(t => h('th', null, t)))),
        h('tbody', null, Object.entries(r.per_class).map(([k, v]) => h('tr', null, h('td', null, h('b', null, nm(k))), h('td', null, v.support), h('td', null, bar(v.accuracy)), h('td', null, bar(v.precision)), h('td', null, bar(v.recall)), h('td', null, bar(v.f1)), h('td', { class: 'small muted' }, `${v.tp} / ${v.fp} / ${v.fn} / ${v.tn}`))),
          [['Macro average', r.macro], ['Micro average', r.micro]].map(([t, v]) => h('tr', null, h('td', null, h('b', null, t)), h('td'), h('td', null, bar(v.accuracy)), h('td', null, bar(v.precision)), h('td', null, bar(v.recall)), h('td', null, bar(v.f1)), h('td')))))),
      h('h3', null, 'Heatmaps from this run'), h('div', { class: 'gallery' }, (r.gallery || []).map(g => h('figure', { class: 'gcard ' + (g.correct ? 'ok' : 'bad') }, h('img', { src: g.overlay, alt: 'Film with heatmap for ' + g.name, loading: 'lazy' }),
        h('figcaption', null, h('b', null, g.name), h('span', null, 'Truth: ' + (g.truth.map(nm).join(', ') || 'none')), h('span', null, 'Found: ' + (g.predicted.map(nm).join(', ') || 'none')), h('em', null, g.correct ? 'All correct' : 'Differs from truth'))))),
      h('div', null, h('button', { class: 'btn sec', onclick: () => { const c = JSON.parse(JSON.stringify(last)); (c.gallery || []).forEach(g => delete g.overlay); const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify(c, null, 2)], { type: 'application/json' })), download: 'medisynapse-metrics.json' }); a.click(); } }, icon('download', 17), 'Download JSON')));
    requestAnimationFrame(() => requestAnimationFrame(() => el.querySelectorAll('[data-w]').forEach(i => { i.style.width = i.dataset.w + '%'; })));
    return el;
  }
  return h('div', { class: 'page' }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Model accuracy'), h('p', null, 'Accuracy, precision, recall and F1 for the current engine.'))), form, out);
}
