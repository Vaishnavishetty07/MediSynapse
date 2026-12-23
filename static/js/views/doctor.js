import { h, icon, countUp, date, badge, empty, toast, modal, debounce, ago, skeleton, mount, STATUS, initials, withBusy } from '../ui.js';
import * as api from '../api.js';
import { studyThumb } from './shared.js';
import { createViewer } from '../viewer.js';

const SEX = { M: 'Male', F: 'Female', O: 'Other' };
function stat(ic, label, value, cls = '') {
  const b = h('b', null, '0'); queueMicrotask(() => countUp(b, value));
  return h('div', { class: 'stat ' + cls }, h('span', { class: 'ic' }, icon(ic, 21)), h('div', null, b, h('span', null, label)));
}
function queueRow(s) {
  const open = s.status !== 'finalized';
  return h('a', { class: 'item', href: '#/d/study/' + s.id },
    h('span', { class: 'ico' }, icon(open ? 'xray' : 'check', 19)),
    h('span', { class: 'grow' }, h('div', { class: 't' }, s.patient, h('span', { class: 'muted small' }, '  ' + s.mrn)),
      h('div', { class: 's' }, s.title, ' · ', open ? 'Uploaded ' + ago(s.created) : 'Signed ' + ago(s.finalized_at), open && s.ai_headline?.length ? ' · AI: ' + s.ai_headline.join(', ') : '')),
    open && s.total_findings ? h('span', { class: 'small muted', title: 'Findings decided' }, s.decided + '/' + s.total_findings) : null, badge(s.status));
}

export async function home(_, { user, setNavCount }) {
  const d = await api.get('/api/doctor/dashboard');
  setNavCount('#/d/queue', d.counts.pending + d.counts.in_review);
  return h('div', { class: 'page' },
    h('div', { class: 'page-h' }, h('div', null, h('h1', null, user.name), h('p', null, [user.specialty, user.hospital].filter(Boolean).join(' · ') || 'Doctor')), h('a', { class: 'btn', href: '#/d/new' }, icon('plus', 18), 'New study')),
    h('div', { class: 'stats' }, stat('clock', 'Waiting for review', d.counts.pending, d.counts.pending ? 'warn' : ''), stat('edit', 'In review', d.counts.in_review), stat('check', 'Signed by you', d.counts.finalized_by_me, 'ok'), stat('users', 'Patients', d.counts.patients)),
    h('div', { class: 'cols' },
      h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h3', null, 'Review queue'), h('a', { class: 'small', href: '#/d/queue' }, 'See all')),
        d.queue.length ? h('div', { class: 'list' }, d.queue.map(queueRow)) : empty('check', 'Nothing waiting', 'New X-rays from patients and walk-ins appear here.')),
      h('div', { class: 'card' }, h('h3', null, 'Recently signed'), d.recent.length ? h('div', { class: 'list' }, d.recent.map(queueRow)) : empty('file', 'No signed reports yet', 'Reports you sign are listed here.'))));
}

export async function queue() {
  let status = '', q = '';
  const body = h('div');
  const load = async () => {
    mount(body, skeleton(4, 52));
    const rows = await api.get(`/api/doctor/queue?status=${status}&q=${encodeURIComponent(q)}`);
    mount(body, rows.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['Patient', 'Study', 'AI headline', 'Uploaded', 'Status'].map(t => h('th', null, t)))),
      h('tbody', null, rows.map(s => h('tr', { class: 'click', tabIndex: 0, onclick: () => (location.hash = '#/d/study/' + s.id), onkeydown: e => e.key === 'Enter' && (location.hash = '#/d/study/' + s.id) },
        h('td', null, h('b', null, s.patient), h('div', { class: 'tiny muted' }, s.mrn)), h('td', null, s.title), h('td', null, s.status === 'finalized' ? (s.headline || []).join(', ') : (s.ai_headline || []).join(', ') || 'No finding'),
        h('td', null, ago(s.created)), h('td', null, badge(s.status), s.status !== 'finalized' && s.total_findings ? h('span', { class: 'tiny muted' }, '  ' + s.decided + '/' + s.total_findings) : null)))))) : h('div', { class: 'card' }, empty('search', 'No studies match', 'Try a different filter or search.')));
  };
  const tabs = h('div', { class: 'tabs', role: 'tablist' }, [['', 'All'], ['pending_review', 'Awaiting review'], ['in_review', 'In review'], ['finalized', 'Signed']].map(([v, t]) =>
    h('button', { role: 'tab', 'aria-selected': String(v === status), onclick: e => { status = v; [...tabs.children].forEach(b => b.setAttribute('aria-selected', String(b === e.currentTarget))); load(); } }, t)));
  const search = h('input', { class: 'in', type: 'search', placeholder: 'Search patient name or record number', 'aria-label': 'Search', oninput: debounce(e => { q = e.target.value; load(); }, 300) });
  const page = h('div', { class: 'page' }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Review queue'), h('p', null, 'Open a study to read the film and decide on each finding.'))), tabs, h('div', { class: 'toolbar' }, search), body);
  load(); return page;
}

function patientForm(p, onSaved) {
  const f = (label, name, o = {}) => h('label', { class: 'field' }, h('span', null, label),
    o.options ? h('select', { name }, o.options.map(v => h('option', { value: v, selected: (p?.[name] || '') === v }, v || 'Select'))) : o.area ? h('textarea', { name, rows: 2 }, p?.[name] || '') : h('input', { name, value: p?.[name] || '', ...o }));
  const err = h('div', { class: 'alert err', hidden: true });
  const form = h('form', { class: 'stack' }, err, f('Full name', 'name', { required: true }), h('div', { class: 'grid2' }, f('Date of birth', 'dob', { type: 'date' }), f('Sex', 'sex', { options: ['', 'F', 'M', 'O'] })),
    f('Phone', 'phone', { type: 'tel' }), h('div', { class: 'grid2' }, f('Blood group', 'blood_group', { options: ['', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'] }), f('Smoking', 'smoking', { options: ['', 'Never', 'Former', 'Current'] })),
    f('Allergies', 'allergies', { area: true }), f('Conditions', 'conditions', { area: true }), f('Medicines', 'medications', { area: true }));
  return { form, err, body: () => Object.fromEntries(new FormData(form).entries()) };
}

export async function patients() {
  let q = '';
  const body = h('div');
  const load = async () => {
    const rows = await api.get('/api/doctor/patients?q=' + encodeURIComponent(q));
    mount(body, rows.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['Patient', 'Record no.', 'Age and sex', 'Phone', 'X-rays', 'Last X-ray'].map(t => h('th', null, t)))),
      h('tbody', null, rows.map(p => h('tr', { class: 'click', tabIndex: 0, onclick: () => (location.hash = '#/d/patient/' + p.id), onkeydown: e => e.key === 'Enter' && (location.hash = '#/d/patient/' + p.id) },
        h('td', null, h('span', { class: 'row' }, h('span', { class: 'avatar' }, initials(p.name)), h('b', null, p.name))), h('td', null, p.mrn), h('td', null, [p.age != null ? p.age + ' y' : '', SEX[p.sex] || ''].filter(Boolean).join(', ') || 'Not recorded'),
        h('td', null, p.phone || ''), h('td', null, p.studies), h('td', null, p.last_study ? ago(p.last_study) : 'None')))))) : h('div', { class: 'card' }, empty('users', 'No patients found', 'Register a walk-in patient or change the search.')));
  };
  const add = () => {
    const pf = patientForm(null);
    modal({ title: 'Register a patient', body: pf.form, actions: [{ label: 'Cancel' }, { label: 'Register', kind: 'primary', close: false, run: async (e, close) => {
      try { const r = await api.post('/api/doctor/patients', pf.body()); close(); toast('Patient registered'); location.hash = '#/d/patient/' + r.id; } catch (x) { pf.err.textContent = x.message; pf.err.hidden = false; } } }] });
  };
  const page = h('div', { class: 'page' }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Patients'), h('p', null, 'Open a record to see previous X-rays and signed reports.')), h('button', { class: 'btn', onclick: add }, icon('plus', 18), 'Register patient')),
    h('div', { class: 'toolbar' }, h('input', { class: 'in', type: 'search', placeholder: 'Search name, record number or phone', 'aria-label': 'Search patients', oninput: debounce(e => { q = e.target.value; load(); }) })), body);
  await load(); return page;
}

export async function patient(id) {
  const d = await api.get('/api/doctor/patients/' + id), p = d.profile;
  const picked = new Set();
  const cmpBtn = h('button', { class: 'btn sec sm', disabled: true, onclick: () => compare([...picked]) }, icon('split', 16), 'Compare two X-rays');
  const fact = (k, v) => h('div', null, h('dt', null, k), h('dd', null, v || 'Not recorded'));
  const info = h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h3', null, 'Medical details'), h('button', { class: 'btn ghost sm', onclick: edit }, icon('edit', 15), 'Edit')),
    h('dl', { class: 'kv' }, fact('Date of birth', p.dob && `${date(p.dob)}${d.age != null ? ' (' + d.age + ' y)' : ''}`), fact('Sex', SEX[p.sex]), fact('Blood group', p.blood_group), fact('Smoking', p.smoking), fact('Allergies', p.allergies), fact('Conditions', p.conditions), fact('Medicines', p.medications), fact('Phone', p.phone), fact('Emergency contact', [p.emergency_name, p.emergency_phone].filter(Boolean).join(', '))));
  function edit() {
    const pf = patientForm(p);
    modal({ title: 'Edit patient details', body: pf.form, actions: [{ label: 'Cancel' }, { label: 'Save', kind: 'primary', close: false, run: async (e, close) => {
      try { await api.put('/api/doctor/patients/' + id, pf.body()); close(); toast('Details saved'); window.dispatchEvent(new HashChangeEvent('hashchange')); } catch (x) { pf.err.textContent = x.message; pf.err.hidden = false; } } }] });
  }
  function compare(ids) {
    const [a, b] = ids.map(i => d.studies.find(s => s.id === i)).sort((x, y) => x.created.localeCompare(y.created));
    let va, vb;
    va = createViewer({ src: `/api/studies/${a.id}/image.png`, label: a.title, onView: v => vb?.setView(v) });
    vb = createViewer({ src: `/api/studies/${b.id}/image.png`, label: b.title, onView: v => va?.setView(v) });
    modal({ title: 'Compare X-rays', wide: true, body: h('div', null, h('p', { class: 'small muted' }, 'Pan and zoom one film and the other follows.'),
      h('div', { class: 'compare' }, h('div', null, h('h4', null, 'Earlier: ', a.title, ' · ', date(a.created)), va.el), h('div', null, h('h4', null, 'Later: ', b.title, ' · ', date(b.created)), vb.el))), actions: [{ label: 'Close' }] });
  }
  const toggle = (s, on) => { on ? picked.add(s.id) : picked.delete(s.id); cmpBtn.disabled = picked.size !== 2; };
  const tl = d.studies.length ? h('div', { class: 'tl' }, d.studies.map(s => h('div', { class: 'ev' + (s.status === 'finalized' ? ' fin' : '') },
    h('div', { class: 'row wrap', style: { alignItems: 'flex-start' } }, h('div', { style: { width: '84px', borderRadius: '8px', overflow: 'hidden', flex: 'none' } }, studyThumb(s.id)),
      h('div', { class: 'grow' }, h('div', { class: 'row wrap' }, h('b', null, s.title), badge(s.status)), h('div', { class: 'small muted' }, date(s.created, true), s.doctor ? ' · signed by ' + s.doctor : ''),
        h('div', { class: 'small', style: { margin: '4px 0 8px' } }, s.status === 'finalized' ? (s.headline || []).join(', ') : 'AI: ' + ((s.ai_headline || []).join(', ') || 'no finding')),
        h('div', { class: 'row wrap' }, h('a', { class: 'btn sm', href: '#/d/study/' + s.id }, s.status === 'finalized' ? 'Open report' : 'Review'), s.status === 'finalized' ? h('a', { class: 'btn sec sm', href: `/api/studies/${s.id}/report.pdf?download=1` }, icon('download', 15), 'PDF') : null,
          h('label', { class: 'row small', style: { gap: '6px', cursor: 'pointer' } }, h('input', { type: 'checkbox', onchange: e => toggle(s, e.target.checked) }), 'Compare'))))))) : empty('xray', 'No X-rays yet', 'Add the first study for this patient.');
  return h('div', { class: 'page' }, h('a', { href: '#/d/patients', class: 'small' }, 'All patients'), h('div', { style: { height: '8px' } }),
    h('div', { class: 'page-h' }, h('div', { class: 'row' }, h('span', { class: 'avatar', style: { width: '52px', height: '52px', fontSize: '17px' } }, initials(p.name)), h('div', null, h('h1', { style: { fontSize: '30px' } }, p.name), h('p', null, 'Record ', h('b', null, p.mrn), p.user_id ? ' · Has a patient account' : ' · Walk-in patient'))),
      h('a', { class: 'btn', href: '#/d/new?patient=' + id }, icon('plus', 18), 'New study')),
    h('div', { class: 'cols' }, h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h3', null, 'X-rays and reports'), cmpBtn), tl), info));
}
