/* X-ray viewer: zoom, pan, pinch, keyboard, and a heatmap the doctor can tune.
   The image, heat layer and finding boxes sit in one transformed layer, so they always stay registered.
   View state is stored in image coordinates, which lets two viewers be linked even when their sizes differ. */
import { h, icon } from './ui.js';

const MAX_K = 10, MIN_K = 0.6;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

export function createViewer({ src, boxes = [], heat = {}, label = 'Chest X-ray', onView, compact = false } = {}) {
  const st = { k: 1, cx: .5, cy: .5, heatId: null, thresh: .45, opacity: .75, contour: true, bright: 1, contrast: 1, invert: false, boxes: true, pal: 'heat' };
  let W = 1024, H = 1024, vw = 1, vh = 1, silent = false;
  const pointers = new Map(); let lastPinch = 0;

  const img = h('img', { alt: label, draggable: false, crossOrigin: 'anonymous' });
  const canvas = h('canvas', { width: 512, height: 512, 'aria-hidden': 'true' });
  canvas.style.opacity = 0;
  const boxLayer = h('div', { class: 'boxes' });
  const layer = h('div', { class: 'vw-layer' }, img, canvas, boxLayer);
  const view = h('div', { class: 'vw-view', tabIndex: 0, role: 'application', 'aria-label': label + '. Plus and minus keys zoom, arrow keys move, zero resets.' }, layer);
  const hud = h('div', { class: 'vw-hud' }, 'Scroll to zoom. Drag to pan. Double-click to magnify.');
  view.append(hud);
  const zoomTxt = h('span', { class: 'vw-zoom', 'aria-live': 'off' }, '100%');

  const btn = (ic, text, fn, extra = {}) => h('button', { class: 'vb', type: 'button', title: text, 'aria-label': text, onclick: fn, ...extra }, icon(ic, 17), compact ? null : (extra.txt || null));
  const bInv = h('button', { class: 'vb', type: 'button', 'aria-pressed': 'false', title: 'Invert the image', onclick: () => { st.invert = !st.invert; bInv.setAttribute('aria-pressed', st.invert); paint(); } }, icon('sun', 17), 'Invert');
  const bBox = h('button', { class: 'vb', type: 'button', 'aria-pressed': 'true', title: 'Show or hide the finding boxes', onclick: () => { st.boxes = !st.boxes; bBox.setAttribute('aria-pressed', st.boxes); boxLayer.style.display = st.boxes ? '' : 'none'; } }, icon('fit', 17), 'Boxes');
  const bHeat = h('button', { class: 'vb', type: 'button', 'aria-pressed': 'false', title: 'Show or hide the heatmap for the selected finding', onclick: () => setHeat(canvas.style.opacity === '0' ? (st.heatId || Object.keys(heat)[0] || null) : null) }, icon('pulse', 17), 'Heatmap');
  const bar = h('div', { class: 'vw-bar' },
    btn('zoomout', 'Zoom out', () => zoomBy(1 / 1.4)), zoomTxt, btn('zoomin', 'Zoom in', () => zoomBy(1.4)),
    h('button', { class: 'vb', type: 'button', onclick: () => setView({ k: 1, cx: .5, cy: .5 }), title: 'Fit the whole image' }, icon('fit', 17), 'Fit'),
    h('button', { class: 'vb', type: 'button', onclick: () => actual(), title: 'One image pixel per screen pixel' }, '1:1'),
    compact ? null : [h('span', { class: 'sp' }), bBox, bHeat, bInv]);

  const range = (lbl, min, max, step, val, fn) => {
    const i = h('input', { type: 'range', min, max, step, value: val, 'aria-label': lbl, oninput: e => fn(+e.target.value) });
    return h('label', null, lbl, i);
  };
  const palSel = h('select', { class: 'vb', 'aria-label': 'Heatmap colours', style: { background: '#16232d', color: '#c9dbe6' }, onchange: e => { st.pal = e.target.value; paintHeat(); } },
    h('option', { value: 'heat' }, 'Amber to red'), h('option', { value: 'cool' }, 'Cyan to violet'), h('option', { value: 'mono' }, 'White'));
  const ctl = h('div', { class: 'vw-ctl' },
    range('Threshold', 10, 90, 1, st.thresh * 100, v => { st.thresh = v / 100; paintHeat(); }),
    range('Opacity', 10, 100, 1, st.opacity * 100, v => { st.opacity = v / 100; paintHeat(); }),
    h('label', null, h('input', { type: 'checkbox', checked: true, onchange: e => { st.contour = e.target.checked; paintHeat(); } }), 'Outline'), palSel,
    range('Brightness', 50, 160, 1, 100, v => { st.bright = v / 100; paint(); }),
    range('Contrast', 60, 220, 1, 100, v => { st.contrast = v / 100; paint(); }),
    h('span', { class: 'legend' }, 'Low', h('i'), 'High model attention'));
  const el = h('div', { class: 'vw' + (compact ? ' compact' : '') }, bar, view, compact ? null : ctl);

  /* ----- geometry ----- */
  function fit() { return Math.min(vw / W, vh / H); }
  function paint() {
    const s = fit() * st.k;
    const tx = vw / 2 - st.cx * W * s, ty = vh / 2 - st.cy * H * s;
    layer.style.width = W + 'px'; layer.style.height = H + 'px';
    layer.style.transform = `translate(${tx}px, ${ty}px) scale(${s})`;
    img.style.filter = `brightness(${st.bright}) contrast(${st.contrast})${st.invert ? ' invert(1)' : ''}`;
    zoomTxt.textContent = Math.round(st.k * 100) + '%';
    boxLayer.querySelectorAll('.bx b').forEach(b => { b.style.transform = `scale(${Math.min(2.2, 1 / s)})`; });
  }
  function emit() { if (!silent) onView?.({ k: st.k, cx: st.cx, cy: st.cy }); }
  function setView(v, quiet) {
    if (v.k != null) st.k = clamp(v.k, MIN_K, MAX_K);
    if (v.cx != null) st.cx = clamp(v.cx, 0, 1);
    if (v.cy != null) st.cy = clamp(v.cy, 0, 1);
    paint(); if (!quiet) emit();
  }
  function zoomAt(factor, px, py) {          // keep the image point under (px, py) fixed
    const s0 = fit() * st.k, k1 = clamp(st.k * factor, MIN_K, MAX_K), s1 = fit() * k1;
    const ix = st.cx + (px - vw / 2) / (W * s0), iy = st.cy + (py - vh / 2) / (H * s0);
    setView({ k: k1, cx: ix - (px - vw / 2) / (W * s1), cy: iy - (py - vh / 2) / (H * s1) });
  }
  const zoomBy = f => zoomAt(f, vw / 2, vh / 2);
  function actual() { setView({ k: 1 / fit() }); }
  function measure() { const r = view.getBoundingClientRect(); vw = r.width || 1; vh = r.height || 1; paint(); }

  /* ----- input ----- */
  view.addEventListener('wheel', e => {
    e.preventDefault(); const r = view.getBoundingClientRect();
    zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0011)), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  view.addEventListener('pointerdown', e => {
    view.setPointerCapture(e.pointerId); pointers.set(e.pointerId, { x: e.clientX, y: e.clientY }); view.classList.add('drag');
    if (pointers.size === 2) lastPinch = dist();
  });
  view.addEventListener('pointermove', e => {
    const p = pointers.get(e.pointerId); if (!p) return;
    const dx = e.clientX - p.x, dy = e.clientY - p.y; p.x = e.clientX; p.y = e.clientY;
    if (pointers.size === 1) { const s = fit() * st.k; setView({ cx: st.cx - dx / (W * s), cy: st.cy - dy / (H * s) }); }
    else if (pointers.size === 2) {
      const d = dist(), r = view.getBoundingClientRect(), [a, b] = [...pointers.values()];
      if (lastPinch) zoomAt(d / lastPinch, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top); lastPinch = d;
    }
  });
  const up = e => { pointers.delete(e.pointerId); if (pointers.size < 2) lastPinch = 0; if (!pointers.size) view.classList.remove('drag'); };
  view.addEventListener('pointerup', up); view.addEventListener('pointercancel', up);
  const dist = () => { const [a, b] = [...pointers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  view.addEventListener('dblclick', e => {
    const r = view.getBoundingClientRect();
    if (st.k > 1.2) setView({ k: 1, cx: .5, cy: .5 }); else zoomAt(2.6, e.clientX - r.left, e.clientY - r.top);
  });
  view.addEventListener('keydown', e => {
    const s = fit() * st.k, step = 60 / (W * s);
    const m = { '+': () => zoomBy(1.4), '=': () => zoomBy(1.4), '-': () => zoomBy(1 / 1.4), '0': () => setView({ k: 1, cx: .5, cy: .5 }),
      ArrowLeft: () => setView({ cx: st.cx - step }), ArrowRight: () => setView({ cx: st.cx + step }), ArrowUp: () => setView({ cy: st.cy - step * W / H }), ArrowDown: () => setView({ cy: st.cy + step * W / H }) }[e.key];
    if (m) { e.preventDefault(); m(); }
  });
  const ro = new ResizeObserver(measure); ro.observe(view);

  /* ----- boxes and heat ----- */
  function setBoxes(list) {
    boxLayer.replaceChildren();
    for (const b of list) {
      if (!b.bbox || !b.bbox.some(Boolean)) continue;
      const [x0, y0, x1, y1] = b.bbox;
      const d = h('div', { class: 'bx', dataset: { id: b.id }, style: { left: x0 * 100 + '%', top: y0 * 100 + '%', width: (x1 - x0) * 100 + '%', height: (y1 - y0) * 100 + '%' } }, h('b', null, b.letter || ''));
      boxLayer.append(d);
    }
    paint();
  }
  function highlight(id) { boxLayer.querySelectorAll('.bx').forEach(b => b.classList.toggle('dim', !!id && b.dataset.id !== id)); }

  const heatImgs = {};
  function loadHeat(id) {
    if (heatImgs[id]) return Promise.resolve(heatImgs[id]);
    return new Promise(res => {
      const im = new Image(); im.onload = () => {
        const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight;
        const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0);
        heatImgs[id] = { w: c.width, h: c.height, d: x.getImageData(0, 0, c.width, c.height).data }; res(heatImgs[id]);
      }; im.src = heat[id];
    });
  }
  const RAMPS = {
    heat: u => [255, Math.round(222 - 190 * u), Math.round(60 - 50 * u)],
    cool: u => [Math.round(60 + 150 * u), Math.round(230 - 170 * u), 255],
    mono: () => [255, 255, 255],
  };
  async function paintHeat() {
    const id = st.heatId;
    bHeat.setAttribute('aria-pressed', String(!!id));
    if (!id || !heat[id]) { canvas.style.opacity = 0; return; }
    const m = await loadHeat(id); if (st.heatId !== id) return;
    canvas.width = m.w; canvas.height = m.h;
    const cx = canvas.getContext('2d'), out = cx.createImageData(m.w, m.h), t = st.thresh, ramp = RAMPS[st.pal];
    const at = (x, y) => m.d[(y * m.w + x) * 4] / 255;
    for (let y = 0; y < m.h; y++) for (let x = 0; x < m.w; x++) {
      const v = at(x, y), o = (y * m.w + x) * 4;
      if (v < t) continue;
      const u = Math.min(1, (v - t) / (1 - t + 1e-6)), [r, g, b] = ramp(u);
      out.data[o] = r; out.data[o + 1] = g; out.data[o + 2] = b; out.data[o + 3] = Math.round(255 * st.opacity * (.3 + .7 * Math.pow(u, .7)));
      if (st.contour && (x === 0 || y === 0 || x === m.w - 1 || y === m.h - 1 || at(x - 1, y) < t || at(x + 1, y) < t || at(x, y - 1) < t || at(x, y + 1) < t)) {
        out.data[o] = 255; out.data[o + 1] = 255; out.data[o + 2] = 255; out.data[o + 3] = 235;
      }
    }
    cx.putImageData(out, 0, 0); canvas.style.opacity = 1;
  }
  function setHeat(id) { st.heatId = id; paintHeat(); }

  img.onload = () => { W = img.naturalWidth || 1024; H = img.naturalHeight || 1024; measure(); emit(); };
  img.src = src;
  setBoxes(boxes);
  requestAnimationFrame(measure);

  return {
    el, setHeat, setBoxes, highlight, setView: v => setView(v, true), getView: () => ({ k: st.k, cx: st.cx, cy: st.cy }),
    hasHeat: id => !!heat[id], destroy: () => ro.disconnect(), measure,
  };
}
