/* New study: the same form for a patient (their own record) and a doctor (any patient). */
import { h, icon, debounce, withBusy, toast, modal, mount } from '../ui.js';
import * as api from '../api.js';

const STEPS = ['Reading the film', 'Understanding the history, including what is absent', 'Combining image and history', 'Finding supporting evidence', 'Drafting the findings'];

function analyzing(src) {
  const items = STEPS.map(t => h('li', null, h('span', { class: 'd' }), t));
  const el = h('div', { class: 'analyzing', role: 'alert', 'aria-label': 'Analysing the X-ray' },
    h('div', { class: 'an-card' }, h('div', { class: 'an-film' }, h('img', { src, alt: '' })), h('div', null, h('h3', { style: { color: '#fff', marginBottom: '14px' } }, 'Analysing the X-ray'), h('ul', { class: 'steps' }, items))));
  document.body.append(el);
  let i = 0; items[0].classList.add('on');
  const t = setInterval(() => { if (i < items.length - 1) { items[i].className = 'done'; items[++i].className = 'on'; } }, 900);
  return { done: () => { clearInterval(t); items.forEach(x => (x.className = 'done')); return new Promise(r => setTimeout(() => { el.remove(); r(); }, 450)); }, fail: () => { clearInterval(t); el.remove(); } };
}

async function form({ patient, doctor }) {
  const [samples, status] = await Promise.all([api.get('/api/samples'), api.get('/api/status')]);
  let patients = [], pid = patient?.id || null;
  if (doctor) {
    patients = await api.get('/api/doctor/patients');
    const q = new URLSearchParams(location.hash.split('?')[1] || '').get('patient');
    pid = q ? +q : null;
  }
  let file = null, sample = null;

  const preview = h('div'), fileIn = h('input', { type: 'file', accept: 'image/png,image/jpeg,.dcm', class: 'sr', id: 'file', onchange: e => pick(e.target.files[0]) });
  const drop = h('label', { class: 'dropzone', for: 'file', tabIndex: 0, onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileIn.click(); } },
    ondragover: e => { e.preventDefault(); drop.classList.add('over'); }, ondragleave: () => drop.classList.remove('over'), ondrop: e => { e.preventDefault(); drop.classList.remove('over'); pick(e.dataTransfer.files[0]); } },
    preview, h('b', null, 'Drop a chest X-ray here'), h('div', { class: 'small muted' }, 'or click to choose a PNG or JPEG file'));
  function pick(f) {
    if (!f) return;
    if (!/^image\/(png|jpeg)$/.test(f.type)) { toast('Choose a PNG or JPEG image.', 'err'); return; }
    file = f; sample = null; sampleBtns.forEach(b => b.setAttribute('aria-pressed', 'false'));
    preview.replaceChildren(h('img', { src: URL.createObjectURL(f), alt: 'Selected X-ray' }), h('div', { class: 'small' }, f.name));
  }
  const sampleBtns = samples.map(s => h('button', { type: 'button', class: 'sample', 'aria-pressed': 'false', title: s.blurb, onclick: e => {
    sample = s; file = null; fileIn.value = ''; preview.replaceChildren();
    sampleBtns.forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget)));
    if (!history.value.trim()) { history.value = s.symptoms; parse(); }
    if (ageIn) ageIn.value = s.age; if (sexIn) sexIn.value = s.sex;
  } }, h('img', { src: s.image, alt: '', loading: 'lazy' }), h('span', null, s.title)));

  const history = h('textarea', { rows: 5, maxLength: 4000, placeholder: 'For example: 58 year old man, 4 days of fever and a cough with yellow sputum. No haemoptysis.', oninput: () => { count.textContent = history.value.length; parse(); } });
  const count = h('span', null, '0');
  const parsed = h('div', { class: 'parse', 'aria-live': 'polite' }, h('div', { class: 'small muted' }, 'Type the history and MediSynapse shows how it reads it.'));
  const parse = debounce(async () => {
    const t = history.value.trim();
    if (!t) { parsed.replaceChildren(h('div', { class: 'small muted' }, 'Type the history and MediSynapse shows how it reads it.')); return; }
    try {
      const r = await api.post('/api/parse-symptoms', { text: t });
      mount(parsed,
        h('h4', null, 'Present'), h('div', { class: 'chips' }, r.present.length ? r.present.map(p => h('span', { class: 'chip yes pop' }, p.label, p.duration ? ' · ' + p.duration : '')) : h('span', { class: 'small muted' }, 'None found')),
        r.absent.length ? [h('h4', { style: { marginTop: '10px' } }, 'Absent'), h('div', { class: 'chips' }, r.absent.map(p => h('span', { class: 'chip no pop' }, p.label)))] : null);
    } catch { /* the preview is a convenience; the real parse happens on submit */ }
  }, 350);

  const prof = patient || patients.find(p => p.id === pid) || {};
  const ageIn = h('input', { inputMode: 'numeric', maxLength: 3, placeholder: 'Years', value: prof.age || '' });
  const sexIn = h('select', null, [['', 'Not given'], ['F', 'Female'], ['M', 'Male']].map(([v, t]) => h('option', { value: v, selected: v === (prof.sex || '') }, t)));
  const title = h('input', { placeholder: 'Chest X-ray', maxLength: 80 });
  const live = h('input', { type: 'checkbox' });
  const patSel = doctor ? h('select', { required: true, onchange: e => { pid = +e.target.value || null; const p = patients.find(x => x.id === pid); if (p) { ageIn.value = p.age || ''; sexIn.value = p.sex === 'O' ? '' : (p.sex || ''); } } },
    h('option', { value: '' }, 'Choose a patient'), patients.map(p => h('option', { value: p.id, selected: p.id === pid }, `${p.name} (${p.mrn})`))) : null;
  const err = h('div', { class: 'alert err', role: 'alert', hidden: true });
  const btn = h('button', { class: 'btn lg', type: 'submit' }, icon('pulse', 18), doctor ? 'Analyse X-ray' : 'Send for review');

  const addPatient = () => {
    const name = h('input', { placeholder: 'Full name' }), dob = h('input', { type: 'date' }), sex = h('select', null, [['', 'Sex'], ['F', 'Female'], ['M', 'Male'], ['O', 'Other']].map(([v, t]) => h('option', { value: v }, t))), phone = h('input', { type: 'tel', placeholder: 'Phone' });
    const e2 = h('div', { class: 'alert err', hidden: true });
    modal({ title: 'Register a walk-in patient', body: h('div', { class: 'stack' }, e2, h('label', { class: 'field' }, h('span', null, 'Full name'), name), h('div', { class: 'grid2' }, h('label', { class: 'field' }, h('span', null, 'Date of birth'), dob), h('label', { class: 'field' }, h('span', null, 'Sex'), sex)), h('label', { class: 'field' }, h('span', null, 'Phone'), phone)),
      actions: [{ label: 'Cancel' }, { label: 'Register patient', kind: 'primary', close: false, run: async (ev, close) => {
        try { const r = await api.post('/api/doctor/patients', { name: name.value, dob: dob.value, sex: sex.value, phone: phone.value });
          const p = { id: r.id, mrn: r.mrn, name: name.value, sex: sex.value, age: null }; patients.push(p); patSel.append(h('option', { value: p.id, selected: true }, `${p.name} (${p.mrn})`)); patSel.value = p.id; pid = p.id; close(); toast('Patient registered'); }
        catch (x) { e2.textContent = x.message; e2.hidden = false; } } }] });
  };

  const root = h('form', { class: 'stack', novalidate: true, onsubmit: async e => {
    e.preventDefault(); err.hidden = true;
    if (doctor && !pid) return fail('Choose the patient this X-ray belongs to.');
    if (!file && !sample) return fail('Add a chest X-ray or choose a demo case.');
    const fd = new FormData();
    if (file) fd.append('image', file); else fd.append('sample_id', sample.id);
    fd.append('symptoms', history.value); fd.append('age', ageIn.value.trim()); fd.append('sex', sexIn.value); fd.append('title', title.value.trim() || (sample ? sample.title : 'Chest X-ray'));
    if (live.checked) fd.append('live', '1');
    const src = file ? URL.createObjectURL(file) : sample.image;
    const an = analyzing(src);
    try {
      const r = await api.post(doctor ? `/api/doctor/patients/${pid}/studies` : '/api/patient/studies', fd);
      await an.done();
      if (doctor) location.hash = '#/d/study/' + r.id; else { toast('Sent to a doctor for review'); location.hash = '#/p/history'; }
    } catch (x) { an.fail(); fail(x.message); }
    function fail(m) { err.textContent = m; err.hidden = false; err.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
  } },
    status.engine.kind === 'heuristic' ? h('div', { class: 'alert info' }, icon('info', 18), h('span', null, h('b', null, 'Demo engine. '), 'This server has no trained image model installed, so results are for demonstration only. See the README to install the trained models.')) : null,
    err,
    doctor ? h('div', { class: 'card stack' }, h('h3', null, 'Patient'), h('div', { class: 'row wrap' }, h('label', { class: 'field grow' }, h('span', { class: 'sr' }, 'Patient'), patSel), h('button', { type: 'button', class: 'btn sec', onclick: addPatient }, icon('plus', 17), 'New walk-in patient'))) : null,
    h('div', { class: 'card stack' }, h('h3', null, '1. The X-ray'), fileIn, drop,
      h('div', { class: 'small muted' }, 'No X-ray to hand? Use a demo case. These are drawings, not real patients.'), h('div', { class: 'samples' }, sampleBtns)),
    h('div', { class: 'card stack' }, h('h3', null, '2. How the patient feels'),
      h('label', { class: 'field' }, h('span', { class: 'sr' }, 'History'), history, h('div', { class: 'hint' }, count, ' / 4000. Write it naturally. Negatives such as “no fever” are understood.')), parsed,
      h('div', { class: 'grid3' }, h('label', { class: 'field' }, h('span', null, 'Age'), ageIn), h('label', { class: 'field' }, h('span', null, 'Sex'), sexIn), h('label', { class: 'field' }, h('span', null, 'Title'), title)),
      doctor ? h('label', { class: 'row small', style: { cursor: 'pointer' } }, live, 'Also search PubMed live for newer papers (needs internet)') : null),
    h('div', null, btn));
  return root;
}

export async function patientNew() {
  const { profile } = await api.get('/api/patient/profile');
  const age = profile.dob ? Math.floor((Date.now() - new Date(profile.dob)) / 31557600000) : null;
  return h('div', { class: 'page', style: { maxWidth: '860px' } }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Upload an X-ray'), h('p', null, 'A doctor reviews it before you see any result.'))),
    await form({ patient: { id: profile.id, age, sex: profile.sex === 'O' ? '' : profile.sex } }));
}
export async function doctorNew() {
  return h('div', { class: 'page', style: { maxWidth: '860px' } }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'New study'), h('p', null, 'Choose a patient, add the film and the history.'))), await form({ doctor: true }));
}
