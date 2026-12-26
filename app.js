import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const V = '20261226f';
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
try { widths = JSON.parse(localStorage.getItem('dw-widths') || '{}'); } catch (e) {}
const saveWidths = () => { try { localStorage.setItem('dw-widths', JSON.stringify(widths)); } catch (e) {} };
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
  est = { lb: Math.round(kg * 2.20462), inch: Math.round(waist / 2.54 * 10) / 10 };
  $('st-w').textContent = `${est.lb} lb`;
  $('st-waist').textContent = `${Math.round(est.inch)} in`;
}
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
$('body-reset').addEventListener('click', () => { widths = {}; saveWidths(); renderSliders(); applyWidths(); queueSheetSave(); });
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
      scene.add(morphBody); renderSliders(); applyWidths(); if (sheetKey && !sheet) sheetConnect(sheetKey); else if (sheet) sheetLoad();
      $('loading').hidden = true;
    } catch (e) { $('loading').textContent = 'Could not load the adjustable body.'; return; }
  }
  if (morphBody) morphBody.visible = isBody;
}

/* ---------- Google Sheet sync ---------- */
// The sheet's web app address is in data/wardrobe.json (sheetUrl). The passphrase is typed once per browser.
let sheet = null, sheetTimer = null, sheetKey = null;
try { sheetKey = localStorage.getItem('dw-sheet-key'); localStorage.removeItem('dw-sheet'); } catch (e) {}
const URL_OK = (u) => /^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(u || '');
const clock = (d) => d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
function sheetUI(msg) {
  $('sheet-form').hidden = !!sheet; $('sheet-on').hidden = !sheet;
  $('sheet-status').textContent = msg || (sheet ? 'Connected. Changes save to your Google Sheet automatically.' : 'Type your passphrase once to save changes to your Google Sheet automatically.');
}
async function sheetGet(url, key) {
  const r = await fetch(`${url}?key=${encodeURIComponent(key)}&profile=default`);
  const j = await r.json(); if (!j.ok) throw new Error(j.error || 'error'); return j;
}
const sheetErr = (e) => (e.message === 'wrong passphrase' ? 'The sheet said that passphrase is wrong.' : 'Could not reach the sheet. Your settings are still kept in this browser.');
async function sheetLoad() {
  if (!sheet) return;
  sheetUI('Loading your settings from the sheet…');
  try {
    const j = await sheetGet(sheet.url, sheet.key);
    if (j.widths) {
      widths = {}; for (const [k, v] of Object.entries(j.widths)) if (v) widths[k] = v;
      saveWidths(); if (morphInfo) { renderSliders(); applyWidths(); }
      sheetUI(`Connected. Loaded your settings saved at ${clock(new Date(j.saved_at))}; changes save automatically.`);
    } else sheetUI();
  } catch (e) { sheetUI(sheetErr(e)); }
}
async function sheetSave() {
  if (!sheet) return;
  sheetUI('Saving…');
  try {
    const r = await fetch(sheet.url, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify({ key: sheet.key, profile: 'default', widths, est_weight_lb: est.lb, est_waist_in: est.inch }) });
    const j = await r.json(); if (!j.ok) throw new Error(j.error || 'error');
    sheetUI(`Saved to your sheet at ${clock(new Date())}.`);
  } catch (e) { sheetUI(sheetErr(e)); }
}
function queueSheetSave() { if (!sheet) return; clearTimeout(sheetTimer); sheetUI('Changes not saved yet…'); sheetTimer = setTimeout(sheetSave, 2500); }
async function sheetConnect(key, fromForm) {
  const url = data && data.sheetUrl;
  if (!URL_OK(url)) { sheetUI('The sheet address is missing from the page.'); return; }
  sheetUI('Connecting to your sheet…');
  try { await sheetGet(url, key); } catch (e) {
    if (e.message === 'wrong passphrase') { sheetKey = null; try { localStorage.removeItem('dw-sheet-key'); } catch (x) {} }
    sheetUI(sheetErr(e)); return;
  }
  sheet = { url, key }; sheetKey = key;
  try { localStorage.setItem('dw-sheet-key', key); } catch (x) {}
  if (fromForm) $('sheet-key').value = '';
  await sheetLoad();
}
$('sheet-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const key = $('sheet-key').value;
  if (key.length < 6) { sheetUI('Use a passphrase of at least 6 characters.'); return; }
  sheetConnect(key, true);
});
$('sheet-save').addEventListener('click', () => { clearTimeout(sheetTimer); sheetSave(); });
$('sheet-load').addEventListener('click', () => sheetLoad());
$('sheet-off').addEventListener('click', () => { sheet = null; sheetKey = null; try { localStorage.removeItem('dw-sheet-key'); } catch (e) {} sheetUI(); });
sheetUI();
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
