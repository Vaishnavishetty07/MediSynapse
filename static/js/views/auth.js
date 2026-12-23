import { h, icon, logoMark, toast, withBusy } from '../ui.js';
import * as api from '../api.js';

const COPY = {
  patient: { title: 'Your chest X-ray, reviewed by a doctor.', sub: 'Patient sign in', lead: 'See your signed reports and keep your details up to date.', pts: ['Keep your medical details in one place', 'Upload an X-ray and follow its review', 'Download your signed report as a PDF'], ic: 'user' },
  doctor: { title: 'Review every AI finding before it reaches a report.', sub: 'Doctor sign in', lead: 'Open patient records, read the film and sign the report.', pts: ['Agree, disagree or edit each finding', 'Zoom, pan and tune the heatmap', 'Only approved findings are signed'], ic: 'stetho' },
  admin: { title: 'Run the platform without seeing the scans.', sub: 'Administrator sign in', lead: 'Approve doctors, manage accounts and read the audit log.', pts: ['Approve doctor registrations', 'Enable, disable and reset accounts', 'A full audit trail'], ic: 'shield' },
};

function art(role, heading) {
  const c = COPY[role];
  return h('div', { class: 'auth-art' },
    h('a', { class: 'brand', href: '#/' }, logoMark(30), 'MediSynapse'),
    h('h1', null, heading || c.title), h('p', null, c.lead),
    h('ul', null, c.pts.map(t => h('li', null, icon('check', 18), t))));
}
function field(label, props, hint) {
  const { tag, options, ...rest } = props;
  const input = tag === 'select' ? h('select', rest, options.map(([v, t]) => h('option', { value: v }, t))) : h('input', rest);
  return { el: h('label', { class: 'field' }, h('span', null, label), input, hint && h('div', { class: 'hint' }, hint)), input };
}
const sel = (list, v) => list.find(x => x[0] === v);

export async function login(role) {
  document.body.dataset.role = role;
  const c = COPY[role];
  const email = field('Email', { type: 'email', autocomplete: 'username', required: true, placeholder: 'name@example.com' });
  const pw = field('Password', { type: 'password', autocomplete: 'current-password', required: true });
  const err = h('div', { class: 'alert err', role: 'alert', hidden: true });
  const btn = h('button', { class: 'btn lg block', type: 'submit' }, 'Sign in');
  const demo = h('div');
  api.get('/api/demo-accounts').then(d => {
    const a = d[role]; if (!a) return;
    demo.append(h('div', { class: 'demo-box' }, h('b', null, 'Demo account'), h('div', { class: 'muted' }, a.email, ' / ', a.password),
      h('button', { type: 'button', onclick: () => { email.input.value = a.email; pw.input.value = a.password; pw.input.focus(); } }, 'Fill in')));
  }).catch(() => {});
  const form = h('form', { novalidate: true, class: 'stack', onsubmit: async e => {
    e.preventDefault(); err.hidden = true;
    if (!email.input.value || !pw.input.value) { err.textContent = 'Enter your email and password.'; err.hidden = false; return; }
    try { await withBusy(btn, async () => { const u = await api.login(role, email.input.value.trim(), pw.input.value); location.hash = '#/' + { patient: 'p', doctor: 'd', admin: 'a' }[u.role]; }); }
    catch (x) { err.textContent = x.message; err.hidden = false; btn.animate([{ transform: 'translateX(-6px)' }, { transform: 'translateX(6px)' }, { transform: 'none' }], { duration: 260 }); }
  } }, err, email.el, pw.el, btn);
  const others = ['patient', 'doctor', 'admin'].filter(r => r !== role);
  return h('div', { class: 'auth' }, art(role),
    h('div', { class: 'auth-form' }, h('div', { class: 'auth-box' },
      h('h2', null, c.sub), h('p', { class: 'sub' }, 'Welcome back. Enter your details to continue.'), form, demo,
      role !== 'admin' ? h('div', { class: 'switch' }, role === 'patient' ? 'New here?' : 'Need access?', h('a', { href: '#/register/' + role }, role === 'patient' ? 'Create a patient account' : 'Request doctor access')) : null,
      h('div', { class: 'switch' }, 'Not a ' + role + '?', others.map(r => h('a', { href: '#/login/' + r }, 'Sign in as ' + r))))));
}

export async function register(role) {
  document.body.dataset.role = role;
  const doctor = role === 'doctor';
  const f = {
    name: field('Full name', { autocomplete: 'name', required: true }), email: field('Email', { type: 'email', autocomplete: 'email', required: true }),
    phone: field('Phone', { type: 'tel', autocomplete: 'tel' }),
    dob: field('Date of birth', { type: 'date', max: new Date().toISOString().slice(0, 10) }),
    sex: field('Sex', { tag: 'select', options: [['', 'Select'], ['F', 'Female'], ['M', 'Male'], ['O', 'Other']] }),
    license_no: field('Medical registration number', { placeholder: 'e.g. MCI-12345' }), specialty: field('Specialty', { placeholder: 'e.g. Radiology' }), hospital: field('Hospital or clinic'),
    password: field('Password', { type: 'password', autocomplete: 'new-password', required: true }, 'At least 8 characters, with a letter and a number.'),
    confirm: field('Confirm password', { type: 'password', autocomplete: 'new-password', required: true }),
  };
  const err = h('div', { class: 'alert err', role: 'alert', hidden: true });
  const btn = h('button', { class: 'btn lg block', type: 'submit' }, doctor ? 'Request access' : 'Create account');
  const box = h('div', { class: 'auth-box' });
  const form = h('form', { novalidate: true, class: 'stack', onsubmit: async e => {
    e.preventDefault(); err.hidden = true;
    const body = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v.input.value]));
    try {
      const r = await withBusy(btn, () => api.post('/api/auth/register/' + role, body));
      box.replaceChildren(h('div', { class: 'alert ok' }, icon('check', 20), r.message), h('div', { style: { marginTop: '18px' } }, h('a', { class: 'btn', href: '#/login/' + role }, 'Go to sign in')));
    } catch (x) { err.textContent = x.message; err.hidden = false; }
  } }, err, f.name.el, f.email.el,
  doctor ? [f.license_no.el, h('div', { class: 'grid2' }, f.specialty.el, f.hospital.el), f.phone.el] : [h('div', { class: 'grid2' }, f.dob.el, f.sex.el), f.phone.el],
  f.password.el, f.confirm.el, btn);
  box.append(h('h2', null, doctor ? 'Request doctor access' : 'Create your account'),
    h('p', { class: 'sub' }, doctor ? 'An administrator checks your registration before you can sign in.' : 'You can add the rest of your medical details after you sign in.'), form,
    h('div', { class: 'switch' }, 'Already registered?', h('a', { href: '#/login/' + role }, 'Sign in')));
  return h('div', { class: 'auth' }, art(role, doctor ? 'Join as a reviewing doctor.' : 'Set up your patient account.'), h('div', { class: 'auth-form' }, box));
}

export async function account(_, { user }) {
  const cur = field('Current password', { type: 'password', autocomplete: 'current-password' });
  const nw = field('New password', { type: 'password', autocomplete: 'new-password' }, 'At least 8 characters, with a letter and a number.');
  const err = h('div', { class: 'alert err', hidden: true, role: 'alert' });
  const btn = h('button', { class: 'btn', type: 'submit' }, 'Change password');
  const me = api.session.user;
  const rows = [['Name', me.name], ['Email', me.email], ['Role', me.role], me.license_no && ['Registration no.', me.license_no], me.specialty && ['Specialty', me.specialty], me.hospital && ['Hospital', me.hospital]].filter(Boolean);
  return h('div', { class: 'page' }, h('div', { class: 'page-h' }, h('div', null, h('h1', null, 'Account'), h('p', null, 'Your sign-in details.'))),
    me.demo_password && h('div', { class: 'alert warn', style: { marginBottom: '16px' } }, icon('alert', 18), 'This account still uses the shared demo password. Change it before anyone else can reach this server.'),
    h('div', { class: 'grid2', style: { alignItems: 'start' } },
      h('div', { class: 'card' }, h('h3', null, 'Details'), h('dl', { class: 'kv' }, rows.map(([k, v]) => h('div', null, h('dt', null, k), h('dd', { style: { textTransform: k === 'Role' ? 'capitalize' : 'none' } }, v))))),
      h('form', { class: 'card stack', onsubmit: async e => {
        e.preventDefault(); err.hidden = true;
        try { await withBusy(btn, () => api.post('/api/auth/password', { current: cur.input.value, new: nw.input.value })); toast('Password changed'); cur.input.value = nw.input.value = ''; if (me.demo_password) { me.demo_password = false; } }
        catch (x) { err.textContent = x.message; err.hidden = false; }
      } }, h('h3', null, 'Change password'), err, cur.el, nw.el, btn)));
}
