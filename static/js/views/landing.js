import { h, icon, logoMark } from '../ui.js';

const XRAY = `<svg class="xr" viewBox="0 0 400 420" role="img" aria-label="Animated chest X-ray being scanned, with a highlighted finding in the right lower zone">
<defs>
 <radialGradient id="lg" cx="50%" cy="45%" r="60%"><stop offset="0" stop-color="#6d7f8c"/><stop offset=".7" stop-color="#2f3e49"/><stop offset="1" stop-color="#16212a"/></radialGradient>
 <radialGradient id="hb" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#ff3b1f" stop-opacity=".95"/><stop offset=".45" stop-color="#ff9a1f" stop-opacity=".6"/><stop offset="1" stop-color="#ffd646" stop-opacity="0"/></radialGradient>
 <linearGradient id="sc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5fe6d2" stop-opacity="0"/><stop offset="1" stop-color="#7ff3e1" stop-opacity=".85"/></linearGradient>
 <clipPath id="cp"><rect width="400" height="420"/></clipPath>
</defs>
<rect width="400" height="420" fill="#050a0e"/>
<g clip-path="url(#cp)">
 <path d="M200 30v380" stroke="#3b4b57" stroke-width="16" opacity=".5"/>
 <path d="M70 60c40 18 90 22 130 14 40 8 90 4 130-14" stroke="#4a5c69" stroke-width="7" fill="none" opacity=".7" stroke-linecap="round"/>
 <path d="M178 70C140 78 92 118 84 210c-6 70 6 120 52 138 26 10 46-4 58-26 4-60 2-170-16-252z" fill="url(#lg)" opacity=".92"/>
 <path d="M222 70c38 8 86 48 94 140 6 70-6 120-52 138-26 10-46-4-58-26-4-60-2-170 16-252z" fill="url(#lg)" opacity=".92"/>
 <path d="M196 220c-26 10-52 40-52 92 20 22 52 28 64 8 6-40 2-80-12-100z" fill="#0d151c" opacity=".78"/>
 <g stroke="#7d909d" stroke-width="4.5" fill="none" opacity=".42" stroke-linecap="round">
  <path d="M196 96C150 98 106 114 80 148"/><path d="M196 132C146 136 100 156 74 200"/><path d="M196 170C148 176 104 198 78 250"/><path d="M196 208C150 216 112 240 92 292"/><path d="M196 246C158 254 126 276 112 322"/>
  <path d="M204 96c46 2 90 18 116 52"/><path d="M204 132c50 4 96 24 122 68"/><path d="M204 170c48 6 92 28 118 80"/><path d="M204 208c46 8 84 32 104 84"/><path d="M204 246c38 8 70 30 84 76"/>
 </g>
 <path d="M60 372c40-22 90-30 140-30s100 8 140 30v48H60z" fill="#35444f" opacity=".7"/>
 <ellipse class="blob" cx="268" cy="296" rx="44" ry="38" fill="url(#hb)"/>
 <rect class="box" x="226" y="262" width="84" height="70" rx="4" fill="none" stroke="#ffd24a" stroke-width="2.5"/>
 <g class="tag"><rect x="226" y="240" width="22" height="22" rx="4" fill="#ffd24a"/><text x="232" y="257" font-size="15" font-weight="800" fill="#14222e" font-family="sans-serif">A</text></g>
 <rect class="scan" x="0" y="-60" width="400" height="60" fill="url(#sc)"/>
</g></svg>`;

function demo() {
  const rows = [['Pneumonia', 94, '#f5a524', 1.2], ['Consolidation', 91, '#f5a524', 1.35], ['Pleural effusion', 9, '#3bb5a9', 1.5], ['Cardiomegaly', 6, '#3bb5a9', 1.65], ['COVID-19 pattern', 5, '#3bb5a9', 1.8]];
  const wrap = h('div', { class: 'demo' });
  const build = () => {
    wrap.replaceChildren();
    const art = h('div'); art.innerHTML = XRAY;
    wrap.append(h('div', { class: 'demo-grid' }, art,
      h('div', { class: 'rows' },
        h('div', { class: 'tiny', style: { color: '#7f97a7' } }, 'AI confidence for every condition'),
        rows.map(([n, v, c, d]) => h('div', { class: 'r' }, h('div', null, h('span', null, n), h('b', null, v + '%')), h('i', { style: { '--w': v + '%', '--c': c, '--d': (d + 2.4) + 's' } }))),
        h('div', { class: 'agree' }, h('span', { class: 'on' }, 'Agree'), h('span', null, 'Disagree'), h('span', null, 'Edit')),
        h('div', { class: 'tiny', style: { color: '#7f97a7', marginTop: '2px' } }, 'Only what the doctor approves reaches the report.'))),
      h('button', { class: 'replay', onclick: build }, 'Replay'));
  };
  build();
  return wrap;
}

const ROLE = (href, color, ic, title, text) => h('a', { class: 'role-card', href, style: { '--rc': color } },
  h('span', { class: 'ico' }, icon(ic, 22)), h('span', null, h('b', null, title), h('span', null, text)), h('span', { class: 'go' }, icon('arrow', 18)));

export async function landing() {
  return h('div', { class: 'land' },
    h('header', { class: 'land-nav' }, h('a', { class: 'brand', href: '#/', style: { color: 'var(--ink)' } }, logoMark(32), 'MediSynapse'),
      h('a', { class: 'btn sec sm', href: '#/login/doctor' }, 'Doctor sign in')),
    h('section', { class: 'hero' },
      h('div', null,
        h('h1', null, 'A second reader for every chest X-ray.'),
        h('p', { class: 'lede' }, 'The AI drafts the findings and marks them on the film. Your doctor agrees, disagrees or edits each one. Only what they approve is signed into your report.'),
        h('div', { class: 'roles' },
          ROLE('#/login/patient', 'var(--patient)', 'user', 'I am a patient', 'Keep your details, upload an X-ray, download your signed report.'),
          ROLE('#/login/doctor', 'var(--doctor)', 'stetho', 'I am a doctor', 'Review findings on a zoomable film, then sign the report.'),
          ROLE('#/login/admin', 'var(--admin)', 'shield', 'I am an administrator', 'Approve doctors and manage accounts.'))),
      demo()),
    h('section', { class: 'how' },
      [['xray', 'Every condition gets a score', 'Not just the top guess. You see the confidence for each condition, and a COVID-19 pattern is separated from bacterial and viral pneumonia.'],
       ['check', 'A doctor decides', 'Agree, disagree or edit each finding. A finding the doctor rejects never appears in the final report.'],
       ['link', 'Sources you can open', 'Each approved finding links to the guideline or paper behind it, straight to the article.']]
        .map(([ic, t, p]) => h('div', { class: 'card' }, h('span', { style: { color: 'var(--accent)' } }, icon(ic, 26)), h('h3', null, t), h('p', null, p)))));
}
