/* Pieces used by more than one role: confidence bars, reference cards, the report document. */
import { h, icon, pct, date, badge } from '../ui.js';
import { createViewer } from '../viewer.js';

const KIND = { guideline: 'Guideline', review: 'Review', primary: 'Study', reference: 'Reference', pubmed: 'PubMed' };

export function refCard(c) {
  const extra = [];
  if (c.doi) extra.push(['DOI', 'https://doi.org/' + c.doi]);
  if (c.pmid) extra.push(['PubMed', 'https://pubmed.ncbi.nlm.nih.gov/' + c.pmid + '/']);
  for (const l of c.links || []) if (l.url !== c.url && !extra.some(e => e[1] === l.url)) extra.push([l.label, l.url]);
  return h('div', { class: 'ref' },
    h('a', { href: c.url, target: '_blank', rel: 'noopener noreferrer', style: { textDecoration: 'none', color: 'inherit', display: 'block' }, 'aria-label': c.title + '. Opens the source in a new tab.' },
      h('div', { class: 'k' }, h('span', null, KIND[c.kind] || 'Reference', c.venue ? ' · ' + c.venue : ''), c.relevance != null && c.origin !== 'curated' ? null : null),
      h('div', { class: 't' }, c.title),
      h('div', { class: 'small muted' }, c.source),
      h('span', { class: 'o' }, 'Open the source', icon('link', 14))),
    extra.length ? h('div', { class: 'ref-links' }, extra.map(([l, u]) => h('a', { href: u, target: '_blank', rel: 'noopener noreferrer' }, l))) : null);
}

const bandColor = v => v >= .6 ? '#d9770a' : v >= .35 ? '#e9ae45' : '#7fb0b6';
/* rows: [{label, score|null, key, decision?}] ; shows every assessed condition, collapses the rest */
export function confidenceBars(rows, { highlight = [] } = {}) {
  const ok = rows.filter(r => r.score != null).sort((a, b) => b.score - a.score);
  const na = rows.filter(r => r.score == null);
  return h('div', { class: 'bars' },
    ok.map((r, i) => h('div', { class: 'bar-row' + (highlight.includes(r.key) ? ' top' : '') },
      h('span', null, r.label, r.decision ? h('span', { class: 'tiny muted' }, ' · ' + r.decision) : null),
      h('div', { class: 'bar', role: 'img', 'aria-label': r.label + ' ' + pct(r.score) }, h('i', { style: { '--w': (r.score * 100).toFixed(1) + '%', '--c': bandColor(r.score), '--d': (i * 0.04) + 's' } })),
      h('span', { class: 'v' }, pct(r.score)))),
    na.length ? h('div', { class: 'small muted', style: { marginTop: '6px' } }, 'Not assessed by this engine: ' + na.map(r => r.label).join(', ') + '.') : null);
}

export function chipsFrom(history) {
  return h('div', { class: 'gap-s' },
    h('div', { class: 'chips' }, history.present.length ? history.present.map(p => h('span', { class: 'chip yes' }, p.label, p.duration ? ' · ' + p.duration : '')) : h('span', { class: 'muted small' }, 'No symptoms recorded.')),
    history.absent.length ? h('div', { class: 'chips' }, h('span', { class: 'small muted' }, 'Does not have:'), history.absent.map(a => h('span', { class: 'chip no' }, a))) : null);
}

const SEX = { M: 'Male', F: 'Female', O: 'Other' };
export function reportDoc(r, { studyId, imageUrl, pdf = true } = {}) {
  const p = r.patient, imgFindings = r.findings.map(f => ({ id: f.id, bbox: f.bbox, letter: f.letter }));
  const viewer = imageUrl ? createViewer({ src: imageUrl, boxes: imgFindings, compact: true, label: 'X-ray for ' + p.name }) : null;
  const kv = (k, v) => h('div', null, h('dt', null, k), h('dd', null, v || 'Not recorded'));
  const doc = h('article', { class: 'paper' },
    h('div', { class: 'row wrap', style: { justifyContent: 'space-between', marginBottom: '14px' } },
      h('div', null, h('h2', null, 'Chest X-ray report'), h('div', { class: 'muted small' }, r.study.title, ' · ', date(r.study.created))),
      r.finalized ? badge('finalized', 'Signed ' + date(r.finalized_at)) : badge('in_review', 'Preview, not signed')),
    h('h3', null, 'Patient'),
    h('dl', { class: 'kv' }, kv('Name', p.name), kv('Medical record no.', p.mrn), kv('Age and sex', [p.age ? p.age + ' years' : '', SEX[p.sex] || ''].filter(Boolean).join(', ')), kv('Date of birth', p.dob),
      kv('Blood group', p.blood_group), kv('Allergies', p.allergies), kv('Conditions', p.conditions), kv('Medications', p.medications)),
    h('h3', null, 'Clinical history'), r.history.text ? h('p', { class: 'muted' }, r.history.text) : null, chipsFrom(r.history),
    h('h3', null, 'X-ray findings approved by the doctor'),
    h('div', { class: viewer ? 'fix-cols' : '' }, viewer ? viewer.el : null,
      r.findings.length ? h('div', { class: 'stack' }, r.findings.map(f => h('div', { class: 'card flat', style: { padding: '14px' } },
        h('div', { class: 'row' }, h('span', { class: 'letter' }, f.letter), h('div', { class: 'grow' }, h('h4', { style: { fontSize: '16px' } }, f.label), h('div', { class: 'small muted' }, f.location, ' · ', f.severity)),
          f.ai_score != null ? h('div', { class: 'conf' }, h('b', null, pct(f.ai_score)), h('span', null, f.source === 'edited' ? 'AI, as ' + f.ai_label : 'AI confidence')) : h('span', { class: 'badge' }, 'Added by doctor')),
        h('div', { style: { marginTop: '8px' } }, h('span', { class: 'badge ' + (f.source === 'edited' ? 'in_review' : 'finalized') }, h('i'), f.doctor_status)),
        f.pattern_estimate ? h('p', { class: 'small muted', style: { margin: '8px 0 0' } }, `Airspace pattern: ${f.pattern_estimate.label}, about ${Math.round(f.pattern_estimate.share * 100)}% (${f.pattern_estimate.source}).`) : null,
        f.ctr ? h('p', { class: 'small muted', style: { margin: '6px 0 0' } }, 'Cardiothoracic ratio ' + f.ctr + '.') : null,
        f.note ? h('p', { class: 'small', style: { margin: '8px 0 0' } }, h('b', null, 'Doctor’s note: '), f.note) : null)))
        : h('div', { class: 'alert ok' }, icon('check', 18), 'The doctor did not confirm any abnormal finding on this X-ray.')),
    h('h3', null, 'AI confidence for every condition'),
    h('p', { class: 'small muted' }, 'The model’s estimate for each condition on this image, combined with the history where it matters. These are not diagnoses.'),
    confidenceBars(r.class_table, { highlight: r.findings.map(f => f.key) }),
    h('h3', null, 'Medical references'),
    r.references.length ? h('div', { class: 'grid2' }, r.references.map(refCard)) : h('p', { class: 'muted small' }, 'No references: no abnormal finding was confirmed.'),
    h('h3', null, 'Doctor’s final impression'), h('div', { class: 'impr' }, r.impression || 'Not provided'),
    r.plan ? [h('h4', { style: { margin: '14px 0 4px' } }, 'Recommended plan'), h('p', { style: { whiteSpace: 'pre-wrap' } }, r.plan)] : null,
    r.doctor ? h('div', { class: 'sig' }, h('b', null, 'Signed by ' + r.doctor.name), h('div', { class: 'muted small' }, [r.doctor.specialty, r.doctor.hospital, r.doctor.license_no && 'Reg. no. ' + r.doctor.license_no].filter(Boolean).join(' · '))) : null,
    h('p', { class: 'small muted', style: { marginTop: '18px' } }, r.disclaimer));
  const actions = h('div', { class: 'row wrap', style: { marginBottom: '14px' } },
    pdf && r.finalized && studyId ? h('a', { class: 'btn', href: `/api/studies/${studyId}/report.pdf?download=1` }, icon('download', 17), 'Download PDF') : null,
    pdf && r.finalized && studyId ? h('a', { class: 'btn sec', href: `/api/studies/${studyId}/report.pdf`, target: '_blank', rel: 'noopener' }, icon('eye', 17), 'Open PDF') : null,
    h('button', { class: 'btn sec', onclick: () => window.print() }, 'Print'));
  return h('div', null, actions, doc);
}

export function studyThumb(id) { return h('img', { src: `/api/studies/${id}/image.png`, alt: '', loading: 'lazy', style: { width: '100%', aspectRatio: '1', objectFit: 'cover', display: 'block', background: '#000' } }); }
