import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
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
  if (!cache[url]) cache[url] = new Promise((res, rej) => loader.load(url, (g) => {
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
    if (state[slot] === id) { worn[slot] = m; scene.add(m); }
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
$('showbody').addEventListener('change', (e) => { if (body) body.visible = e.target.checked; });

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
  data = await (await fetch('data/wardrobe.json')).json();
  if (!state.top && !state.bottom) { state.top = 'tee-purple'; state.bottom = 'jeans'; }
  for (const s of ['top', 'bottom']) { const it = data.items.find((x) => x.id === state[s]); if (!it || !it.model) state[s] = null; }
  renderGrid(); renderPicks();
  try { body = await load(data.body); scene.add(body); $('loading').hidden = true; }
  catch (e) { $('loading').textContent = 'Could not load the 3D body.'; }
  wear('bottom'); wear('top');
})();
