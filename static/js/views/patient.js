import { h, icon, countUp, date, badge, empty, toast, withBusy, ago, STATUS } from '../ui.js';
import * as api from '../api.js';
import { reportDoc, studyThumb } from './shared.js';

const PROFILE_FIELDS = ['dob', 'sex', 'phone', 'address', 'blood_group', 'allergies', 'conditions', 'medications', 'smoking', 'emergency_name', 'emergency_phone'];

function stat(ic, label, value, cls = '') {
  const b = h('b', null, '0'); queueMicrotask(() => countUp(b, value));
  return h('div', { class: 'stat ' + cls }, h('span', { class: 'ic' }, icon(ic, 21)), h('div', null, b, h('span', null, label)));
}
function studyItem(s) {
  const done = s.status === 'finalized';
  return h('a', { class: 'item', href: done ? '#/p/report/' + s.id : '#/p/history' },
    h('span', { class: 'ico' }, icon(done ? 'file' : 'clock', 19)),
    h('span', { class: 'grow' }, h('div', { class: 't' }, s.title), h('div', { class: 's' }, date(s.created), done ? ' · ' + (s.headline || []).join(', ') : ' · A doctor is reviewing this X-ray')),
    badge(s.status));
}

export async function home(_, { user }) {
  const d = await api.get('/api/patient/dashboard');
  const filled = PROFILE_FIELDS.filter(k => d.profile[k]).length, pctDone = Math.round(filled / PROFILE_FIELDS.length * 100);
  const hour = new Date().getHours();
  const progFill = h('i', { style: { width: '0%' } }); requestAnimationFrame(() => requestAnimationFrame(() => { progFill.style.width = pctDone + '%'; }));
  return h('div', { class: 'page' },
    h('div', { class: 'page-h' }, h('div', null, h('h1', null, (hour < 12 ? 'Good morning, ' : hour < 18 ? 'Good afternoon, ' : 'Good evening, ') + user.name.split(' ')[0]), h('p', null, 'Medical record number ', h('b', null, d.profile.mrn))),
      h('a', { class: 'btn', href: '#/p/new' }, icon('plus', 18), 'Upload an X-ray')),
    h('div', { class: 'stats' }, stat('xray', 'X-rays uploaded', d.counts.total), stat('file', 'Signed reports', d.counts.reports, 'ok'), stat('clock', 'Waiting for a doctor', d.counts.waiting, d.counts.waiting ? 'warn' : '')),
    h('div', { class: 'cols' },
      h('div', { class: 'card' }, h('div', { class: 'card-h' }, h('h3', null, 'Recent X-rays'), h('a', { href: '#/p/history', class: 'small' }, 'See all')),
        d.studies.length ? h('div', { class: 'list' }, d.studies.map(studyItem)) : empty('xray', 'No X-rays yet', 'Upload a chest X-ray and a doctor will review it.', h('a', { class: 'btn', href: '#/p/new' }, 'Upload an X-ray'))),
      h('div', { class: 'stack' },
        h('div', { class: 'card' }, h('h3', null, 'Your details'),
          h('p', { class: 'small muted' }, pctDone === 100 ? 'Your record is complete. Doctors see it when they review your X-ray.' : 'Doctors read your allergies, conditions and medicines when they review your X-ray. Complete them for a safer review.'),
          h('div', { class: 'row' }, h('div', { class: 'prog grow' }, progFill), h('b', null, pctDone + '%')),
          h('a', { class: 'btn sec sm', href: '#/p/profile', style: { marginTop: '14px' } }, icon('edit', 16), pctDone === 100 ? 'Review details' : 'Complete details')),
        h('div', { class: 'card tint small' }, h('b', null, 'How review works'), h('p', { class: 'muted', style: { margin: '6px 0 0' } }, 'The AI drafts findings. A doctor agrees, disagrees or edits each one, then signs. You see the report only after it is signed.')))));
}

export async function history() {
  const list = await api.get('/api/patient/studies');
  return h('div', { class: 'page' },
    h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'My X-rays and reports'), h('p', null, 'Every X-ray you have uploaded, newest first.')), h('a', { class: 'btn', href: '#/p/new' }, icon('plus', 18), 'Upload an X-ray')),
    list.length ? h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(250px,1fr))', gap: '16px' } }, list.map(s => {
      const done = s.status === 'finalized';
      return h('div', { class: 'card', style: { padding: 0, overflow: 'hidden' } }, studyThumb(s.id),
        h('div', { style: { padding: '14px 16px' } }, h('div', { class: 'row', style: { justifyContent: 'space-between' } }, h('b', null, s.title), badge(s.status)),
          h('div', { class: 'small muted', style: { margin: '4px 0 10px' } }, date(s.created), done ? ' · Dr. ' + (s.doctor || '').replace(/^Dr\.?\s*/, '') : ''),
          done ? h('div', null, h('div', { class: 'small', style: { marginBottom: '10px' } }, (s.headline || []).join(', ')), h('div', { class: 'row' }, h('a', { class: 'btn sm', href: '#/p/report/' + s.id }, 'View report'), h('a', { class: 'btn sec sm', href: `/api/studies/${s.id}/report.pdf?download=1` }, icon('download', 15), 'PDF')))
            : h('div', { class: 'small muted' }, 'A doctor is reviewing this X-ray. Your report appears here when it is signed.')));
    })) : h('div', { class: 'card' }, empty('xray', 'No X-rays yet', 'Upload a chest X-ray to start.', h('a', { class: 'btn', href: '#/p/new' }, 'Upload an X-ray'))));
}

export async function report(id) {
  const r = await api.get('/api/studies/' + id);
  if (!r.report) return h('div', { class: 'page' }, h('div', { class: 'card' }, empty('clock', 'Still being reviewed', r.message, h('a', { class: 'btn sec', href: '#/p/history' }, 'Back to my X-rays'))));
  return h('div', { class: 'page' }, h('a', { href: '#/p/history', class: 'small' }, 'Back to my X-rays'), h('div', { style: { height: '10px' } }), reportDoc(r.report, { studyId: id, imageUrl: `/api/studies/${id}/image.png` }));
}

const BLOOD = ['', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'], SMOKE = ['', 'Never', 'Former', 'Current'];
export async function profile() {
  const { profile: p } = await api.get('/api/patient/profile');
  const f = (label, name, props = {}, hint) => { const i = props.options ? h('select', { name }, props.options.map(o => h('option', { value: o, selected: (p[name] || '') === o }, o || 'Select'))) : props.area ? h('textarea', { name, rows: 2, maxLength: props.max || 400 }, p[name] || '') : h('input', { name, value: p[name] || '', ...props }); return h('label', { class: 'field' }, h('span', null, label), i, hint && h('div', { class: 'hint' }, hint)); };
  const btn = h('button', { class: 'btn', type: 'submit' }, icon('save', 17), 'Save details');
  const err = h('div', { class: 'alert err', role: 'alert', hidden: true });
  const form = h('form', { class: 'stack', onsubmit: async e => {
    e.preventDefault(); err.hidden = true;
    const body = Object.fromEntries(new FormData(form).entries());
    try { await withBusy(btn, () => api.put('/api/patient/profile', body)); toast('Details saved'); } catch (x) { err.textContent = x.message; err.hidden = false; err.scrollIntoView({ block: 'center' }); }
  } },
    err,
    h('div', { class: 'card stack' }, h('h3', null, 'About you'), h('div', { class: 'grid2' }, f('Full name', 'name', { required: true }), f('Date of birth', 'dob', { type: 'date', max: new Date().toISOString().slice(0, 10) })),
      h('div', { class: 'grid2' }, f('Sex', 'sex', { options: ['', 'F', 'M', 'O'] }, 'F female, M male, O other'), f('Phone', 'phone', { type: 'tel' })), f('Address', 'address', { area: true, max: 200 })),
    h('div', { class: 'card stack' }, h('h3', null, 'Medical details'), h('p', { class: 'small muted', style: { margin: 0 } }, 'Doctors read these when they review your X-ray.'),
      h('div', { class: 'grid2' }, f('Blood group', 'blood_group', { options: BLOOD }), f('Smoking', 'smoking', { options: SMOKE })),
      f('Allergies', 'allergies', { area: true }, 'Include medicines, food and latex.'), f('Long-term conditions', 'conditions', { area: true, max: 600 }), f('Current medicines', 'medications', { area: true, max: 600 })),
    h('div', { class: 'card stack' }, h('h3', null, 'Emergency contact'), h('div', { class: 'grid2' }, f('Name', 'emergency_name'), f('Phone', 'emergency_phone', { type: 'tel' }))),
    h('div', null, btn));
  return h('div', { class: 'page', style: { maxWidth: '820px' } }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'My details'), h('p', null, 'Medical record number ', h('b', null, p.mrn), '. Sign-in email: ', p.email || 'not set'))), form);
}
