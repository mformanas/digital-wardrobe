import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const V = '20261226i';
const bust = (u) => u + (u.includes('?') ? '&' : '?') + 'v=' + V;
const STATUS = { ready: 'In 3D', draft: 'Draft 3D', soon: '3D coming' };

let data, version = 'ironed';
const state = { top: null, bottom: null };
try { Object.assign(state, JSON.parse(localStorage.getItem('dw-outfit') || '{}')); } catch (e) {}
const save = () => { try { localStorage.setItem('dw-outfit', JSON.stringify(state)); } catch (e) {} };
const img = (id, side) => `assets/catalog/${id}_${side}_${version}.webp`;

/* ---------- 3D viewer ---------- */
const canvas = $('view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true;
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const camera = new THREE.PerspectiveCamera(30, 1, 0.05, 50);
camera.position.set(0, 1.05, 3.9);
const controls = new OrbitControls(camera, canvas);
controls.target.set(0, 0.92, 0); controls.enableDamping = true; controls.minDistance = 1.2; controls.maxDistance = 7;
controls.maxPolarAngle = Math.PI * 0.95; controls.update();
const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(-2, 4, 3); key.castShadow = true;
key.shadow.mapSize.set(2048, 2048); key.shadow.camera.left = -1; key.shadow.camera.right = 1; key.shadow.camera.top = 2; key.shadow.camera.bottom = -0.2;
scene.add(key, new THREE.HemisphereLight(0xffffff, 0x8a8170, 0.6));
const floor = new THREE.Mesh(new THREE.CircleGeometry(1.2, 64), new THREE.ShadowMaterial({ opacity: 0.18 }));
floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

const loader = new GLTFLoader();
const cache = {};
let body = null;
const worn = { top: null, bottom: null };
function load(url) {
  if (!cache[url]) cache[url] = new Promise((res, rej) => loader.load(bust(url), (g) => {
    g.scene.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; if (o.material) o.material.side = THREE.DoubleSide; } });
    res(g.scene);
  }, (e) => { if (e.total) $('loading').textContent = `Loading… ${Math.round(e.loaded / e.total * 100)}%`; }, rej));
  return cache[url];
}
function resize() {
  const r = canvas.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false); camera.aspect = r.width / r.height; camera.updateProjectionMatrix();
}
const ro = new ResizeObserver(resize); ro.observe(canvas);
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });

async function wear(slot) {
  const id = state[slot];
  if (worn[slot]) { scene.remove(worn[slot]); worn[slot] = null; }
  const it = data.items.find((x) => x.id === id);
  if (!it || !it.model) return;
  $('loading').hidden = false; $('loading').textContent = `Loading ${it.name}…`;
  try {
    const m = await load(it.model);
    if (state[slot] === id) { worn[slot] = m; m.visible = mode !== 'body'; scene.add(m); }
  } catch (e) { $('loading').textContent = 'Could not load this 3D garment.'; return; }
  $('loading').hidden = true;
  updateNote();
}
function updateNote() {
  const drafts = ['top', 'bottom'].map((s) => data.items.find((x) => x.id === state[s])).filter((x) => x && x.status3d === 'draft');
  $('fitnote').textContent = drafts.length ? `${drafts.map((d) => d.name).join(', ')}: first draft, the drape is still being fixed.` : '';
}
const VIEWS = { front: [0, 1.05, 3.9], side: [3.9, 1.05, 0], back: [0, 1.05, -3.9] };
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => {
  camera.position.set(...VIEWS[b.dataset.view]); controls.target.set(0, 0.92, 0); controls.update();
}));
$('showbody').addEventListener('change', (e) => { if (body) body.visible = e.target.checked && mode !== 'body'; });


/* ---------- body sliders ---------- */
let morphBody = null, morphMesh = null, morphInfo = null, mode = 'try';
let widths = {}, est = {};
const BODY0 = { sex: 'male', height_in: 68, weight_lb: 170 };
let body0 = { ...BODY0 };
try { body0 = { ...BODY0, ...JSON.parse(localStorage.getItem('dw-body') || '{}') }; } catch (e) {}
const saveBody = () => { try { localStorage.setItem('dw-body', JSON.stringify(body0)); } catch (e) {} };
try { widths = JSON.parse(localStorage.getItem('dw-widths') || '{}'); } catch (e) {}
const saveWidths = () => { try { localStorage.setItem('dw-widths', JSON.stringify(widths)); } catch (e) {} };
const ftin = (inch) => { const f = Math.floor(inch / 12), i = Math.round((inch - f * 12) * 2) / 2; return `${f}'${i}"`; };
function globalInfluences() {
  const g = morphInfo.global_targets || {};
  const dh = body0.height_in * 2.54 - morphInfo.base.height_cm;
  const dm = body0.weight_lb / 2.20462 - morphInfo.base.mass_kg;
  const out = {};
  if (g.height_taller) { out.height_taller = Math.max(dh, 0) / g.height_taller.height_cm; out.height_shorter = Math.max(-dh, 0) / -g.height_shorter.height_cm; }
  if (g.weight_heavier) { out.weight_heavier = Math.max(dm, 0) / g.weight_heavier.mass_kg; out.weight_lighter = Math.max(-dm, 0) / -g.weight_lighter.mass_kg; }
  if (g.female) out.female = body0.sex === 'female' ? 1 : 0;
  return out;
}
function waistWithout() {   // estimated waist (cm) from everything except the waist part slider
  let w = morphInfo.base.waist_cm;
  const gi = globalInfluences(), g = morphInfo.global_targets || {};
  for (const [k, v] of Object.entries(gi)) w += v * g[k].waist_cm;
  for (const p of morphInfo.parts) if (p.id !== 'waist') { const v = (widths[p.id] || 0) / 100; w += Math.max(v, 0) * p.wider.waist_cm + Math.max(-v, 0) * p.narrower.waist_cm; }
  return w;
}
function applyWidths() {
  if (!morphMesh || !morphInfo) return;
  const dict = morphMesh.morphTargetDictionary, inf = morphMesh.morphTargetInfluences;
  let kg = morphInfo.base.mass_kg, waist = morphInfo.base.waist_cm;
  for (const p of morphInfo.parts) {
    const v = (widths[p.id] || 0) / 100;
    const w = Math.max(v, 0), n = Math.max(-v, 0);
    inf[dict[`${p.id}_wider`]] = w; inf[dict[`${p.id}_narrower`]] = n;
    kg += w * p.wider.mass_kg + n * p.narrower.mass_kg;
    waist += w * p.wider.waist_cm + n * p.narrower.waist_cm;
  }
  const gi = globalInfluences(), g = morphInfo.global_targets || {};
  for (const [k, v] of Object.entries(gi)) { if (dict[k] !== undefined) inf[dict[k]] = v; kg += v * g[k].mass_kg; waist += v * g[k].waist_cm; }
  est = { lb: Math.round(kg * 2.20462), inch: Math.round(waist / 2.54 * 10) / 10 };
  $('st-h').textContent = ftin(body0.height_in);
  $('st-w').textContent = `${est.lb} lb`;
  $('st-waist').textContent = `${Math.round(est.inch)} in`;
  renderBasics();
}
function renderBasics() {
  $('bs-height').value = body0.height_in; $('bo-height').textContent = ftin(body0.height_in);
  $('bs-weight').value = body0.weight_lb; $('bo-weight').textContent = `${body0.weight_lb} lb`;
  const wp = morphInfo.parts.find((p) => p.id === 'waist'), base = waistWithout();
  $('bs-waist').min = Math.ceil((base + wp.narrower.waist_cm) / 2.54 * 2) / 2;
  $('bs-waist').max = Math.floor((base + wp.wider.waist_cm) / 2.54 * 2) / 2;
  if (document.activeElement !== $('bs-waist')) $('bs-waist').value = Math.round(est.inch * 2) / 2;
  $('bo-waist').textContent = `${Math.round(est.inch * 2) / 2} in`;
  document.querySelector('[data-basic="height"]').disabled = body0.height_in === BODY0.height_in;
  document.querySelector('[data-basic="weight"]').disabled = body0.weight_lb === BODY0.weight_lb;
  document.querySelector('[data-basic="waist"]').disabled = !widths.waist;
  const fem = body0.sex === 'female';
  $('sex-male').classList.toggle('on', !fem); $('sex-female').classList.toggle('on', fem);
  $('sex-male').setAttribute('aria-pressed', String(!fem)); $('sex-female').setAttribute('aria-pressed', String(fem));
}
function bodyChanged() { saveBody(); saveWidths(); applyWidths(); queueSheetSave(); }
$('bs-height').addEventListener('input', (e) => { body0.height_in = +e.target.value; bodyChanged(); });
$('bs-weight').addEventListener('input', (e) => { body0.weight_lb = +e.target.value; bodyChanged(); });
$('bs-waist').addEventListener('input', (e) => {
  if (!morphInfo) return;
  const need = +e.target.value * 2.54 - waistWithout();
  const wp = morphInfo.parts.find((p) => p.id === 'waist');
  const v = need >= 0 ? need / wp.wider.waist_cm : need / wp.narrower.waist_cm * -1;
  widths.waist = Math.max(-100, Math.min(100, Math.round(v * 100)));
  if (!widths.waist) delete widths.waist;
  const sl = $('sl-waist'); if (sl) { sl.value = widths.waist || 0; $('out-waist').textContent = fmt(widths.waist || 0); document.querySelector('[data-reset="waist"]').disabled = !widths.waist; }
  bodyChanged();
});
document.querySelector('.basics').addEventListener('click', (e) => {
  const b = e.target.closest('[data-basic]'); if (!b) return;
  if (b.dataset.basic === 'height') body0.height_in = BODY0.height_in;
  if (b.dataset.basic === 'weight') body0.weight_lb = BODY0.weight_lb;
  if (b.dataset.basic === 'waist') { delete widths.waist; renderSliders(); }
  bodyChanged();
});
$('sex-male').addEventListener('click', () => { body0.sex = 'male'; bodyChanged(); });
$('sex-female').addEventListener('click', () => { body0.sex = 'female'; bodyChanged(); });
function renderSliders() {
  $('sliders').innerHTML = morphInfo.parts.map((p) => `<div class="sl">
    <label for="sl-${esc(p.id)}">${esc(p.label)}</label>
    <input type="range" id="sl-${esc(p.id)}" data-part="${esc(p.id)}" min="-100" max="100" step="1" value="${widths[p.id] || 0}" aria-describedby="out-${esc(p.id)}">
    <output id="out-${esc(p.id)}">${fmt(widths[p.id] || 0)}</output>
    <button class="rs" data-reset="${esc(p.id)}" aria-label="Reset ${esc(p.label)}" title="Reset ${esc(p.label)}" ${widths[p.id] ? '' : 'disabled'}>↺</button></div>`).join('');
}
const fmt = (v) => (v > 0 ? `+${v}%` : v < 0 ? `${v}%` : '0');
$('sliders').addEventListener('input', (e) => {
  const t = e.target.closest('input[data-part]'); if (!t) return;
  widths[t.dataset.part] = +t.value; $(`out-${t.dataset.part}`).textContent = fmt(+t.value);
  const rb = document.querySelector(`[data-reset="${t.dataset.part}"]`); if (rb) rb.disabled = !+t.value;
  applyWidths(); saveWidths(); queueSheetSave();
});
$('sliders').addEventListener('click', (e) => {
  const b = e.target.closest('[data-reset]'); if (!b) return;
  const t = $(`sl-${b.dataset.reset}`); t.value = 0; t.dispatchEvent(new Event('input', { bubbles: true }));
});
$('sliders').addEventListener('dblclick', (e) => {
  const t = e.target.closest('input[data-part]'); if (!t) return;
  t.value = 0; t.dispatchEvent(new Event('input', { bubbles: true }));
});
$('body-reset').addEventListener('click', () => { widths = {}; body0 = { ...BODY0 }; saveBody(); saveWidths(); renderSliders(); applyWidths(); queueSheetSave(); });
async function setMode(m) {
  mode = m; try { localStorage.setItem('dw-mode', m); } catch (e) {}
  const isBody = m === 'body';
  $('mode-try').classList.toggle('on', !isBody); $('mode-body').classList.toggle('on', isBody);
  $('mode-try').setAttribute('aria-pressed', String(!isBody)); $('mode-body').setAttribute('aria-pressed', String(isBody));
  $('trypanel').hidden = isBody; $('bodypanel').hidden = !isBody;
  for (const s of ['top', 'bottom']) if (worn[s]) worn[s].visible = !isBody;
  if (body) body.visible = !isBody && $('showbody').checked;
  if (isBody && !morphBody) {
    $('loading').hidden = false; $('loading').textContent = 'Loading adjustable body…';
    try {
      [morphBody, morphInfo] = await Promise.all([load(data.bodyMorph), fetch(bust(data.bodyMorphInfo)).then((r) => r.json())]);
      morphBody.traverse((o) => { if (o.isMesh && o.morphTargetDictionary) morphMesh = o; });
      scene.add(morphBody); renderSliders(); applyWidths(); sheetLoad();
      $('loading').hidden = true;
    } catch (e) { $('loading').textContent = 'Could not load the adjustable body.'; return; }
  }
  if (morphBody) morphBody.visible = isBody;
}

/* ---------- Google Sheet sync ---------- */
// The sheet's web app address is in data/wardrobe.json (sheetUrl); the page loads and saves on its own.
let sheetTimer = null, sheetReady = false;
try { localStorage.removeItem('dw-sheet'); localStorage.removeItem('dw-sheet-key'); } catch (e) {}
const URL_OK = (u) => /^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(u || '');
const sheetUrl = () => (data && URL_OK(data.sheetUrl) ? data.sheetUrl : null);
const clock = (d) => d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const sheetMsg = (m) => { $('sheet-status').textContent = m; };
async function sheetLoad() {
  const url = sheetUrl(); if (!url) { sheetMsg('Settings are kept in this browser only.'); return; }
  sheetMsg('Loading your settings from the sheet…');
  try {
    const j = await (await fetch(`${url}?profile=default`)).json();
    if (!j.ok) throw new Error(j.error || 'error');
    sheetReady = true;
    if (j.widths) {
      widths = {}; for (const [k, v] of Object.entries(j.widths)) if (v) widths[k] = v;
      if (j.body) body0 = { ...BODY0, ...Object.fromEntries(Object.entries(j.body).filter(([, v]) => v !== '' && v != null)) };
      saveBody(); saveWidths(); if (morphInfo) { renderSliders(); applyWidths(); }
      sheetMsg(`Loaded from your Google Sheet (saved ${clock(new Date(j.saved_at))}). Changes save automatically.`);
    } else sheetMsg('Connected to your Google Sheet. Changes save automatically.');
  } catch (e) { sheetMsg('Could not reach your Google Sheet. If its script still needs your OK in Google, allow it, then reload. Settings are kept in this browser for now.'); }
}
async function sheetSave() {
  const url = sheetUrl(); if (!url) return;
  sheetMsg('Saving…');
  try {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify({ profile: 'default', widths, body_type: body0.sex, height_in: body0.height_in, weight_lb: body0.weight_lb, est_weight_lb: est.lb, est_waist_in: est.inch }) });
    const j = await r.json(); if (!j.ok) throw new Error(j.error || 'error');
    sheetMsg(`Saved to your Google Sheet at ${clock(new Date())}.`);
  } catch (e) { sheetMsg('Could not save to your Google Sheet. If its script still needs your OK in Google, allow it, then reload. Settings are kept in this browser for now.'); }
}
function queueSheetSave() { if (!sheetUrl()) return; clearTimeout(sheetTimer); sheetMsg('Saving shortly…'); sheetTimer = setTimeout(sheetSave, 2000); }
$('sheet-save').addEventListener('click', () => { clearTimeout(sheetTimer); sheetSave(); });
$('sheet-load').addEventListener('click', () => sheetLoad());
$('mode-try').addEventListener('click', () => setMode('try'));
$('mode-body').addEventListener('click', () => setMode('body'));

/* ---------- pickers + catalog ---------- */
function picks(slot, el) {
  const items = data.items.filter((x) => x.slot === slot);
  el.innerHTML = `<button class="pick ${state[slot] ? '' : 'on'}" data-id="" data-slot="${slot}"><span>None</span></button>` +
    items.map((x) => `<button class="pick ${state[slot] === x.id ? 'on' : ''}" data-id="${esc(x.id)}" data-slot="${slot}" ${x.model ? '' : 'disabled'}>
      ${x.status3d !== 'ready' ? `<i class="tag">${esc(STATUS[x.status3d])}</i>` : ''}
      <img src="${esc(img(x.id, 'front'))}" alt=""><span>${esc(x.name)}</span></button>`).join('');
}
function renderPicks() { picks('top', $('tops')); picks('bottom', $('bottoms')); }
document.addEventListener('click', (e) => {
  const p = e.target.closest('.pick'); if (!p || p.disabled) return;
  state[p.dataset.slot] = p.dataset.id || null; save(); renderPicks(); wear(p.dataset.slot);
});
function renderGrid() {
  $('grid').innerHTML = data.items.map((x) => `<button class="card" data-card="${esc(x.id)}">
    <div class="ph"><img class="f" src="${esc(img(x.id, 'front'))}" alt="${esc(x.name)}, front" loading="lazy"><img class="b" src="${esc(img(x.id, 'back'))}" alt="${esc(x.name)}, back" loading="lazy"></div>
    <div class="meta"><b>${esc(x.name)}</b><small><i class="dot" style="background:${esc(x.swatch)}"></i>${esc(x.color)}</small><small>${esc(x.type)} · ${esc(STATUS[x.status3d])}</small></div></button>`).join('');
}
function setVersion(v) {
  version = v; $('v-ironed').classList.toggle('on', v === 'ironed'); $('v-photo').classList.toggle('on', v === 'photo');
  renderGrid(); renderPicks();
}
$('v-ironed').addEventListener('click', () => setVersion('ironed'));
$('v-photo').addEventListener('click', () => setVersion('photo'));
let current = null;
$('grid').addEventListener('click', (e) => {
  const c = e.target.closest('[data-card]'); if (!c) return;
  const x = data.items.find((i) => i.id === c.dataset.card); current = x;
  $('m-front').src = img(x.id, 'front'); $('m-back').src = img(x.id, 'back');
  $('m-name').textContent = x.name;
  const rows = [['Type', x.type], ['Colour', x.color], ['Brand', x.brand], ['Material (est.)', x.material], ['Details', x.details], ['3D', STATUS[x.status3d]]];
  $('m-dl').innerHTML = rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
  $('m-try').hidden = !x.model; $('modal').hidden = false; $('m-close').focus();
});
const closeModal = () => { $('modal').hidden = true; };
$('m-close').addEventListener('click', closeModal);
$('modal').addEventListener('click', (e) => { if (e.target.id === 'modal') closeModal(); });
addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });
$('m-try').addEventListener('click', () => {
  if (!current?.model) return; state[current.slot] = current.id; save(); renderPicks(); wear(current.slot); closeModal();
  location.hash = 'fit';
});

/* ---------- boot ---------- */
(async () => {
  data = await (await fetch(bust('data/wardrobe.json'))).json();
  if (!state.top && !state.bottom) { state.top = 'tee-purple'; state.bottom = 'jeans'; }
  for (const s of ['top', 'bottom']) { const it = data.items.find((x) => x.id === state[s]); if (!it || !it.model) state[s] = null; }
  renderGrid(); renderPicks();
  try { body = await load(data.body); scene.add(body); $('loading').hidden = true; let saved = null; try { saved = localStorage.getItem('dw-mode'); } catch (e) {} if (saved === 'body') setMode('body'); }
  catch (e) { $('loading').textContent = 'Could not load the 3D body.'; }
  wear('bottom'); wear('top');
})();
