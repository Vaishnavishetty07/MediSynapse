/* The doctor's review workspace: read the film, decide on every AI finding, write the impression, sign.
   Only findings the doctor agrees with, edits or adds reach the final report. */
import { h, icon, pct, date, badge, toast, modal, confirmBox, withBusy, debounce, initials } from '../ui.js';
import * as api from '../api.js';
import { createViewer } from '../viewer.js';
import { refCard, confidenceBars, chipsFrom, reportDoc } from './shared.js';

const SEX = { M: 'Male', F: 'Female', O: 'Other' };
const STATE = { present: 'Likely', possible: 'Possible' };
const SUB_COLOR = { covid19: '#8b5cf6', bacterial: '#d9770a', viral: '#2a62c4' };

export async function review(id) {
  const d = await api.get('/api/studies/' + id);
  const pbar = patientBar(d);
  if (d.status === 'finalized') return finalView(d, pbar);
  return workspace(d, pbar);
}

function patientBar(d) {
  const p = d.patient, pr = d.profile || {};
  const dd = (k, v) => v ? h('div', null, h('dt', null, k), h('dd', null, v)) : null;
  return h('div', { class: 'pbar' }, h('span', { class: 'avatar' }, initials(p.name)),
    h('div', null, h('a', { href: '#/d/patient/' + p.id, style: { color: 'inherit', textDecoration: 'none' } }, h('b', { style: { fontFamily: 'var(--head)', fontSize: '18px' } }, p.name)), h('div', { class: 'small muted' }, p.mrn, ' · ', d.title, ' · ', date(d.created, true))),
    h('dl', null, dd('Age and sex', [d.age ? d.age + ' y' : '', SEX[d.sex] || ''].filter(Boolean).join(', ')), dd('Allergies', pr.allergies), dd('Conditions', pr.conditions), dd('Smoking', pr.smoking)), badge(d.status));
}

function finalView(d, pbar) {
  const prev = d.previous;
  return h('div', { class: 'page' }, h('a', { href: '#/d/queue', class: 'small' }, 'Review queue'), h('div', { style: { height: '8px' } }), pbar,
    h('div', { class: 'alert ok', style: { marginBottom: '14px' } }, icon('lock', 18), 'This report is signed and can no longer be changed.'),
    reportDoc(d.report, { studyId: d.id, imageUrl: `/api/studies/${d.id}/image.png` }));
}

function workspace(d, pbar) {
  const R = d.result, LABELS = d.labels;
  const shown = R.findings.filter(f => f.state !== 'not seen').sort((a, b) => b.score - a.score);
  const draft = d.draft || { decisions: {}, manual: [], impression: '', plan: '' };
  const S = { dec: structuredClone(draft.decisions || {}), manual: structuredClone(draft.manual || []), impression: draft.impression || '', plan: draft.plan || '', sel: null, dirty: false };
  const heat = {}, boxes = [];
  shown.forEach((f, i) => { f.letter = String.fromCharCode(65 + i); if (f.heatmap) heat[f.id] = f.heatmap; boxes.push({ id: f.id, bbox: f.bbox, letter: f.letter }); });

  const viewer = createViewer({ src: `/api/studies/${d.id}/image.png`, boxes, heat, label: 'Chest X-ray of ' + d.patient.name });
  const saved = h('span', { class: 'small muted' }, draft.saved_at ? 'Draft saved ' + date(draft.saved_at, true) : 'Not saved yet');

  /* ---------- findings ---------- */
  const cards = new Map();
  const fndCard = f => {
    const body = h('div', { class: 'fnd-b' });
    const el = h('div', { class: 'fnd', dataset: { id: f.id } });
    const btns = {};
    const set = a => {
      if (S.dec[f.id]?.action === a) { delete S.dec[f.id]; } else S.dec[f.id] = { ...(S.dec[f.id] || {}), action: a, note: S.dec[f.id]?.note || '' };
      if (a === 'edit' && S.dec[f.id] && !S.dec[f.id].edit) S.dec[f.id].edit = { key: f.key, severity: f.severity, location: f.location };
      sync(); changed();
    };
    ['agree', 'disagree', 'edit'].forEach(a => { btns[a] = h('button', { type: 'button', class: 'dec ' + a, onclick: () => set(a) }, icon(a === 'agree' ? 'check' : a === 'disagree' ? 'x' : 'edit', 17), a[0].toUpperCase() + a.slice(1)); });
    const note = h('textarea', { rows: 2, placeholder: 'Add a note (optional)', 'aria-label': 'Note for ' + f.label, oninput: e => { if (S.dec[f.id]) { S.dec[f.id].note = e.target.value; changed(); } } });
    const editBox = h('div', { class: 'card tint stack', hidden: true });
    const keySel = h('select', { 'aria-label': 'Condition', onchange: e => { S.dec[f.id].edit.key = e.target.value; changed(); } }, Object.entries(LABELS).map(([k, v]) => h('option', { value: k }, v)));
    const sevSel = h('select', { 'aria-label': 'Severity', onchange: e => { S.dec[f.id].edit.severity = e.target.value; changed(); } }, d.severities.map(s => h('option', { value: s }, s[0].toUpperCase() + s.slice(1))));
    const locIn = h('input', { 'aria-label': 'Location', placeholder: 'e.g. right lower zone', oninput: e => { S.dec[f.id].edit.location = e.target.value; changed(); } });
    editBox.append(h('div', { class: 'small muted' }, 'Change what this finding is called, how severe it is or where it sits. Pick COVID-19 pneumonia here if the pattern fits.'), h('label', { class: 'field' }, h('span', null, 'Condition'), keySel),
      h('div', { class: 'grid2' }, h('label', { class: 'field' }, h('span', null, 'Severity'), sevSel), h('label', { class: 'field' }, h('span', null, 'Location'), locIn)));

    const why = (f.symptom_reasons || []).length ? h('div', null, h('div', { class: 'small muted', style: { marginBottom: '5px' } }, 'History moved the score ' + (f.symptom_shift > 0.05 ? 'up' : f.symptom_shift < -0.05 ? 'down' : 'very little') + ' (image alone: ' + pct(f.image_score) + ')'),
      h('div', { class: 'chips' }, f.symptom_reasons.map(r => h('span', { class: 'chip ' + (r.shift > 0 ? 'yes' : '') }, (r.shift > 0 ? '+ ' : '− ') + r.label)))) : null;
    const sub = f.subtype ? h('div', { class: 'subtype' }, h('b', null, f.subtype.source === 'model' ? 'Airspace disease, by trained model' : 'What kind of airspace disease?'),
      h('div', { class: 'small muted', style: { margin: '2px 0 8px' } }, f.subtype.source === 'model' ? 'Share of the airspace pattern, from the multi-class model.' : 'A pattern-based estimate from distribution and history. It is not a diagnosis. Edit the finding if you disagree.'),
      h('div', { class: 'bars' }, f.subtype.probs.map((p, i) => h('div', { class: 'bar-row' + (i === 0 ? ' top' : '') }, h('span', null, p.label), h('div', { class: 'bar' }, h('i', { style: { '--w': p.share * 100 + '%', '--c': SUB_COLOR[p.key] || 'var(--accent)' } })), h('span', { class: 'v' }, pct(p.share))))),
      (f.subtype.reasons || []).length ? h('ul', { class: 'small muted', style: { margin: '8px 0 0', paddingLeft: '18px' } }, f.subtype.reasons.slice(0, 4).map(r => h('li', null, typeof r === 'string' ? r : r.text || r.label))) : null) : null;
    const refs = (R.evidence?.[f.key]?.cards || []);
    const ev = refs.length ? h('details', { class: 'fold' }, h('summary', null, 'Supporting references (' + refs.length + ')'), h('div', { class: 'in-b stack' }, refs.map(refCard))) : null;

    body.append(why, sub, ev, h('div', { class: 'decide', role: 'group', 'aria-label': 'Your decision on ' + f.label }, btns.agree, btns.disagree, btns.edit), editBox, note);
    const head = h('div', { class: 'fnd-h', tabIndex: 0, role: 'button', 'aria-label': 'Show ' + f.label + ' on the film', onclick: () => select(f.id), onkeydown: e => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), select(f.id)) },
      h('span', { class: 'letter' }, f.letter), h('div', null, h('h4', null, f.label), h('div', { class: 'loc' }, f.location, ' · ', f.severity, ' · ', STATE[f.state] || f.state)), h('div', { class: 'conf' }, h('b', null, pct(f.score)), h('span', null, 'AI confidence')));
    el.append(head, body);
    cards.set(f.id, { el, btns, note, editBox, keySel, sevSel, locIn });
    return el;
  };

  function sync() {
    for (const f of shown) {
      const c = cards.get(f.id), d0 = S.dec[f.id];
      c.el.dataset.d = d0?.action || '';
      for (const a of ['agree', 'disagree', 'edit']) c.btns[a].setAttribute('aria-pressed', String(d0?.action === a));
      c.editBox.hidden = d0?.action !== 'edit';
      if (d0?.action === 'edit') { c.keySel.value = d0.edit.key; c.sevSel.value = d0.edit.severity; if (document.activeElement !== c.locIn) c.locIn.value = d0.edit.location; }
      if (document.activeElement !== c.note) c.note.value = d0?.note || '';
      c.note.hidden = !d0;
    }
    const n = Object.keys(S.dec).length;
    prog.firstChild.style.width = (shown.length ? n / shown.length * 100 : 100) + '%';
    progTxt.textContent = shown.length ? `${n} of ${shown.length} findings decided` : 'No AI findings to decide';
    const why = blockers();
    sign.disabled = !!why; sign.title = why || 'Sign and finalize the report';
    signHint.textContent = why || '';
  }
  function blockers() {
    const open = shown.filter(f => !S.dec[f.id]);
    if (open.length) return 'Decide on ' + open.map(f => f.letter).join(', ') + ' first.';
    for (const f of shown) { const e = S.dec[f.id].edit; if (S.dec[f.id].action === 'edit' && !e.location.trim()) return 'Add a location to the edited finding ' + f.letter + '.'; }
    if (!S.impression.trim()) return 'Write your final impression.';
    return '';
  }

  function select(id, zoom = true) {
    S.sel = id;
    cards.forEach((c, k) => c.el.classList.toggle('sel', k === id));
    viewer.highlight(id); viewer.setHeat(viewer.hasHeat(id) ? id : null);
    const f = shown.find(x => x.id === id);
    if (zoom && f?.bbox?.some(Boolean)) { const [x0, y0, x1, y1] = f.bbox; viewer.setView({ k: Math.min(2.2, .75 / Math.max(x1 - x0, y1 - y0)), cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 }); }
  }

  /* ---------- added findings ---------- */
  const manualBox = h('div', { class: 'stack' });
  const drawManual = () => {
    manualBox.replaceChildren(...S.manual.map((m, i) => h('div', { class: 'card flat row wrap', style: { padding: '12px 14px' } }, h('span', { class: 'letter', style: { background: 'var(--accent-soft)', color: 'var(--accent-ink)' } }, '+'),
      h('div', { class: 'grow' }, h('b', null, m.label), h('div', { class: 'small muted' }, m.location, ' · ', m.severity, m.note ? ' · ' + m.note : '')), h('button', { class: 'btn ghost sm', 'aria-label': 'Remove ' + m.label, onclick: () => { S.manual.splice(i, 1); drawManual(); changed(); } }, icon('x', 15)))));
  };
  const addManual = () => {
    const key = h('select', null, Object.entries(LABELS).map(([k, v]) => h('option', { value: k }, v))), sev = h('select', null, d.severities.map(s => h('option', { value: s }, s[0].toUpperCase() + s.slice(1)))), loc = h('input', { placeholder: 'e.g. left upper zone' }), nt = h('textarea', { rows: 2, placeholder: 'Note (optional)' });
    const err = h('div', { class: 'alert err', hidden: true });
    modal({ title: 'Add a finding the AI missed', body: h('div', { class: 'stack' }, err, h('label', { class: 'field' }, h('span', null, 'Condition'), key), h('div', { class: 'grid2' }, h('label', { class: 'field' }, h('span', null, 'Severity'), sev), h('label', { class: 'field' }, h('span', null, 'Location'), loc)), h('label', { class: 'field' }, h('span', null, 'Note'), nt)),
      actions: [{ label: 'Cancel' }, { label: 'Add finding', kind: 'primary', close: false, run: (e, close) => {
        if (!loc.value.trim()) { err.textContent = 'Enter where on the film this is.'; err.hidden = false; return; }
        S.manual.push({ key: key.value, label: LABELS[key.value], severity: sev.value, location: loc.value.trim(), note: nt.value.trim() }); drawManual(); changed(); close(); } }] });
  };

  /* ---------- saving ---------- */
  const payload = () => ({ decisions: S.dec, manual: S.manual, impression: S.impression, plan: S.plan });
  let timer;
  function changed() { S.dirty = true; saved.textContent = 'Unsaved changes'; sync(); clearTimeout(timer); timer = setTimeout(() => save(true), 1800); }
  async function save(quiet) {
    clearTimeout(timer);
    try { const r = await api.put(`/api/studies/${d.id}/draft`, payload()); S.dirty = false; saved.textContent = 'Draft saved ' + date(r.saved_at, true); if (!quiet) toast('Draft saved'); return true; }
    catch (x) { saved.textContent = 'Not saved: ' + x.message; if (!quiet) toast(x.message, 'err'); return false; }
  }
  const imp = h('textarea', { rows: 5, placeholder: 'Your final impression for the report. For example: Right lower zone consolidation in keeping with community-acquired pneumonia. No effusion.', oninput: e => { S.impression = e.target.value; changed(); } }, S.impression);
  const plan = h('textarea', { rows: 3, placeholder: 'Recommended plan or follow-up (optional)', oninput: e => { S.plan = e.target.value; changed(); } }, S.plan);

  async function preview() {
    if (!(await save(true))) { toast('Fix the problem shown under the findings before previewing.', 'err'); return; }
    const r = await api.get(`/api/studies/${d.id}/preview`);
    modal({ title: 'Report preview', wide: true, body: h('div', null, h('div', { class: 'alert info', style: { marginBottom: '12px' } }, icon('info', 18), 'This is what the report will contain. Findings you disagreed with are left out.'), reportDoc(r, { pdf: false, imageUrl: `/api/studies/${d.id}/image.png` })), actions: [{ label: 'Close' }] });
  }
  async function finalize() {
    const ok = await confirmBox('Sign and finalize this report?', `${Object.values(S.dec).filter(x => x.action !== 'disagree').length + S.manual.length} finding(s) will be included. ${Object.values(S.dec).filter(x => x.action === 'disagree').length} rejected finding(s) will be left out. After you sign, the report cannot be changed and the patient can read it.`, 'Sign report', 'ok');
    if (!ok) return;
    try { await withBusy(sign, () => api.post(`/api/studies/${d.id}/finalize`, payload())); toast('Report signed'); window.dispatchEvent(new HashChangeEvent('hashchange')); }
    catch (x) { toast(x.message, 'err'); }
  }

  const prog = h('div', { class: 'prog' }, h('i', { style: { width: '0%' } })), progTxt = h('span', { class: 'small' });
  const sign = h('button', { class: 'btn ok', onclick: finalize }, icon('lock', 17), 'Sign and finalize');
  const signHint = h('span', { class: 'small muted grow' });
  const dock = h('div', { class: 'dock' }, prog, progTxt, signHint, saved, h('button', { class: 'btn sec', onclick: () => save(false) }, icon('save', 17), 'Save draft'), h('button', { class: 'btn sec', onclick: preview }, icon('eye', 17), 'Preview'), sign);

  /* ---------- previous X-rays ---------- */
  const prevBox = d.previous.length ? h('div', { class: 'card' }, h('h3', null, 'Previous X-rays of this patient'), h('div', { class: 'list' }, d.previous.map(p => h('div', { class: 'item' },
    h('span', { class: 'grow' }, h('div', { class: 't' }, p.title), h('div', { class: 's' }, date(p.created))), badge(p.status),
    h('button', { class: 'btn sec sm', onclick: () => compare(p) }, icon('split', 15), 'Compare'), h('a', { class: 'btn ghost sm', href: '#/d/study/' + p.id }, 'Open'))))) : null;
  function compare(p) {
    let va, vb;
    va = createViewer({ src: `/api/studies/${p.id}/image.png`, label: p.title, onView: v => vb?.setView(v) });
    vb = createViewer({ src: `/api/studies/${d.id}/image.png`, boxes, heat, label: d.title, onView: v => va?.setView(v) });
    modal({ title: 'Compare with an earlier X-ray', wide: true, body: h('div', null, h('p', { class: 'small muted' }, 'Pan and zoom one film and the other follows.'),
      h('div', { class: 'compare' }, h('div', null, h('h4', null, 'Earlier: ', p.title, ' · ', date(p.created)), va.el), h('div', null, h('h4', null, 'This study: ', d.title), vb.el))), actions: [{ label: 'Close' }] });
  }

  /* ---------- layout ---------- */
  shown.forEach(f => fndCard(f));
  drawManual();
  const right = h('div', { class: 'stack' },
    h('div', { class: 'card' }, h('h3', null, 'Clinical history'), R.patient?.text ? h('p', { class: 'small muted' }, R.patient.text) : null, chipsFrom({ present: R.signals.filter(s => s.present).map(s => ({ label: s.label, duration: s.duration_text })), absent: R.signals.filter(s => !s.present).map(s => s.label) })),
    h('div', null, h('div', { class: 'card-h', style: { display: 'flex', justifyContent: 'space-between', margin: '4px 2px 10px' } }, h('h3', null, 'AI findings'), h('span', { class: 'small muted' }, 'Decide on each one')),
      shown.length ? h('div', { class: 'stack' }, shown.map(f => cards.get(f.id).el)) : h('div', { class: 'alert ok' }, icon('check', 18), 'The AI found no abnormality. Write your impression to complete the report.'),
      manualBox, h('button', { class: 'btn sec sm', style: { marginTop: '12px' }, onclick: addManual }, icon('plus', 16), 'Add a finding the AI missed')),
    h('details', { class: 'fold', open: true }, h('summary', null, 'AI confidence for every condition'), h('div', { class: 'in-b' }, confidenceBars(R.class_scores, { highlight: shown.map(f => f.key) }))),
    h('div', { class: 'card stack' }, h('h3', null, 'Your final impression'), h('label', { class: 'field' }, h('span', { class: 'sr' }, 'Final impression'), imp), h('label', { class: 'field' }, h('span', null, 'Plan'), plan)),
    prevBox,
    h('p', { class: 'small muted' }, 'Engine: ', R.engine.name, R.engine.kind === 'heuristic' ? ' (demonstration only, not a trained model).' : '.'));

  const page = h('div', { class: 'page', style: { maxWidth: '1360px' } }, h('a', { href: '#/d/queue', class: 'small' }, 'Review queue'), h('div', { style: { height: '8px' } }), pbar,
    h('div', { class: 'rv' }, h('div', { class: 'rv-left' }, viewer.el, h('div', { class: 'small muted' }, 'Click a finding to see where the AI looked. Letters on the film match the findings.')), right), dock);
  sync();
  requestAnimationFrame(() => { if (shown[0]) select(shown[0].id, false); viewer.measure(); });
  const guard = e => { if (!page.isConnected) { window.removeEventListener('beforeunload', guard); return; } if (S.dirty) { e.preventDefault(); e.returnValue = ''; } };
  window.addEventListener('beforeunload', guard);
  return page;
}
