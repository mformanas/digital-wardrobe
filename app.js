import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { WebGPURenderer, PMREMGenerator as GPUPMREMGenerator, MeshStandardNodeMaterial } from 'three/webgpu';
// three-simplecloth by bandinopla (MIT, see vendor/three-simplecloth.LICENSE): cloth on skinned meshes, on the GPU
import { SimpleCloth } from './vendor/three-simplecloth.js';
// three-drape by Serdar Öztürk (Apache-2.0, see vendor/three-drape.LICENSE and NOTICE): the NeDO cloth solver on WebGPU
import { Drape, layerGarments } from './vendor/three-drape.js';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const V = '20261230x';
const bust = (u) => u + (u.includes('?') ? '&' : '?') + 'v=' + V;
const STATUS = { ready: 'In 3D', draft: 'Draft 3D', soon: '3D coming' };

let data, version = 'ironed';
const state = { top: null, bottom: null };
// per garment: size (-2..2 sizes), length (cm), stiffness (-2..2), colour (hex or null)
let gfit = {}; try { gfit = JSON.parse(localStorage.getItem('dw-gfit') || '{}') || {}; } catch (e) {}
const sizeFactor = (n) => n >= 0 ? 1 + 0.05 * n : Math.pow(0.952, -n);   // never reaches zero, however small
const gset = (id) => (gfit[id] ||= { size: 0, len: 0, stiff: 0, colors: [] });
const saveGfit = () => { try { localStorage.setItem('dw-gfit', JSON.stringify(gfit)); } catch (e) {} };
try { Object.assign(state, JSON.parse(localStorage.getItem('dw-outfit') || '{}')); } catch (e) {}
const save = () => { try { localStorage.setItem('dw-outfit', JSON.stringify(state)); } catch (e) {} };
const img = (id, side) => `assets/catalog/${id}_${side}_${version}.webp`;
// Catalog shots: the new hanger renders replace the old flat images; items without one are left out of the catalog for now.
const catImg = (x, side) => (version === 'photo' ? img(x.id, side) : `assets/catalog/${x.id}_${side}_${x.catalog}.webp`);

/* ---------- 3D viewer ---------- */
const canvas = $('view');
const renderer = new WebGPURenderer({ canvas, antialias: true, alpha: true, stencil: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true;
const scene = new THREE.Scene();
const rendererReady = renderer.init().then(() => { scene.environment = new GPUPMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; });
const camera = new THREE.PerspectiveCamera(30, 1, 0.05, 50);
camera.position.set(3.15, 1.15, 3.15);   // 45 degrees to the side by default
const controls = new OrbitControls(camera, canvas);
window.dwView = { camera, get controls() { return controls; } };
controls.target.set(0, 0.84, 0); controls.enableDamping = true; controls.minDistance = 1.2; controls.maxDistance = 7;
controls.maxPolarAngle = Math.PI * 0.95;
// panning: right-drag, or Shift/Ctrl/⌘ + drag, or two fingers on a touch screen, or the arrow keys
controls.enablePan = true; controls.screenSpacePanning = true; controls.panSpeed = 1.0; controls.keyPanSpeed = 25;
controls.listenToKeyEvents(window);
controls.addEventListener('change', () => {   // keep the body in reach: the view can't drift far from it
  const t = controls.target, cx = Math.max(-0.8, Math.min(0.8, t.x)), cy = Math.max(0.0, Math.min(1.9, t.y)), cz = Math.max(-0.8, Math.min(0.8, t.z));
  if (cx !== t.x || cy !== t.y || cz !== t.z) { const d = new THREE.Vector3(cx - t.x, cy - t.y, cz - t.z); t.add(d); camera.position.add(d); }
});
controls.update();
const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(-1.4, 4, 2.2); key.castShadow = true;
// the shadow camera covers the whole platform and everything standing on it, so no shadow is cut off
key.shadow.mapSize.set(2048, 2048); Object.assign(key.shadow.camera, { left: -1.6, right: 1.6, top: 1.6, bottom: -1.6, near: 0.5, far: 10 });
key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02; key.shadow.camera.updateProjectionMatrix();
scene.add(key, new THREE.HemisphereLight(0xffffff, 0x8a8170, 0.6));
// a round platform the body stands on; its top is the floor level (y = 0)
const PLAT_R = 0.62, PLAT_H = 0.05;
const platform = new THREE.Mesh(new THREE.CylinderGeometry(PLAT_R, PLAT_R + 0.015, PLAT_H, 96), new THREE.MeshStandardMaterial({ color: 0xd8d3cb, roughness: 0.8 }));
platform.position.y = -PLAT_H / 2; platform.receiveShadow = true; platform.castShadow = true; scene.add(platform);
const floor = new THREE.Mesh(new THREE.CircleGeometry(2.4, 96), new THREE.ShadowMaterial({ opacity: 0.16 }));
floor.rotation.x = -Math.PI / 2; floor.position.y = -PLAT_H; floor.receiveShadow = true; scene.add(floor);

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
let lastT = performance.now();
const sims = [];   // live cloth on worn garments
const cloths = [];   // garments simulated with three-simplecloth
const drapes = []; let drapeBusy = false;   // garments simulated with NeDO (three-drape)
window.dwSims = sims;
renderer.setAnimationLoop((t) => { const dt = Math.min((t - lastT) / 1000, 0.1) || 0; lastT = t; stepRigs(dt); for (const q of sims) q.step(dt); for (const c of cloths) c.cloth.update(dt); stepDrapes(dt); controls.update(); renderer.render(scene, camera); });

/* ---------- poses ---------- */
// Each body has a rig: bind frames from the scan pose, one local rotation per bone for each pose,
// and (body v2) joint shifts per body-shape slider. Garments use the v1 rig with weights copied from the body.
let poseName = 'relaxed';
try { poseName = localStorage.getItem('dw-pose') || 'relaxed'; } catch (e) {}
const POSES = ['relaxed', 'hands_on_hips'];   // the poses offered; walking is a choice under Relaxed
if (!POSES.includes(poseName)) poseName = 'relaxed';
// Standing holds the chosen pose; walking plays a stride in place built from four key poses (both contacts, both passing poses)
let motion = 'stand', walkPhase = 0;
try { motion = localStorage.getItem('dw-motion') === 'walk' ? 'walk' : 'stand'; } catch (e) {}
if (poseName !== 'relaxed') motion = 'stand';
const WALK_KEYS = ['walking', 'walk_pass_R', 'walking_b', 'walk_pass_L'], WALK_PERIOD = 1.15;
const rigs = {};
const _m = new THREE.Matrix4(), _l = new THREE.Matrix4(), _one = new THREE.Vector3(1, 1, 1);
function getRig(url) {
  if (!rigs[url]) rigs[url] = fetch(bust(url)).then((r) => r.json()).then((r) => {
    const n = r.bones.length, group = new THREE.Group(), bones = [];
    for (let i = 0; i < n; i++) { const b = new THREE.Bone(); b.name = r.bones[i].replace(/[.:]/g, ''); b.matrixAutoUpdate = false; group.add(b); bones.push(b); }
    scene.add(group);
    const q = (name) => (r.poses[name] || r.poses.relaxed).q.map((a) => new THREE.Quaternion(...a));
    const rig = { r, n, group, bones, skeleton: new THREE.Skeleton(bones, bones.map(() => new THREE.Matrix4())),
      rot: r.rot.map((a) => new THREE.Quaternion(...a)), cur: q(motion === 'walk' && r.poses.walking ? 'walking' : poseName), from: null, to: null, t: 1, q, shift: {},
      B: bones.map(() => new THREE.Matrix4()), Bi: bones.map(() => new THREE.Matrix4()), G: bones.map(() => new THREE.Matrix4()) };
    updateRig(rig); return rig;
  });
  return rigs[url];
}
function updateRig(rig) {
  const { r, n, B, Bi, G } = rig, h = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    h.fromArray(r.head[i]);
    for (const [k, w] of Object.entries(rig.shift)) if (w && r.shift && r.shift[k]) { const d = r.shift[k][i]; h.x += d[0] * w; h.y += d[1] * w; h.z += d[2] * w; }
    B[i].compose(h, rig.rot[i], _one); Bi[i].copy(B[i]).invert();
    _l.makeRotationFromQuaternion(rig.cur[i]);
    const p = r.parents[i];
    if (p < 0) G[i].multiplyMatrices(B[i], _l);
    else G[i].multiplyMatrices(G[p], _m.multiplyMatrices(Bi[p], B[i])).multiply(_l);
    rig.bones[i].matrix.copy(G[i]); rig.skeleton.boneInverses[i].copy(Bi[i]);
  }
  rig.group.updateMatrixWorld(true);
}
const _qa = new THREE.Quaternion();
function walkFrame(rig) {
  if (!rig.keys) rig.keys = WALK_KEYS.map((k) => rig.q(k));
  const K = rig.keys, h = walkPhase < 0.5 ? 0 : 2, s = (walkPhase % 0.5) * 2, u = (1 - Math.cos(Math.PI * s)) / 2;
  const a = u < 0.5 ? K[h] : K[h + 1], b = u < 0.5 ? K[h + 1] : K[(h + 2) % 4], t = u < 0.5 ? u * 2 : u * 2 - 1;
  for (let i = 0; i < rig.n; i++) rig.cur[i].slerpQuaternions(a[i], b[i], t);
  rig.group.position.y = 0.0075 * (1 - Math.cos(4 * Math.PI * walkPhase));
  updateRig(rig);
}
function stepRigs(dt) {
  const all = Object.values(rigs).map((p) => p.value).filter(Boolean);
  if (motion === 'walk' && all.length && all.every((rig) => rig.t >= 1 && rig.r.poses.walk_pass_R)) {
    // the walk waits for the cloth: it moves on only between cloth steps, and never more than one step's worth,
    // so on a slow computer the walk slows down instead of the arms leaving the sleeves
    if (!drapeBusy) {
      walkPhase = (walkPhase + Math.min(dt, drapes.length ? 1 / 30 : dt) / WALK_PERIOD) % 1;
      for (const rig of all) walkFrame(rig);
    }
  }
  for (const p of Object.values(rigs)) {
    const rig = p.value; if (!rig || rig.t >= 1) continue;
    rig.t = Math.min(1, rig.t + dt / 0.6); const e = rig.t * rig.t * (3 - 2 * rig.t);
    for (let i = 0; i < rig.n; i++) rig.cur[i].slerpQuaternions(rig.from[i], rig.to[i], e);
    updateRig(rig);
  }
}
// remember resolved rigs so the render loop can step them without awaiting
const _getRig = getRig;
async function rigFor(url) { const rig = await _getRig(url); rigs[url].value = rig; return rig; }
function blendTo(name) {
  for (const p of Object.values(rigs)) { const rig = p.value; if (!rig) continue;
    rig.from = rig.cur.map((q) => q.clone()); rig.to = rig.q(name); rig.t = 0; rig.group.position.y = 0; }
}
function setPose(name) {
  poseName = name; try { localStorage.setItem('dw-pose', name); } catch (e) {}
  setMotion('stand', true);
  blendTo(name);
  renderPoses();
}
function setMotion(m, quiet) {
  if (m === 'walk' && poseName !== 'relaxed') m = 'stand';
  if (m === motion && !quiet) return;
  motion = m; try { localStorage.setItem('dw-motion', m); } catch (e) {}
  if (quiet) return;
  walkPhase = 0;
  blendTo(m === 'walk' ? 'walking' : poseName);
  renderPoses();
}
function renderPoses() {
  const el = $('poses'); const r = Object.values(rigs).map((p) => p.value).find(Boolean); if (!r) return;
  el.innerHTML = POSES.filter((k) => r.r.poses[k]).map((k) => `<button data-pose="${esc(k)}" class="${k === poseName ? 'on' : ''}" aria-pressed="${k === poseName}">${esc(r.r.poses[k].label)}</button>`).join('')
    + (poseName === 'relaxed' ? '<span class="sep" aria-hidden="true"></span>' + [['stand', 'Standing'], ['walk', 'Walking']].map(([k, l]) => `<button data-motion="${k}" class="${motion === k ? 'on' : ''}" aria-pressed="${motion === k}">${l}</button>`).join('') : '');
}
$('poses').addEventListener('click', (e) => {
  const m = e.target.closest('[data-motion]'); if (m) { setMotion(m.dataset.motion); return; }
  const b = e.target.closest('[data-pose]'); if (!b) return; setPose(b.dataset.pose); if (morphInfo) queueSheetSave();
});
// Turn the first mesh under root into a skinned mesh driven by rig, using weights from a small binary file
// (4 bone indices then 4 weights per vertex, one byte each, in the GLB's vertex order).
async function skinModel(root, skinUrl, rigUrl, opt = {}) {
  if (!skinUrl || !rigUrl) return null;
  if (root.userData.skinned) return root.userData.skinned;
  const [rig, buf, fbuf] = await Promise.all([rigFor(rigUrl), fetch(bust(skinUrl)).then((r) => r.arrayBuffer()),
    opt.fitUrl ? fetch(bust(opt.fitUrl)).then((r) => { if (!r.ok) throw new Error('fit file'); return r.arrayBuffer(); }) : null]);
  if (root.userData.skinned) return root.userData.skinned;
  // every mesh of the garment (for example the tee and its collar band); the files hold them one after the other
  const meshes = []; root.traverse((o) => { if (o.isMesh) meshes.push(o); });
  const counts = meshes.map((m) => m.geometry.attributes.position.count), N = counts.reduce((a, c) => a + c, 0);
  const b = new Uint8Array(buf);
  if (b.length !== N * 8) throw new Error('skin size');
  if (fbuf && fbuf.byteLength !== N * 20) throw new Error('fit size');
  const out = []; let off = 0;
  meshes.forEach((mesh, mi) => {
    const g = mesh.geometry, n = counts[mi];
    g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(Uint16Array.from(b.subarray(off * 4, (off + n) * 4)), 4));
    g.setAttribute('skinWeight', new THREE.Float32BufferAttribute(Float32Array.from(b.subarray(N * 4 + off * 4, N * 4 + (off + n) * 4), (x) => x / 255), 4));
    let fitNames = null;
    if (fbuf) fitNames = addFitTargets(g, n, fbuf, opt.v1, N, off);
    const sm = new THREE.SkinnedMesh(g, mesh.material);
    if (fitNames) { sm.morphTargetDictionary = Object.fromEntries(fitNames.map((k, i) => [k, i])); sm.morphTargetInfluences.fill(0); sm.morphTargetInfluences[0] = 1; root.userData.fit = true; }
    sm.name = mesh.name; sm.castShadow = mesh.castShadow; sm.receiveShadow = mesh.receiveShadow; sm.frustumCulled = false;
    sm.position.copy(mesh.position); sm.quaternion.copy(mesh.quaternion); sm.scale.copy(mesh.scale);
    if (!fitNames && mesh.morphTargetDictionary) { sm.morphTargetDictionary = { ...mesh.morphTargetDictionary }; sm.morphTargetInfluences = mesh.morphTargetInfluences.slice(); }
    sm.bind(rig.skeleton, new THREE.Matrix4());
    mesh.parent.add(sm); mesh.parent.remove(mesh); out.push(sm); off += n;
  });
  root.userData.skinned = out[0]; root.userData.skinnedAll = out; renderPoses();
  return out[0];
}


/* ---------- live cloth ---------- */
// A garment with a .sim file is simulated on the page: gravity, stretch and bending, a limit on how far each point may
// swing from where the skinned garment would be, and collisions with the (posed, adjusted) body.
async function attachSim(root, it, v1root) {
  const base = it.model.replace(/\.glb$/, '.sim');
  const meta = await fetch(bust(base + '.json')).then((r) => { if (!r.ok) throw new Error('no sim'); return r.json(); });
  const buf = await fetch(bust(base + '.bin')).then((r) => r.arrayBuffer());
  const TA = { float32: Float32Array, uint16: Uint16Array, uint8: Uint8Array }, A = {};
  for (const [k, [dt, cnt, off]] of Object.entries(meta.arrays)) A[k] = new TA[dt](buf, off, cnt);
  const meshes = []; root.traverse((o) => { if (o.isMesh) meshes.push(o); });
  const counts = meshes.map((m) => m.geometry.attributes.position.count);
  if (counts.join() !== meta.counts.join()) throw new Error('sim mesh mismatch');
  const n = meta.n, rig = await rigFor(data.rigMorph);
  // body-follow offsets (body v1 -> adjustable body) for the simulation points, as for skinned garments
  let v1 = null; v1root.traverse((o) => { if (o.isMesh && !v1) v1 = o; });
  const P1 = v1.geometry.attributes.position, bg = morphMesh.geometry, P2 = bg.attributes.position;
  const names = Object.entries(morphMesh.morphTargetDictionary).sort((x, y) => x[1] - y[1]).map(([k]) => k);
  const Dm = names.map((k) => bg.morphAttributes.position[morphMesh.morphTargetDictionary[k]]);
  const fitBase = new Float32Array(n * 3), fitT = names.map(() => new Float32Array(n * 3));
  for (let i = 0; i < n; i++) for (let k = 0; k < 4; k++) {
    const wt = A.fitW[i * 4 + k] / 255; if (!wt) continue; const ia = A.fitA[i * 4 + k], ib = A.fitB[i * 4 + k];
    fitBase[i * 3] += wt * (P2.getX(ib) - P1.getX(ia)); fitBase[i * 3 + 1] += wt * (P2.getY(ib) - P1.getY(ia)); fitBase[i * 3 + 2] += wt * (P2.getZ(ib) - P1.getZ(ia));
    for (let t = 0; t < Dm.length; t++) { const d = Dm[t], T = fitT[t]; T[i * 3] += wt * d.getX(ib); T[i * 3 + 1] += wt * d.getY(ib); T[i * 3 + 2] += wt * d.getZ(ib); }
  }
  // body points used for collisions
  const U = [...new Set(A.cand)], ui = new Map(U.map((v, j) => [v, j])), nu = U.length;
  const candU = Uint16Array.from(A.cand, (v) => ui.get(v));
  const bSI = bg.attributes.skinIndex, bSW = bg.attributes.skinWeight, bN = bg.attributes.normal;
  const ub = new Float32Array(nu * 3), un = new Float32Array(nu * 3), ubm = new Float32Array(nu * 3);
  const rest = new Float32Array(n * 3), tgt = new Float32Array(n * 3), tgt0 = new Float32Array(n * 3);
  const x = new Float32Array(n * 3), xp = new Float32Array(n * 3), vel = new Float32Array(n * 3);
  const M = new Float32Array(rig.n * 16), nrm = new Float32Array(n * 3), Am = new Float32Array(n * 12);
  let infKey = '';
  function boneMats() { for (let i = 0; i < rig.n; i++) _m.multiplyMatrices(rig.G[i], rig.Bi[i]).toArray(M, i * 16); }
  function lbs(px, py, pz, si, sw, o, out, k, nx) {   // 4-bone blend of point (and optionally a normal) into out[k]
    let X = 0, Y = 0, Z = 0, NX = 0, NY = 0, NZ = 0;
    for (let j = 0; j < 4; j++) {
      const w = sw[o + j]; if (!w) continue; const m = si[o + j] * 16;
      X += w * (M[m] * px + M[m + 4] * py + M[m + 8] * pz + M[m + 12]);
      Y += w * (M[m + 1] * px + M[m + 5] * py + M[m + 9] * pz + M[m + 13]);
      Z += w * (M[m + 2] * px + M[m + 6] * py + M[m + 10] * pz + M[m + 14]);
      if (nx) { NX += w * (M[m] * nx[0] + M[m + 4] * nx[1] + M[m + 8] * nx[2]); NY += w * (M[m + 1] * nx[0] + M[m + 5] * nx[1] + M[m + 9] * nx[2]); NZ += w * (M[m + 2] * nx[0] + M[m + 6] * nx[1] + M[m + 10] * nx[2]); }
    }
    out[k] = X; out[k + 1] = Y; out[k + 2] = Z;
    if (nx) { const l = Math.hypot(NX, NY, NZ) || 1; nx[0] = NX / l; nx[1] = NY / l; nx[2] = NZ / l; }
  }
  const gSW = Float32Array.from(A.skinWeight, (v) => v / 255), bswA = bSW.array, bsiA = bSI.array;
  function targets(out) {
    const inf = morphMesh.morphTargetInfluences, key = inf.join();
    if (key !== infKey) {   // morph offsets only change when a body slider moves
      infKey = key;
      for (let i = 0; i < n * 3; i++) rest[i] = A.pos[i] + fitBase[i];
      for (let t = 0; t < names.length; t++) { const w = inf[t]; if (!w) continue; const T = fitT[t]; for (let i = 0; i < n * 3; i++) rest[i] += w * T[i]; }
      for (let j = 0; j < nu; j++) { const v = U[j]; let X = P2.getX(v), Y = P2.getY(v), Z = P2.getZ(v);
        for (let t = 0; t < Dm.length; t++) { const w = inf[t]; if (w) { X += w * Dm[t].getX(v); Y += w * Dm[t].getY(v); Z += w * Dm[t].getZ(v); } }
        ubm[j * 3] = X; ubm[j * 3 + 1] = Y; ubm[j * 3 + 2] = Z; }
    }
    boneMats();
    for (let i = 0; i < n; i++) {
      const o = i * 12; Am.fill(0, o, o + 12);
      for (let j = 0; j < 4; j++) { const w = gSW[i * 4 + j]; if (!w) continue; const m = A.skinIndex[i * 4 + j] * 16;
        for (let c = 0; c < 3; c++) { Am[o + c] += w * M[m + c]; Am[o + 3 + c] += w * M[m + 4 + c]; Am[o + 6 + c] += w * M[m + 8 + c]; Am[o + 9 + c] += w * M[m + 12 + c]; } }
      const px = rest[i * 3], py = rest[i * 3 + 1], pz = rest[i * 3 + 2];
      for (let c = 0; c < 3; c++) out[i * 3 + c] = Am[o + c] * px + Am[o + 3 + c] * py + Am[o + 6 + c] * pz + Am[o + 9 + c];
    }
    const nv = [0, 0, 0];
    for (let j = 0; j < nu; j++) { const v = U[j]; nv[0] = bN.getX(v); nv[1] = bN.getY(v); nv[2] = bN.getZ(v);
      lbs(ubm[j * 3], ubm[j * 3 + 1], ubm[j * 3 + 2], bsiA, bswA, v * 4, ub, j * 3, nv); un[j * 3] = nv[0]; un[j * 3 + 1] = nv[1]; un[j * 3 + 2] = nv[2]; }
  }
  targets(tgt); x.set(tgt); tgt0.set(tgt);
  // rendered meshes become plain meshes whose points follow the simulation
  const rmesh = []; let off = 0;
  meshes.forEach((mesh, mi) => {
    const g = mesh.geometry; g.attributes.position.setUsage(THREE.DynamicDrawUsage);
    const m2 = new THREE.Mesh(g, mesh.material); m2.name = mesh.name; m2.castShadow = mesh.castShadow; m2.frustumCulled = false;
    mesh.parent.add(m2); mesh.parent.remove(mesh); rmesh.push([m2, off, counts[mi]]); off += counts[mi];
  });
  const F = A.faces, E = A.edges, Bp = A.bend, nE = A.restE.length, nB = A.restB.length;
  const R = 0.006, SUB = 4, BEND = 0.12, G = 9.81, SWING = 0.6;
  // forearms and hands as capsules, so they press the body panels in instead of sinking into them
  const bi = (k) => rig.r.bones.indexOf(k), caps = [];
  for (const sd of ['L', 'R']) caps.push([bi('lowerarm01.' + sd), bi('wrist.' + sd), 0.04, null], [bi('wrist.' + sd), bi('finger3-1.' + sd), 0.038, bi('finger3-3.' + sd)]);
  const capP = new Float32Array(caps.length * 6), xLast = new Float32Array(n * 3);
  const pin = Float32Array.from(A.maxd, (m) => { const t = Math.min(1, Math.max(0, (m - 0.006) / 0.045)); return 0.04 + 0.86 * (1 - t) * (1 - t); });
  function updCaps() {
    caps.forEach(([a, b, , tip], c) => {
      const ea = rig.G[a].elements, eb = rig.G[b].elements, o = c * 6;
      capP[o] = ea[12]; capP[o + 1] = ea[13]; capP[o + 2] = ea[14];
      if (tip !== null && tip >= 0) { const et = rig.G[tip].elements; capP[o + 3] = et[12] + (et[12] - eb[12]) * 0.8; capP[o + 4] = et[13] + (et[13] - eb[13]) * 0.8; capP[o + 5] = et[14] + (et[14] - eb[14]) * 0.8; }
      else { capP[o + 3] = eb[12]; capP[o + 4] = eb[13]; capP[o + 5] = eb[14]; }
    });
  }
  const rbind = rmesh.map(([m2]) => Float32Array.from(m2.geometry.attributes.position.array));
  const rbindN = rmesh.map(([m2]) => { const a = m2.geometry.attributes.normal; a.setUsage(THREE.DynamicDrawUsage); return Float32Array.from(a.array); });
  const ebc = new Float32Array(A.embBar.length / 2 * 3);
  for (let r = 0; r < ebc.length / 3; r++) {   // clamp each rendered vertex's triangle weights to the triangle
    let v = Math.max(0, A.embBar[r * 2]), w = Math.max(0, A.embBar[r * 2 + 1]), u = Math.max(0, 1 - A.embBar[r * 2] - A.embBar[r * 2 + 1]); const t = u + v + w;
    ebc[r * 3] = u / t; ebc[r * 3 + 1] = v / t; ebc[r * 3 + 2] = w / t;
  }
  const etv = new Uint32Array(ebc.length);   // the three simulation points of each rendered vertex
  for (let r = 0; r < ebc.length / 3; r++) { const f = A.embTri[r] * 3; etv[r * 3] = F[f]; etv[r * 3 + 1] = F[f + 1]; etv[r * 3 + 2] = F[f + 2]; }
  const fo = new Float32Array(n * 3), dsp = new Float32Array(n * 3); let frame = 0;
  function render() {
    for (let i = 0; i < n * 3; i++) { fo[i] = rest[i] - A.pos[i]; dsp[i] = x[i] - tgt[i]; }
    frame++;
    for (let ri = 0; ri < rmesh.length; ri++) {
      const [m2, o, cnt] = rmesh[ri], P = m2.geometry.attributes.position, pa = P.array, rb = rbind[ri], NA = m2.geometry.attributes.normal, na = NA.array, rn = rbindN[ri];
      for (let k = 0; k < cnt; k++) {
        const r3 = (o + k) * 3;
        let m0 = 0, m1 = 0, m2_ = 0, m3 = 0, m4 = 0, m5 = 0, m6 = 0, m7 = 0, m8 = 0, m9 = 0, m10 = 0, m11 = 0, ox = 0, oy = 0, oz = 0, dx = 0, dy = 0, dz = 0;
        for (let q = 0; q < 3; q++) {
          const w = ebc[r3 + q]; if (w === 0) continue; const p = etv[r3 + q], a = p * 12, p3 = p * 3;
          m0 += w * Am[a]; m1 += w * Am[a + 1]; m2_ += w * Am[a + 2]; m3 += w * Am[a + 3]; m4 += w * Am[a + 4]; m5 += w * Am[a + 5];
          m6 += w * Am[a + 6]; m7 += w * Am[a + 7]; m8 += w * Am[a + 8]; m9 += w * Am[a + 9]; m10 += w * Am[a + 10]; m11 += w * Am[a + 11];
          ox += w * fo[p3]; oy += w * fo[p3 + 1]; oz += w * fo[p3 + 2]; dx += w * dsp[p3]; dy += w * dsp[p3 + 1]; dz += w * dsp[p3 + 2];
        }
        const k3 = k * 3, px = rb[k3] + ox, py = rb[k3 + 1] + oy, pz = rb[k3 + 2] + oz;
        pa[k3] = m0 * px + m3 * py + m6 * pz + m9 + dx; pa[k3 + 1] = m1 * px + m4 * py + m7 * pz + m10 + dy; pa[k3 + 2] = m2_ * px + m5 * py + m8 * pz + m11 + dz;
        const nx = rn[k3], ny = rn[k3 + 1], nz = rn[k3 + 2];
        const qx = m0 * nx + m3 * ny + m6 * nz, qy = m1 * nx + m4 * ny + m7 * nz, qz = m2_ * nx + m5 * ny + m8 * nz, ql = Math.hypot(qx, qy, qz) || 1;
        na[k3] = qx / ql; na[k3 + 1] = qy / ql; na[k3 + 2] = qz / ql;
      }
      P.needsUpdate = true; NA.needsUpdate = true;
    }
  }
  function dist(arr, rl, cnt, k) {
    for (let e = 0; e < cnt; e++) {
      const a = arr[e * 2] * 3, b = arr[e * 2 + 1] * 3;
      const dx = x[b] - x[a], dy = x[b + 1] - x[a + 1], dz = x[b + 2] - x[a + 2], d = Math.hypot(dx, dy, dz);
      if (d < 1e-9) continue; const c = (d - rl[e]) / d * 0.5 * k;
      x[a] += dx * c; x[a + 1] += dy * c; x[a + 2] += dz * c; x[b] -= dx * c; x[b + 1] -= dy * c; x[b + 2] -= dz * c;
    }
  }
  let acc = 0, calm = 0;
  const sim = { root, step(dt) {
    acc = Math.min(acc + dt, 1 / 20); if (acc < 1 / 60) return; const fdt = acc; acc = 0;
    // rest when the cloth has settled and neither the pose nor the body is changing
    const key = morphMesh.morphTargetInfluences.join(), moving = rig.t < 1 || key !== infKey;
    if (!moving && calm > 25) return;
    if (moving) calm = 0;
    const T0 = performance.now(); tgt0.set(tgt); targets(tgt); updCaps(); xLast.set(x); const h = fdt / SUB;
    for (let i = 0; i < n; i++) { const w = pin[i], k = i * 3; x[k] += (tgt[k] - x[k]) * w; x[k + 1] += (tgt[k + 1] - x[k + 1]) * w; x[k + 2] += (tgt[k + 2] - x[k + 2]) * w; } const T1 = performance.now();
    for (let s = 1; s <= SUB; s++) {
      const a = s / SUB;
      for (let i = 0; i < n * 3; i += 3) { xp[i] = x[i]; xp[i + 1] = x[i + 1]; xp[i + 2] = x[i + 2];
        vel[i + 1] -= G * h; x[i] += vel[i] * h; x[i + 1] += vel[i + 1] * h; x[i + 2] += vel[i + 2] * h; }
      dist(E, A.restE, nE, 1.0); dist(Bp, A.restB, nB, BEND); dist(E, A.restE, nE, 1.0);
      for (let i = 0; i < n; i++) {
        const k = i * 3, md = A.maxd[i];
        const tx = tgt0[k] + (tgt[k] - tgt0[k]) * a, ty = tgt0[k + 1] + (tgt[k + 1] - tgt0[k + 1]) * a, tz = tgt0[k + 2] + (tgt[k + 2] - tgt0[k + 2]) * a;
        let dx = x[k] - tx, dy = x[k + 1] - ty, dz = x[k + 2] - tz; const d = Math.hypot(dx, dy, dz);
        if (d > md * SWING) { const c = md * SWING / d; x[k] = tx + dx * c; x[k + 1] = ty + dy * c; x[k + 2] = tz + dz * c; }
        // nearest nearby body point: stay at least R outside it
        let best = -1, bd = 1e9;
        for (let j = 0; j < 8; j++) { const q = candU[i * 8 + j] * 3; const ex = x[k] - ub[q], ey = x[k + 1] - ub[q + 1], ez = x[k + 2] - ub[q + 2], dd = ex * ex + ey * ey + ez * ez; if (dd < bd) { bd = dd; best = q; } }
        const pen = (x[k] - ub[best]) * un[best] + (x[k + 1] - ub[best + 1]) * un[best + 1] + (x[k + 2] - ub[best + 2]) * un[best + 2];
        if (pen < R) { const c = R - pen; x[k] += un[best] * c; x[k + 1] += un[best + 1] * c; x[k + 2] += un[best + 2] * c; }
        if (A.sleeve[i] < 128) for (let c = 0; c < caps.length; c++) {   // forearms and hands are outside the tee
          const o = c * 6, rr = caps[c][2] + 0.004, ax = capP[o], ay = capP[o + 1], az = capP[o + 2];
          const sx = capP[o + 3] - ax, sy = capP[o + 4] - ay, sz = capP[o + 5] - az, sl = sx * sx + sy * sy + sz * sz || 1;
          let t = ((x[k] - ax) * sx + (x[k + 1] - ay) * sy + (x[k + 2] - az) * sz) / sl; t = t < 0 ? 0 : t > 1 ? 1 : t;
          const cx = ax + sx * t, cy = ay + sy * t, cz = az + sz * t, dx2 = x[k] - cx, dy2 = x[k + 1] - cy, dz2 = x[k + 2] - cz, dl = Math.hypot(dx2, dy2, dz2);
          if (dl >= rr) continue;
          const nbx = un[best], nby = un[best + 1], nbz = un[best + 2];
          if (dl > 1e-6 && (dx2 * nbx + dy2 * nby + dz2 * nbz) / dl < 0.3) { const f = rr / dl; x[k] = cx + dx2 * f; x[k + 1] = cy + dy2 * f; x[k + 2] = cz + dz2 * f; }
          else { x[k] = cx - nbx * rr; x[k + 1] = cy - nby * rr; x[k + 2] = cz - nbz * rr; }
        }
      }
      const damp = 0.96, CAP = 0.008;   // like three-simplecloth: damp, and cap how far a point can move in one step
      for (let i = 0; i < n * 3; i += 3) {
        let dx = x[i] - xp[i], dy = x[i + 1] - xp[i + 1], dz = x[i + 2] - xp[i + 2]; const d = Math.hypot(dx, dy, dz);
        if (d > CAP) { const c = CAP / d; dx *= c; dy *= c; dz *= c; x[i] = xp[i] + dx; x[i + 1] = xp[i + 1] + dy; x[i + 2] = xp[i + 2] + dz; }
        vel[i] = dx / h * damp; vel[i + 1] = dy / h * damp; vel[i + 2] = dz / h * damp;
      }
    }
    let mv = 0; for (let i = 0; i < n * 3; i++) { const d = Math.abs(x[i] - xLast[i]); if (d > mv) mv = d; }
    calm = mv < 2.5e-4 ? calm + 1 : 0;
    if (calm > 25) vel.fill(0);
    const T2 = performance.now(); render(); sim.ms = [T1 - T0, T2 - T1, performance.now() - T2];
  } };
  render(); sims.push(sim); root.userData.sim = sim; root.userData.fit = true; root.userData.skinnedAll = [];
  return sim;
}



/* ---------- NeDO cloth (three-drape) on a worn garment ---------- */
// The tee is a NeDO cloth: its rest shape is the drape made with the arms down, it starts where the skinned tee is,
// its neckline and the shoulder seams next to it ride on the body, and the rest hangs and moves on its own.
// The adjustable body (posed, with its sliders) is the surface NeDO keeps it outside of; the hands get extra room.
let drapeEngine = null, drapeHand = null, drapeTorso = null, drapeHandsOff = false;
// When a hand rests on the body (hands on hips), the hand stops being a collider: the cloth lies on the hip under it, and the hand sits on top.
function handsResting() {
  const v = new THREE.Vector3(), nb = morphMesh.geometry.attributes.position.count, hs = [], ts = [];
  morphMesh.updateMatrixWorld(true);
  for (let i = 0; i < nb; i++) {
    if (drapeHand[i] && i % 3 === 0) { morphMesh.getVertexPosition(i, v); morphMesh.localToWorld(v); hs.push(v.x, v.y, v.z); }
    else if (drapeTorso[i] && i % 2 === 0) { morphMesh.getVertexPosition(i, v); morphMesh.localToWorld(v); ts.push(v.x, v.y, v.z); }
  }
  let best = 1e9;
  for (let a = 0; a < hs.length; a += 3) for (let b = 0; b < ts.length; b += 3) {
    const d = (hs[a] - ts[b]) ** 2 + (hs[a + 1] - ts[b + 1]) ** 2 + (hs[a + 2] - ts[b + 2]) ** 2; if (d < best) best = d;
  }
  return Math.sqrt(best) < 0.02;
}
function updateHandsOff(drape) {
  const off = handsResting(); window.dwHandsOff = off;
  if (off !== drapeHandsOff) { drapeHandsOff = off; drape.bodySignature = ''; }
}
// Cloth that starts inside a hand resting on the body is moved under it, onto the body, so NeDO keeps it there.
function tuckUnderHands(pos) {
  const P = morphMesh.geometry.attributes.position, nb = P.count, v = new THREE.Vector3();
  const hands = [], near = [];
  morphMesh.updateMatrixWorld(true);
  const world = new Float32Array(nb * 3);
  for (let i = 0; i < nb; i++) { morphMesh.getVertexPosition(i, v); morphMesh.localToWorld(v); v.toArray(world, i * 3); if (drapeHand[i]) hands.push(i); }
  if (!hands.length) return;
  let lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  for (const h of hands) for (let c = 0; c < 3; c++) { lo[c] = Math.min(lo[c], world[h * 3 + c]); hi[c] = Math.max(hi[c], world[h * 3 + c]); }
  for (let i = 0; i < nb; i++) if (!drapeHand[i]) { const x = world[i * 3], y = world[i * 3 + 1], z = world[i * 3 + 2];
    if (x > lo[0] - 0.12 && x < hi[0] + 0.12 && y > lo[1] - 0.12 && y < hi[1] + 0.12 && z > lo[2] - 0.12 && z < hi[2] + 0.12) near.push(i); }
  let moved = 0;
  for (let k = 0; k < pos.length / 3; k++) {
    const x = pos[k * 3], y = pos[k * 3 + 1], z = pos[k * 3 + 2];
    if (x < lo[0] - 0.07 || x > hi[0] + 0.07 || y < lo[1] - 0.07 || y > hi[1] + 0.07 || z < lo[2] - 0.07 || z > hi[2] + 0.07) continue;
    let dh = 1e9; for (const h of hands) { const d = (x - world[h * 3]) ** 2 + (y - world[h * 3 + 1]) ** 2 + (z - world[h * 3 + 2]) ** 2; if (d < dh) dh = d; }
    if (dh > 0.07 * 0.07) continue;
    let q = -1, dq = 1e9; for (const b of near) { const d = (x - world[b * 3]) ** 2 + (y - world[b * 3 + 1]) ** 2 + (z - world[b * 3 + 2]) ** 2; if (d < dq) { dq = d; q = b; } }
    // tuck it when the hand is about as close as the body: the cloth is over or inside the hand, not beside it
    if (q < 0 || Math.sqrt(dh) > Math.sqrt(dq) + 0.01) continue;
    const qx = world[q * 3], qy = world[q * 3 + 1], qz = world[q * 3 + 2], l = Math.sqrt(dq) || 1;
    pos[k * 3] = qx + (x - qx) / l * 0.005; pos[k * 3 + 1] = qy + (y - qy) / l * 0.005; pos[k * 3 + 2] = qz + (z - qz) / l * 0.005; moved++;
  }
  window.dwTucked = moved; return moved;
}

// Even out bone weights near the neckline: the collar band and the tee's top took their weights from single nearest drape
// points, so neighbours can follow different bones and the band turns jagged when the body moves. Arms get no say there.
function smoothNeckSkin(rig, meshes, center, radius = 0.022, iters = 8) {
  const arm = rig.r.bones.map((b) => /upperarm|lowerarm|wrist|finger|metacarpal/.test(b));
  const pts = [];   // {m, i, x, y, z, w: Map, sel}
  const v = new THREE.Vector3();
  for (const { mesh, sel } of meshes) {
    const g = mesh.geometry, P = g.attributes.position, SI = g.attributes.skinIndex, SW = g.attributes.skinWeight;
    for (let i = 0; i < P.count; i++) {
      v.fromBufferAttribute(P, i); const w = new Map();
      for (let k = 0; k < 4; k++) { const b = SI.getComponent(i, k), x = SW.getComponent(i, k); if (x > 0) w.set(b, (w.get(b) || 0) + x); }
      pts.push({ mesh, i, x: v.x, y: v.y, z: v.z, w, sel: sel(v) });
    }
  }
  const key = (x, y, z) => `${Math.floor(x / radius)},${Math.floor(y / radius)},${Math.floor(z / radius)}`, grid = new Map();
  for (const p of pts) { if (!p.sel && !(Math.hypot(p.x - center.x, p.y - center.y, p.z - center.z) < 0.3)) continue; const k = key(p.x, p.y, p.z); (grid.get(k) || grid.set(k, []).get(k)).push(p); }
  const sel = pts.filter((p) => p.sel);
  for (const p of sel) {
    p.nb = []; const cx = Math.floor(p.x / radius), cy = Math.floor(p.y / radius), cz = Math.floor(p.z / radius);
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (let c = -1; c <= 1; c++) for (const q of grid.get(`${cx + a},${cy + b},${cz + c}`) || []) {
      const d2 = (q.x - p.x) ** 2 + (q.y - p.y) ** 2 + (q.z - p.z) ** 2; if (d2 < radius * radius) p.nb.push([q, Math.exp(-d2 / (radius * radius * 0.25))]); }
  }
  for (let it = 0; it < iters; it++) {
    const nw = sel.map((p) => { const acc = new Map(); let t = 0;
      for (const [q, g] of p.nb) for (const [b, x] of q.w) { acc.set(b, (acc.get(b) || 0) + g * x); t += g * x; }
      if (t > 0) for (const [b, x] of acc) acc.set(b, x / t); return t > 0 ? acc : p.w; });
    sel.forEach((p, k) => { p.w = nw[k]; });
  }
  for (const p of sel) {
    const top = [...p.w.entries()].sort((a, b) => b[1] - a[1]).slice(0, 4); let t = 0; for (const [, x] of top) t += x;
    const SI = p.mesh.geometry.attributes.skinIndex, SW = p.mesh.geometry.attributes.skinWeight;
    for (let k = 0; k < 4; k++) { SI.setComponent(p.i, k, top[k] ? top[k][0] : 0); SW.setComponent(p.i, k, top[k] ? top[k][1] / t : 0); }
  }
  for (const { mesh } of meshes) { mesh.geometry.attributes.skinIndex.needsUpdate = true; mesh.geometry.attributes.skinWeight.needsUpdate = true; }
  return sel.length;
}
async function nedoOn(m, it) {
  if (m.userData.drape) { const d = m.userData.drape; if (!drapes.includes(d)) { d.on(); drapes.push(d); } return; }
  if (!drapeEngine) drapeEngine = Drape.create({ weights: new URL('vendor/nedo-48.bin', location.href),
    params: { dt: 1 / 480, iterations: 5, damping: 0.9, velocitySmoothing: 0.045, selfContact: false, contactRadius: 0.004 } }).then(async (drape) => {
    // the body: every vertex of the posed, adjusted body; hands and fingers get extra margin so they act as mittens
    const g = morphMesh.geometry, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, nb = g.attributes.position.count;
    const rig = rigs[data.rigMorph].value, handBone = rig.r.bones.map((b) => /wrist|finger|metacarpal/.test(b));
    const hand = new Float32Array(nb);
    for (let i = 0; i < nb; i++) { let w = 0; for (let k = 0; k < 4; k++) if (handBone[si.getComponent(i, k)]) w += sw.getComponent(i, k); hand[i] = w > 0.5 ? 0.012 : 0; }
    const torsoBone = rig.r.bones.map((b) => /^(root|pelvis|spine|upperleg01)/.test(b)), torso = new Uint8Array(nb);
    for (let i = 0; i < nb; i++) { let w = 0; for (let k = 0; k < 4; k++) if (torsoBone[si.getComponent(i, k)]) w += sw.getComponent(i, k); torso[i] = w > 0.5 ? 1 : 0; }
    drapeTorso = torso;
    const body = drape.addMesh(morphMesh, { margin: 0.006,   // more than ~8 mm puts the pinned waistband inside the body's keep-out zone and the jeans blow apart
      triangles: (a, b, c) => !(drapeHandsOff && (drapeHand[a] || drapeHand[b] || drapeHand[c])) });
    body.vertexMargin = hand; drapeHand = hand;
    drape.addPlane(new THREE.Vector3(0, 1, 0), -0.015);   // just under the platform top: hems rest there (a plane above the starting hem would throw the cloth)
    return drape;
  });
  const drape = await drapeEngine; window.dwEngine = drape; window.dwStepDrapes = stepDrapes; window.dwStepRigs = stepRigs;
  const sk = m.userData.skinnedAll.find((q) => q.name === it.id) || m.userData.skinnedAll[0];
  const rest = new Float32Array(await fetch(bust(it.model.replace(/\.glb$/, '.rest.bin'))).then((r) => r.arrayBuffer()));
  const n = sk.geometry.attributes.position.count; if (rest.length !== n * 3) throw new Error('rest size');
  { // mend the shoulder seam beside the collar: a tiny 3-point hole and the folded slivers round it. Close the hole, then smooth
    // that spot in both the bind shape (what the tee is skinned from) and the rest shape (what the cloth wants to be)
    const bpos = sk.geometry.attributes.position, ix = sk.geometry.index;
    const rk = (i) => `${Math.round(rest[i * 3] * 1e5)},${Math.round(rest[i * 3 + 1] * 1e5)},${Math.round(rest[i * 3 + 2] * 1e5)}`;
    const weldR = () => { const m = new Map(), w = new Int32Array(n); for (let i = 0; i < n; i++) { const k = rk(i); if (!m.has(k)) m.set(k, i); w[i] = m.get(k); } return w; };
    let w = weldR(); const ec = new Map();
    for (let t = 0; t < ix.count; t += 3) for (let c = 0; c < 3; c++) { const a = w[ix.getX(t + c)], b = w[ix.getX(t + (c + 1) % 3)], k = a < b ? a + '_' + b : b + '_' + a; ec.set(k, (ec.get(k) || 0) + 1); }
    const badj = new Map(); for (const [k, c] of ec) if (c === 1) { const [a, b] = k.split('_').map(Number); (badj.get(a) || badj.set(a, []).get(a)).push(b); (badj.get(b) || badj.set(b, []).get(b)).push(a); }
    const seen = new Set(), spots = [];
    for (const st of badj.keys()) { if (seen.has(st)) continue; const loop = [], q = [st]; seen.add(st);
      while (q.length) { const a = q.pop(); loop.push(a); for (const b of badj.get(a)) if (!seen.has(b)) { seen.add(b); q.push(b); } }
      if (loop.length < 8) spots.push(loop); }
    const groupOf = (set) => { const ids = []; for (let i = 0; i < n; i++) if (set.has(w[i])) ids.push(i); return ids; };
    const centres = [];
    for (const loop of spots) { const ids = groupOf(new Set(loop)); const r = [0, 0, 0], b = [0, 0, 0];
      for (const i of ids) for (let c = 0; c < 3; c++) { r[c] += rest[i * 3 + c] / ids.length; b[c] += bpos.getComponent(i, c) / ids.length; }
      for (const i of ids) { for (let c = 0; c < 3; c++) rest[i * 3 + c] = r[c]; bpos.setXYZ(i, b[0], b[1], b[2]); }
      centres.push(r); }
    if (centres.length) {
      w = weldR();
      const keep = []; for (let t = 0; t < ix.count; t += 3) { const a = w[ix.getX(t)], b = w[ix.getX(t + 1)], c = w[ix.getX(t + 2)]; if (a !== b && b !== c && a !== c) keep.push(ix.getX(t), ix.getX(t + 1), ix.getX(t + 2)); }
      sk.geometry.setIndex(keep);
      const nbr = new Map(); for (let t = 0; t < keep.length; t += 3) for (let c = 0; c < 3; c++) { const a = w[keep[t + c]], b = w[keep[t + (c + 1) % 3]]; (nbr.get(a) || nbr.set(a, new Set()).get(a)).add(b); (nbr.get(b) || nbr.set(b, new Set()).get(b)).add(a); }
      const zone = []; for (let i = 0; i < n; i++) if (w[i] === i) for (const r of centres) if (Math.hypot(rest[i * 3] - r[0], rest[i * 3 + 1] - r[1], rest[i * 3 + 2] - r[2]) < 0.025) { zone.push(i); break; }
      const mem = new Map(); for (let i = 0; i < n; i++) (mem.get(w[i]) || mem.set(w[i], []).get(w[i])).push(i);
      for (let it = 0; it < 15; it++) for (const i of zone) { const nb = nbr.get(i); if (!nb || !nb.size) continue; const r = [0, 0, 0], b = [0, 0, 0];
        for (const j of nb) for (let c = 0; c < 3; c++) { r[c] += rest[j * 3 + c] / nb.size; b[c] += bpos.getComponent(j, c) / nb.size; }
        for (const k of mem.get(i)) { for (let c = 0; c < 3; c++) rest[k * 3 + c] = 0.5 * rest[k * 3 + c] + 0.5 * r[c];
          bpos.setXYZ(k, 0.5 * bpos.getX(k) + 0.5 * b[0], 0.5 * bpos.getY(k) + 0.5 * b[1], 0.5 * bpos.getZ(k) + 0.5 * b[2]); } }
      bpos.needsUpdate = true; window.dwMended = zone.length;
    }
    if (it.slot === 'top') { // close the notches in the neckline behind each shoulder: one or two points where the edge dips 1-3 cm and comes back up
      let faces = Array.from(sk.geometry.index.array); w = weldR(); let added = 0, best = null, dir = null; const tips = [];
      for (let pass = 0; pass < 10; pass++) {
        dir = new Map(); // directed welded edge
        for (let t = 0; t < faces.length; t += 3) for (let c = 0; c < 3; c++) { const a = faces[t + c], b = faces[t + (c + 1) % 3]; dir.set(w[a] + '>' + w[b], 1); }
        const bad = new Map(); for (const [k] of dir) { const [a, b] = k.split('>').map(Number); if (!dir.has(b + '>' + a)) { (bad.get(a) || bad.set(a, []).get(a)).push(b); (bad.get(b) || bad.set(b, []).get(b)).push(a); } }
        const seen2 = new Set(); let bestY = -1e9; best = null;
        for (const st of bad.keys()) { if (seen2.has(st)) continue; const loop = [st]; seen2.add(st); let cur = st;
          for (;;) { const nx = bad.get(cur).find((x) => !seen2.has(x)); if (nx === undefined) break; loop.push(nx); seen2.add(nx); cur = nx; }
          let y = 0; for (const q of loop) y += bpos.getY(q); y /= loop.length; if (loop.length > 8 && y > bestY) { bestY = y; best = loop; } }
        if (!best) break;
        const L = best.length, at = (i) => best[((i % L) + L) % L], Y = (i) => bpos.getY(at(i));
        let found = false; let ccx = 0, ccz = 0; for (const q of best) { ccx += bpos.getX(q); ccz += bpos.getZ(q); } ccx /= L; ccz /= L;
        const ANG = (i) => Math.atan2(bpos.getX(at(i)) - ccx, bpos.getZ(at(i)) - ccz), dA = (x, y) => { let d = y - x; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return d; };
        for (let i = 0; i < L && !found; i++) {
          // a point where the edge turns back on itself round the neck and sits lower: a fold at a seam
          const back = dA(ANG(i - 1), ANG(i)) * dA(ANG(i), ANG(i + 1)) < 0 && Y(i) < Math.max(Y(i - 1), Y(i + 1)) - 0.005;
          if (back || Y(i) < Math.min(Y(i - 1), Y(i + 1)) - 0.01) {   // one point
            const a = at(i - 1), t = at(i), b = at(i + 1);
            if (dir.has(a + '>' + t)) faces.push(t, a, b); else faces.push(a, t, b);
            tips.push([a, t, b, 0.5]); found = true;
          } else if (Math.max(Y(i), Y(i + 1)) < Math.min(Y(i - 1), Y(i + 2)) - 0.01) {   // two points side by side
            const a = at(i - 1), t1 = at(i), t2 = at(i + 1), b = at(i + 2);
            if (dir.has(a + '>' + t1)) faces.push(t1, a, b, t2, t1, b); else faces.push(a, t1, b, t1, t2, b);
            tips.push([a, t1, b, 1 / 3], [a, t2, b, 2 / 3]); found = true;
          }
        }
        if (!found) break; added++;
      }
      if (added) sk.geometry.setIndex(faces);
      if (tips.length) { // bring each notch tip up beside the neckline, then smooth round it, in both shapes
        const mem = new Map(); for (let i = 0; i < n; i++) (mem.get(w[i]) || mem.set(w[i], []).get(w[i])).push(i);
        const nbr = new Map(); for (let t = 0; t < faces.length; t += 3) for (let c = 0; c < 3; c++) { const a = w[faces[t + c]], b = w[faces[t + (c + 1) % 3]]; (nbr.get(a) || nbr.set(a, new Set()).get(a)).add(b); (nbr.get(b) || nbr.set(b, new Set()).get(b)).add(a); }
        const setBoth = (i, r, b) => { for (const k of mem.get(i)) { for (let c = 0; c < 3; c++) rest[k * 3 + c] = r[c]; bpos.setXYZ(k, b[0], b[1], b[2]); } };
        const zone = new Set();
        for (const [a, t, b, fr] of tips) {
          const r = [0, 0, 0], bb = [0, 0, 0];
          for (let c = 0; c < 3; c++) { const mr = rest[a * 3 + c] * (1 - fr) + rest[b * 3 + c] * fr, mb = bpos.getComponent(a, c) * (1 - fr) + bpos.getComponent(b, c) * fr; r[c] = mr; bb[c] = mb; }
          const dr = [rest[t * 3] - r[0], rest[t * 3 + 1] - r[1], rest[t * 3 + 2] - r[2]], lr = Math.hypot(...dr) || 1;
          const db = [bpos.getX(t) - bb[0], bpos.getY(t) - bb[1], bpos.getZ(t) - bb[2]], lb = Math.hypot(...db) || 1;
          setBoth(t, r.map((x, c) => x + dr[c] / lr * 0.006), bb.map((x, c) => x + db[c] / lb * 0.006));
          for (let i = 0; i < n; i++) if (w[i] === i && Math.hypot(rest[i * 3] - rest[t * 3], rest[i * 3 + 1] - rest[t * 3 + 1], rest[i * 3 + 2] - rest[t * 3 + 2]) < 0.03) zone.add(i);
        }
        const boundary = new Set(); for (const L of [best]) for (const x of L) boundary.add(x);
        for (let it = 0; it < 12; it++) for (const i of zone) { if (boundary.has(i)) continue; const nb = nbr.get(i); if (!nb) continue; const r = [0, 0, 0], b = [0, 0, 0];
          for (const j of nb) for (let c = 0; c < 3; c++) { r[c] += rest[j * 3 + c] / nb.size; b[c] += bpos.getComponent(j, c) / nb.size; }
          setBoth(i, [0, 1, 2].map((c) => 0.5 * rest[i * 3 + c] + 0.5 * r[c]), [0, 1, 2].map((c) => 0.5 * bpos.getComponent(i, c) + 0.5 * b[c])); }
        bpos.needsUpdate = true;
      }
      window.dwNotches = added;
    }
  }
  // where the skinned tee is now (pose and sliders applied), in world space
  const rig = rigs[data.rigMorph].value, v = new THREE.Vector3();
  const skinnedWorld = (i, out) => { sk.getVertexPosition(i, out); return sk.localToWorld(out); };
  rig.skeleton.update(); m.updateMatrixWorld(true);
  const start = new Float32Array(n * 3); for (let i = 0; i < n; i++) skinnedWorld(i, v).toArray(start, i * 3);
  if (it.sleeve !== 'long') tuckUnderHands(start);   // long sleeves already hold the hands; tucking would stretch the cuffs
  // pins: the neckline edge of the tee, where it is sewn to the ribbed collar, and one ring of points next to it.
  // Everything else hangs free and rests on the shoulders, so there is no hard line where pinned cloth meets free cloth.
  const bp = sk.geometry.attributes.position, idx = sk.geometry.index;
  const key = (i) => `${Math.round(bp.getX(i) * 2000)},${Math.round(bp.getY(i) * 2000)},${Math.round(bp.getZ(i) * 2000)}`;
  const weld = new Int32Array(n), firstOf = new Map();
  for (let i = 0; i < n; i++) { const k = key(i); if (!firstOf.has(k)) firstOf.set(k, i); weld[i] = firstOf.get(k); }
  const edgeCount = new Map(), nbr = new Map();
  const addE = (a, b) => { const k = a < b ? a + '_' + b : b + '_' + a; edgeCount.set(k, (edgeCount.get(k) || 0) + 1);
    if (!nbr.has(a)) nbr.set(a, new Set()); if (!nbr.has(b)) nbr.set(b, new Set()); nbr.get(a).add(b); nbr.get(b).add(a); };
  for (let t = 0; t < idx.count; t += 3) { const a = weld[idx.getX(t)], b = weld[idx.getX(t + 1)], c = weld[idx.getX(t + 2)]; addE(a, b); addE(b, c); addE(c, a); }
  // boundary loops, and the one whose points sit highest is the neckline
  const badj = new Map();
  for (const [k, c] of edgeCount) if (c === 1) { const [a, b] = k.split('_').map(Number); (badj.get(a) || badj.set(a, []).get(a)).push(b); (badj.get(b) || badj.set(b, []).get(b)).push(a); }
  const seen = new Set(); let neck = null, neckY = -1e9; const allLoops = [];
  for (const st of badj.keys()) { if (seen.has(st)) continue;
    const loop = [], q = [st]; seen.add(st);
    while (q.length) { const a = q.pop(); loop.push(a); for (const b of badj.get(a)) if (!seen.has(b)) { seen.add(b); q.push(b); } }
    let y = 0; for (const a of loop) y += bp.getY(a); y /= loop.length;
    if (loop.length > 8 && y > neckY) { neckY = y; neck = loop; }
    if (loop.length > 8) allLoops.push(loop); }
  const pinW = new Set(neck); for (const a of neck) for (const b of nbr.get(a)) pinW.add(b);
  if (it.sleeve === 'long') {   // ribbed cuffs grip the wrists: the two openings furthest out to the sides follow the arms
    const side = allLoops.filter((L) => L !== neck).map((L) => { let x = 0; for (const q of L) x += bp.getX(q); return [Math.abs(x / L.length), L]; }).sort((p, q) => q[0] - p[0]).slice(0, 2);
    for (const [, L] of side) for (const q of L) { pinW.add(q); for (const b of nbr.get(q)) pinW.add(b); }
  }
  // (the inner leg and thighs used to be held to the fitted shape; with small time steps the cloth no longer needs that, and
  //  the fitted shape itself cuts into a thigh lifted mid-stride, which pulled the leg through the denim)
  const pins = []; for (let i = 0; i < n; i++) if (pinW.has(weld[i])) pins.push(i);
  window.dwPins = pins.length;
  { // smooth the neck weights of the collar band and the tee near the neckline
    const collarM = m.userData.skinnedAll.find((q) => q !== sk && /_collar$/.test(q.name)); let cx = 0, cy = 0, cz = 0;
    for (const a of neck) { cx += bp.getX(a); cy += bp.getY(a); cz += bp.getZ(a); }
    const c = new THREE.Vector3(cx / neck.length, cy / neck.length, cz / neck.length);
    const nearNeck = (v) => { let best = 1e9; for (let j = 0; j < neck.length; j += 2) { const a = neck[j]; best = Math.min(best, (v.x - bp.getX(a)) ** 2 + (v.y - bp.getY(a)) ** 2 + (v.z - bp.getZ(a)) ** 2); } return best < 0.045 * 0.045; };
    const list = [{ mesh: sk, sel: nearNeck }]; if (collarM) list.push({ mesh: collarM, sel: () => true });
    window.dwSmoothed = smoothNeckSkin(rig, list, c);
    if (collarM) { // a fresh ribbed band along the mended neckline: even, 2.2 cm tall, sitting just outside the tee
      const nset = new Set(neck), adj = new Map();
      for (const a of neck) adj.set(a, [...nbr.get(a)].filter((b) => nset.has(b) && edgeCount.get(a < b ? a + '_' + b : b + '_' + a) === 1));
      const L = [neck[0]]; let prev = -1, cur = neck[0];
      for (;;) { const nx = adj.get(cur).find((b) => b !== prev); if (nx === undefined || nx === neck[0]) break; L.push(nx); prev = cur; cur = nx; if (L.length > neck.length) break; }
      // go round the neck in order of angle, so a neckline that folds back on itself at a shoulder seam can't make the band zigzag
      L.sort((a, b) => Math.atan2(bp.getX(a) - c.x, bp.getZ(a) - c.z) - Math.atan2(bp.getX(b) - c.x, bp.getZ(b) - c.z));
      const m = L.length, Pp = L.map((a) => new THREE.Vector3(bp.getX(a), bp.getY(a), bp.getZ(a)));
      if (!sk.geometry.attributes.normal) sk.geometry.computeVertexNormals();
      const NN = sk.geometry.attributes.normal;
      let P = Pp.map((q) => q.clone());
      for (let it = 0; it < 1; it++) P = P.map((q, i) => q.clone().multiplyScalar(0.5).addScaledVector(P[(i + 1) % m], 0.25).addScaledVector(P[(i - 1 + m) % m], 0.25));
      // the band's top follows an evenly curving line round the neck; where the tee's edge dips at a shoulder seam the band reaches down to it
      let Ps = P.map((q) => q.clone()); for (let it = 0; it < 6; it++) Ps = Ps.map((q, i) => q.clone().multiplyScalar(0.5).addScaledVector(Ps[(i + 1) % m], 0.25).addScaledVector(Ps[(i - 1 + m) % m], 0.25));
      for (let i = 0; i < m; i++) Ps[i].y = Math.max(Ps[i].y, P[i].y);
      // where the tee's edge folds back on itself at a seam, the band's bottom reaches down to the lowest point nearby, covering the fold
      const lowY = P.map((q, i) => { let y = q.y; for (let d = -2; d <= 2; d++) y = Math.min(y, P[(i + d + m) % m].y); return y; });
      const nrm = L.map((a) => new THREE.Vector3(NN.getX(a), NN.getY(a), NN.getZ(a)).normalize());
      for (let i = 0; i < m; i++) { const out = new THREE.Vector3(P[i].x - c.x, 0, P[i].z - c.z).normalize(); if (nrm[i].dot(out) < 0) nrm[i].negate(); }
      let dirs = L.map((a, i) => { const inner = [...nbr.get(a)].filter((b) => !nset.has(b)); const q = new THREE.Vector3();
        if (inner.length) { for (const b of inner) q.add(new THREE.Vector3(bp.getX(b), bp.getY(b), bp.getZ(b))); q.multiplyScalar(1 / inner.length); } else q.copy(P[i]).addScaledVector(nrm[i], -0.01);
        const d = Pp[i].clone().sub(q); d.addScaledVector(nrm[i], -d.dot(nrm[i])); return d.normalize(); });
      for (let it = 0; it < 30; it++) dirs = dirs.map((d, i) => d.clone().multiplyScalar(0.5).addScaledVector(dirs[(i + 1) % m], 0.25).addScaledVector(dirs[(i - 1 + m) % m], 0.25).normalize());
      dirs = dirs.map((d) => d.add(new THREE.Vector3(0, 0.35, 0)).normalize());
      const K = 5, BANDH = 0.022, OVL = 0.006, pos = [], uv = [], idx = [], src = [];
      const seg = P.map((q, i) => q.distanceTo(P[(i + 1) % m])); let acc = 0; const arc = seg.map((x) => { const a0 = acc; acc += x; return a0; });
      for (let k = 0; k <= K; k++) for (let i = 0; i <= m; i++) { const j = i % m, f = k / K;
        const lo = P[j].clone().addScaledVector(dirs[j], -OVL).addScaledVector(nrm[j], 0.005); lo.y = Math.min(lo.y, lowY[j] - OVL);
        const hi = Ps[j].clone().addScaledVector(dirs[j], BANDH).addScaledVector(nrm[j], 0.002);
        const q = lo.lerp(hi, f);
        pos.push(q.x, q.y, q.z); uv.push((i < m ? arc[j] : acc) / 0.04, f); src.push(L[j]); }
      for (let k = 0; k < K; k++) for (let i = 0; i < m; i++) { const a = k * (m + 1) + i, b = a + 1, d = a + (m + 1), e = d + 1; idx.push(a, b, e, a, e, d); }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
      const SI = sk.geometry.attributes.skinIndex, SW = sk.geometry.attributes.skinWeight, cnt = src.length;
      const si = new Uint16Array(cnt * 4), sw = new Float32Array(cnt * 4);
      src.forEach((a, v) => { for (let k = 0; k < 4; k++) { si[v * 4 + k] = SI.getComponent(a, k); sw[v * 4 + k] = SW.getComponent(a, k); } });
      g.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(si, 4)); g.setAttribute('skinWeight', new THREE.Float32BufferAttribute(sw, 4));
      const MA = sk.geometry.morphAttributes.position;
      if (MA && MA.length) { g.morphTargetsRelative = sk.geometry.morphTargetsRelative;
        g.morphAttributes.position = MA.map((att) => { const arr = new Float32Array(cnt * 3); src.forEach((a, v) => { arr[v * 3] = att.getX(a); arr[v * 3 + 1] = att.getY(a); arr[v * 3 + 2] = att.getZ(a); }); return new THREE.Float32BufferAttribute(arr, 3); }); }
      g.computeVertexNormals(); g.computeBoundingSphere();
      collarM.geometry = g; collarM.updateMorphTargets && collarM.updateMorphTargets();
      if (sk.morphTargetInfluences && collarM.morphTargetInfluences) { collarM.morphTargetDictionary = { ...sk.morphTargetDictionary }; collarM.morphTargetInfluences = sk.morphTargetInfluences; }
      window.dwCollar = m;
    }
    if (collarM) { collarM.material = collarM.material.clone(); collarM.material.polygonOffset = true; collarM.material.side = THREE.DoubleSide; collarM.material.polygonOffsetFactor = -1; collarM.material.polygonOffsetUnits = -4; }
  }
  updateHandsOff(drape);
  const geo = sk.geometry.clone(); geo.morphAttributes = {}; geo.deleteAttribute('skinIndex'); geo.deleteAttribute('skinWeight');
  geo.setAttribute('position', new THREE.BufferAttribute(Float32Array.from(rest), 3));
  { // a few sliver triangles at the shoulder seam share an edge three ways; drop the smallest so the cloth is a clean surface
    const ix = geo.index.array, rk = (i) => `${Math.round(rest[i * 3] * 1e5)},${Math.round(rest[i * 3 + 1] * 1e5)},${Math.round(rest[i * 3 + 2] * 1e5)}`;
    const wid = new Map(), w = new Int32Array(n); for (let i = 0; i < n; i++) { const k = rk(i); if (!wid.has(k)) wid.set(k, i); w[i] = wid.get(k); }
    const area = (t) => { const a = ix[t] * 3, b = ix[t + 1] * 3, c = ix[t + 2] * 3;
      const ux = rest[b] - rest[a], uy = rest[b + 1] - rest[a + 1], uz = rest[b + 2] - rest[a + 2], vx = rest[c] - rest[a], vy = rest[c + 1] - rest[a + 1], vz = rest[c + 2] - rest[a + 2];
      return Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx); };
    const ef = new Map(); for (let t = 0; t < ix.length; t += 3) for (let c = 0; c < 3; c++) { const a = w[ix[t + c]], b = w[ix[t + (c + 1) % 3]], k = a < b ? a + '_' + b : b + '_' + a; (ef.get(k) || ef.set(k, []).get(k)).push(t); }
    const drop = new Set(); for (const fs of ef.values()) if (fs.length > 2) fs.sort((x, y) => area(y) - area(x)).slice(2).forEach((t) => drop.add(t));
    if (drop.size) { const keep = []; for (let t = 0; t < ix.length; t += 3) if (!drop.has(t)) keep.push(ix[t], ix[t + 1], ix[t + 2]); geo.setIndex(keep); }
    window.dwDropped = drop.size;
  }
  const mesh = new THREE.Mesh(geo, sk.material); mesh.castShadow = true; mesh.receiveShadow = true; mesh.frustumCulled = false; mesh.name = it.id + '-cloth';
  scene.add(mesh); mesh.updateMatrixWorld(true);
  const fabric = it.slot === 'bottom' ? { density: 0.36, stretchStiffness: 22, areaStiffness: 34, bendStiffness: 5e-3, friction: 0.65 }   // denim: heavier and stiffer
    : { density: 0.2, stretchStiffness: 10, areaStiffness: 20, bendStiffness: 1e-3, friction: 0.5 };   // cotton jersey
  if (it.fabric) Object.assign(fabric, it.fabric);   // a garment's own fabric (fleece, canvas...) from the wardrobe list
  const fabric0 = { ...fabric }, G = gset(it.id);
  const applyStiff = () => { const k = Math.pow(1.4142, G.stiff);
    // stiffer cloth needs more solver passes to stay in one piece: give it more as it gets stiffer
    const kmax = Math.max(k, ...drapes.filter((d) => d.item && d.item !== it).map((d) => Math.pow(1.4142, gset(d.item.id).stiff)));
    drape.params.iterations = Math.round(Math.min(30, 5 * Math.max(1, Math.sqrt(kmax))));
    fabric.stretchStiffness = fabric0.stretchStiffness * k; fabric.areaStiffness = fabric0.areaStiffness * k; fabric.bendStiffness = fabric0.bendStiffness * k * k; };
  applyStiff();
  let cloth = await drape.addCloth(mesh, { pin: pins, start: { positions: start }, contactRadius: 0.006, material: fabric });
  let shapeKey = '';   // which body shape the cloth's rest shape was made for
  mesh.userData.slot = it.slot;
  mesh.material = mesh.material.clone();
  if (it.slot === 'bottom') { if (mesh.material.normalScale) mesh.material.normalScale.set(0.02, 0.02); mesh.material.roughness = 0.92;
    for (const t of [mesh.material.map, mesh.material.normalMap]) if (t) { t.anisotropy = 8; t.needsUpdate = true; } }   // pinstripes stay crisp at an angle
  else { mesh.material.polygonOffset = true; mesh.material.polygonOffsetFactor = -1.5; mesh.material.polygonOffsetUnits = -6; }   // the tee wins where it meets the jeans' waistband
  if (it.normal !== undefined && mesh.material.normalScale) {   // a garment's own bump strength (fleece is smooth)
    mesh.material.normalScale.set(it.normal, it.normal);
    for (const q of m.userData.skinnedAll) if (q.material && q.material.normalScale) q.material.normalScale.set(it.normal, it.normal); }
  // near the neckline the cloth eases into the shape the collar band follows: full at the neck edge, fading out over 1.5 cm,
  // so the band and the cloth meet cleanly with no ridge and no cloth poking over the collar
  const band = [], bandW = [];
  for (let i = 0; i < n; i++) { let d = 1e9; for (let j = 0; j < neck.length; j++) { const a = neck[j]; d = Math.min(d, (bp.getX(i) - bp.getX(a)) ** 2 + (bp.getY(i) - bp.getY(a)) ** 2 + (bp.getZ(i) - bp.getZ(a)) ** 2); }
    d = Math.sqrt(d); if (d < 0.015) { const t = 1 - d / 0.015; band.push(i); bandW.push(t * t * (3 - 2 * t)); } }
  const sv = new THREE.Vector3();
  // Hard safety: a sample of the cloth's edges is checked on every frame before it is drawn. If any edge has stretched to
  // over 2.5 times its length, or a point is lost, the frame is never shown: the fitted garment shows instead and the cloth
  // starts again from the body. If that keeps happening, the garment stays fitted until something changes.
  const ix0 = mesh.geometry.index.array, edgeA = [], edgeB = [];
  for (let t = 0; t < ix0.length; t += 15) { edgeA.push(ix0[t]); edgeB.push(ix0[t + 1]); edgeA.push(ix0[t + 1]); edgeB.push(ix0[t + 2]); }
  let edgeL = null; const setEdgeRef = (ref) => { edgeL = new Float32Array(edgeA.length); for (let k = 0; k < edgeA.length; k++) { const a = edgeA[k] * 3, b = edgeB[k] * 3;
    edgeL[k] = Math.max(0.008, Math.hypot(ref[a] - ref[b], ref[a + 1] - ref[b + 1], ref[a + 2] - ref[b + 2])); } };   // tiny or mended edges count as 8 mm
  setEdgeRef(rest);
  const blowTimes = []; let dead = false, revive = false;
  function blowup() { mesh.visible = false; sk.visible = true; snap = true; window.dwBlowups = (window.dwBlowups || 0) + 1;
    const now = performance.now(); blowTimes.push(now); while (blowTimes.length && now - blowTimes[0] > 15000) blowTimes.shift();
    if (blowTimes.length >= 3 && !dead) { dead = true; try { drape.removeCloth(cloth); } catch (e) {} window.dwFallback = it.id; } }
  const wrapWrite = (cl) => { const write0 = cl.write.bind(cl); cl.write = (positions) => {
    write0(positions);
    const P = mesh.geometry.attributes.position;
    { const a0 = P.array; let worst = 0, over = 0;
      for (let k = 0; k < edgeA.length; k++) { const a = edgeA[k] * 3, b = edgeB[k] * 3, l = Math.hypot(a0[a] - a0[b], a0[a + 1] - a0[b + 1], a0[a + 2] - a0[b + 2]) / edgeL[k];
        if (!(l < 1e9)) { worst = 1e9; over = 1e9; break; } if (l > worst) worst = l; if (l > 4) over++; }
      (window.dwStretchBy ||= {})[it.id] = worst; (window.dwOverBy ||= {})[it.id] = over;
      // a few edges can look stretched where the rest shape was mended; coming apart means many edges at once, or one hugely
      if (over > Math.max(8, edgeA.length * 0.03) || worst > 15) { blowup(); return; } }
    for (let k = 0; k < band.length; k++) { const i = band[k], w = bandW[k]; skinnedWorld(i, sv);
      P.setXYZ(i, P.getX(i) + (sv.x - P.getX(i)) * w, P.getY(i) + (sv.y - P.getY(i)) * w, P.getZ(i) + (sv.z - P.getZ(i)) * w); }
    if (it.slot === 'bottom') {   // where the tee hangs over the jeans, draw the jeans' top a little in, so the tee always covers it
      const top = drapes.find((d) => d.mesh !== mesh && d.mesh.visible && d.mesh.userData.slot === 'top');
      if (top) {
        const T = top.mesh.geometry.attributes.position; let hem = 1e9;
        let cx0 = 0, cz0 = 0; for (const q of neck) { skinnedWorld(q, sv); cx0 += sv.x; cz0 += sv.z; } cx0 /= neck.length; cz0 /= neck.length;
        // the top's hem at the front and back centre only: long sleeves hang lower than the hem (hands on hips) and must not count
        for (let i = 0; i < T.count; i += 3) if (Math.abs(T.getX(i) - cx0) < 0.1) hem = Math.min(hem, T.getY(i));
        let cx = 0, cz = 0; for (const a of neck) { skinnedWorld(a, sv); cx += sv.x; cz += sv.z; } cx /= neck.length; cz /= neck.length;
        for (let i = 0; i < P.count; i++) { const y = P.getY(i), t = Math.min(1, Math.max(0, (y - hem - 0.004) / 0.025)); if (!t) continue;
          // under the top: pull the denim in by up to 3 cm, but never closer to the body than the fitted jeans sit
          const dx = P.getX(i) - cx, dz = P.getZ(i) - cz, r = Math.hypot(dx, dz) || 1; skinnedWorld(i, sv);
          const rFit = Math.hypot(sv.x - cx, sv.z - cz), r2 = Math.max(Math.min(r, rFit - 0.018), r - 0.04 * t * t * (3 - 2 * t)), k = r2 / r;   // hidden under the top, so it may sit close to the skin
          P.setXYZ(i, cx + dx * k, y, cz + dz * k); }
      }
    }
    P.needsUpdate = true; mesh.geometry.computeVertexNormals();
  }; };
  wrapWrite(cloth);
  window.dwBand = band.length;
  // When the body's shape changes (female, height, weight, part sliders), the cloth is made again for the new body:
  // its rest shape becomes the garment's own rest shape moved by the same amount the fitted garment moved.
  const inf = sk.morphTargetInfluences;
  const keyBody = () => (inf ? Array.from(inf).map((x) => x.toFixed(3)).join(',') : '');
  const keyNow = () => keyBody() + '|' + G.size + ',' + G.len;
  shapeKey = keyBody() + '|0,0';   // the cloth was built at the garment's own size: other saved sizes rebuild it on the first step
  let ry0 = 1e9, ry1 = -1e9; for (let i = 1; i < n * 3; i += 3) { ry0 = Math.min(ry0, rest[i]); ry1 = Math.max(ry1, rest[i]); }
  const garmentLen = ry1 - ry0;
  async function rebuildForBody() {
    rig.skeleton.update(); m.updateMatrixWorld(true);
    const A = new Float32Array(n * 3); for (let i = 0; i < n; i++) skinnedWorld(i, v).toArray(A, i * 3);
    const saved = inf ? Array.from(inf) : null; if (inf) for (let k = 1; k < inf.length; k++) inf[k] = 0;
    const Bs = new Float32Array(n * 3); for (let i = 0; i < n; i++) skinnedWorld(i, v).toArray(Bs, i * 3);
    if (saved) for (let k = 0; k < inf.length; k++) inf[k] = saved[k];
    const R = new Float32Array(n * 3); for (let k = 0; k < n * 3; k++) R[k] = rest[k] + (A[k] - Bs[k]);
    { // size and length: the cloth's own shape grows or shrinks; the body-hugging waist or neckline stays where it is
      const sz = sizeFactor(G.size), ln = sz * Math.max(0.15, 1 + G.len / 100 / garmentLen); let cx = 0, cz = 0, top = -1e9;
      for (let i = 0; i < n; i++) { cx += R[3 * i]; cz += R[3 * i + 2]; top = Math.max(top, R[3 * i + 1]); } cx /= n; cz /= n;
      if (sz !== 1 || ln !== 1) for (let i = 0; i < n; i++) { R[3 * i] = cx + (R[3 * i] - cx) * sz; R[3 * i + 1] = top + (R[3 * i + 1] - top) * ln; R[3 * i + 2] = cz + (R[3 * i + 2] - cz) * sz; }
      // a smaller or shorter garment starts already shrunk, so it never starts stretched (that throws the cloth apart)
      shrinkStart(A); }
    if (!dead) drape.removeCloth(cloth); dead = false; revive = false;
    setEdgeRef(R);
    mesh.geometry.attributes.position.array.set(R); mesh.geometry.attributes.position.needsUpdate = true; mesh.updateMatrixWorld(true);
    const st = Float32Array.from(A); if (it.slot === 'top' && it.sleeve !== 'long') tuckUnderHands(st);
    cloth = await drape.addCloth(mesh, { pin: pins, start: { positions: st }, contactRadius: 0.006, material: fabric });
    wrapWrite(cloth); rec.cloth = cloth; drape.placeColliders(); shapeKey = keyNow(); window.dwRebuilds = (window.dwRebuilds || 0) + 1;
  }
  function shrinkStart(A) {   // a smaller or shorter garment starts already shrunk, so it never starts stretched (that throws the cloth apart)
    const sz = sizeFactor(G.size), ln = sz * Math.max(0.15, 1 + G.len / 100 / garmentLen); if (sz >= 1 && ln >= 1) return;
    let ax = 0, az = 0, atop = -1e9; for (let i = 0; i < n; i++) { ax += A[3 * i]; az += A[3 * i + 2]; atop = Math.max(atop, A[3 * i + 1]); } ax /= n; az /= n;
    const s2 = Math.min(1, sz), l2 = Math.min(1, ln);
    for (let i = 0; i < n; i++) { A[3 * i] = ax + (A[3 * i] - ax) * s2; A[3 * i + 1] = atop + (A[3 * i + 1] - atop) * l2; A[3 * i + 2] = az + (A[3 * i + 2] - az) * s2; }
  }
  let rebuilding = false, changedAt = 0;
  sk.visible = false;
  let snap = false;
  const rec = { root: m, mesh, cloth, get busy() { return drapeBusy; },
    step(dt) {
      if (drapeBusy || rebuilding) return false;
      if (dead) {   // fitted garment showing: make the cloth again once the pose has settled and something changed (or it was put back on)
        if (rig.t < 1) { revive = true; return true; }
        if (!revive && keyNow() === shapeKey) return true;
        rebuilding = true; blowTimes.length = 0; rebuildForBody().catch((e) => { window.dwErr = 'rebuild ' + e; }).finally(() => { rebuilding = false; snap = true; });
        return false;
      }
      if (keyNow() !== shapeKey) {   // body shape changed: show the fitted garment while it settles, then remake the cloth
        if (!changedAt) { changedAt = performance.now(); mesh.visible = false; sk.visible = true; }
        if (performance.now() - changedAt < 350) return false;
        changedAt = 0; rebuilding = true; rebuildForBody().catch((e) => { window.dwErr = 'rebuild ' + e; }).finally(() => { rebuilding = false; snap = true; });
        return false;
      }
      changedAt = 0;
      // while the body moves to a new pose, show the skinned tee; once it stands still, start the cloth from there,
      // so hands that come to rest on the tee press it in rather than dragging it along on the way
      if (rig.t < 1) { if (!snap) { snap = true; mesh.visible = false; sk.visible = true; } return false; }
      if (snap) {
        snap = false; rig.skeleton.update(); m.updateMatrixWorld(true);
        const st = new Float32Array(n * 3); for (let i = 0; i < n; i++) skinnedWorld(i, v).toArray(st, i * 3);
        shrinkStart(st); if (it.slot === 'top' && it.sleeve !== 'long') tuckUnderHands(st);
        const w = new Float32Array(cloth.initial.length);
        for (let i = 0; i < n; i++) for (let c = 0; c < 3; c++) w[3 * cloth.vertexMap[i] + c] = st[3 * i + c];
        updateHandsOff(drape);
        cloth.initial = w; cloth.solverStart = cloth.compact(w); cloth.reset(); drape.placeColliders();
        mesh.visible = true; sk.visible = false;
      }
      rig.skeleton.update(); m.updateMatrixWorld(true);
      for (const i of pins) cloth.setPinPosition(i, skinnedWorld(i, v));
      return true;   // ready: the shared step below moves every garment's cloth at once
    },
    resnap() { snap = true; },
    item: it, setStiff() { applyStiff(); },
    // a point far from where the fitted garment says it should be means the cloth went wrong: start it again
    worstPoint() { rig.skeleton.update(); m.updateMatrixWorld(true); const P = mesh.geometry.attributes.position; let worst = 0, wi = -1;
      for (let i = 0; i < n; i++) { skinnedWorld(i, v); const d = Math.hypot(P.getX(i) - v.x, P.getY(i) - v.y, P.getZ(i) - v.z); if (d > worst) { worst = d; wi = i; } }
      return { worst, wi, pinned: pins.includes(wi), at: [P.getX(wi), P.getY(wi), P.getZ(wi)], fit: [v.x, v.y, v.z], bind: [bp.getX(wi), bp.getY(wi), bp.getZ(wi)], pins: pins.length }; },
    strayed() { rig.skeleton.update(); m.updateMatrixWorld(true); const P = mesh.geometry.attributes.position; let worst = 0;
      for (let i = 0; i < n; i += 5) { skinnedWorld(i, v); worst = Math.max(worst, Math.hypot(P.getX(i) - v.x, P.getY(i) - v.y, P.getZ(i) - v.z)); } return worst; },
    off() { mesh.visible = false; sk.visible = true; if (!dead) { dead = true; try { drape.removeCloth(cloth); } catch (e) {} } revive = true; },   // taken off: its cloth leaves the simulation
    on() { revive = true; } };
  m.userData.drape = rec; drapes.push(rec); window.dwDrape = rec; (window.dwDrapes ||= {})[it.slot] = rec;
  // the tee is drawn over the jeans wherever both are, so it always reads as worn on top
  const meshes = drapes.map((d) => d.mesh).sort((a, b) => (a.userData.slot === 'bottom' ? -1 : 1) - (b.userData.slot === 'bottom' ? -1 : 1));
  if (meshes.length > 1) layerGarments(meshes);
}
let strayCount = 0;
function stepDrapes(dt) {
  if (!drapes.length || drapeBusy || !drapeEngine) return;
  let ready = true; for (const d of drapes) if (!d.step(dt)) ready = false;
  if (!ready) return;
  drapeBusy = true; const t0 = performance.now();
  drapeEngine.then((drape) => drape.step(Math.min(dt, 1 / 30))).finally(() => { drapeBusy = false;
    // if a cloth ever flies apart (it can on the first step after a big pose change), start it again from the body
    if (++strayCount % 5 === 0) for (const d of drapes) { if (!d.mesh.visible) continue; const far = d.strayed(); window.dwStray = far;
      const G = d.item ? gset(d.item.id) : { size: 0, len: 0 };   // a bigger or longer garment sits further from its fitted shape
      if (!(far < 0.65 + 0.08 * Math.abs(G.size) + 0.015 * Math.abs(G.len))) { /* a dragging hem can trail 35 cm behind the foot: that's fine */ d.resnap(); window.dwResnaps = (window.dwResnaps || 0) + 1; } } const ms = performance.now() - t0; window.dwStepMs = window.dwStepMs ? window.dwStepMs * 0.9 + ms * 0.1 : ms; });
}

/* ---------- three-simplecloth on a worn garment ---------- */
// The tee becomes cloth with the library: its shoulders and collar follow the body (white in the mask), the cloth frees up
// towards the hem (red), and spheres stuck to the bones (torso, arms, hands) push it out.
let tcol = null;
async function clothOn(m, it) {
  if (m.userData.cloth) { if (!cloths.includes(m.userData.cloth)) { cloths.push(m.userData.cloth); scene.add(m.userData.cloth.colliders); } return; }
  const tee = m.userData.skinnedAll.find((sk) => sk.name === it.id) || m.userData.skinnedAll[0];
  const g = tee.geometry, P = g.attributes.position, n = P.count;
  // bake the body-follow offsets (morph targets) into the points, since the cloth reads plain skinned points
  const bind = Float32Array.from(P.array), MA = g.morphAttributes.position.map((a) => a.array), tdict = { ...tee.morphTargetDictionary }, names = Object.keys(tdict);
  const bake = (dict, inf) => {
    const pa = P.array; pa.set(bind);
    names.forEach((k, t) => { const w = k === 'fit_base' ? 1 : (dict && dict[k] !== undefined ? inf[dict[k]] : 0); if (!w) return; const a = MA[tdict[k]]; for (let i = 0; i < pa.length; i++) pa[i] += w * a[i]; });
    P.needsUpdate = true;
  };
  bake(morphMesh.morphTargetDictionary, morphMesh.morphTargetInfluences);
  g.morphAttributes = {}; tee.morphTargetInfluences = undefined; tee.morphTargetDictionary = undefined; tee.userData.bake = bake;
  // mask: green = 1 follows the body, 0 is free cloth
  const PINMIN = +(localStorage.getItem('dw-pinmin') || 0.5);
  let top = -1e9; for (let i = 0; i < n; i++) top = Math.max(top, bind[i * 3 + 1]);
  const col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const drop = top - bind[i * 3 + 1]; const t = Math.min(1, Math.max(0, 1 - (drop - 0.03) / 0.5)); const f = PINMIN + (1 - PINMIN) * t * t; col[i * 3] = 1; col[i * 3 + 1] = f; col[i * 3 + 2] = f; }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  // colliders: spheres placed at the bind pose, carried by their bone into the current pose
  if (!tcol) tcol = await fetch(bust('data/tee_colliders.json')).then((r) => r.json());
  const rig = rigs[data.rigMorph].value, group = new THREE.Group(); group.name = 'cloth-colliders';
  scene.add(group);
  const Mb = new THREE.Matrix4();
  for (const [bone, x, y, z, rad] of tcol) {
    const i = rig.r.bones.indexOf(bone); if (i < 0) continue;
    const o = new THREE.Object3D(); Mb.multiplyMatrices(rig.G[i], rig.Bi[i]);
    o.position.set(x, y, z).applyMatrix4(Mb); o.scale.setScalar(rad); o.userData.stickto = bone; group.add(o);
  }
  group.updateMatrixWorld(true);
  tee.frustumCulled = false;
  const cloth = SimpleCloth.onSkinnedMesh(tee, renderer, { collidersRoot: group, stiffness: 0.85, dampening: 0.94, colliderRadiusMultiplier: 0.95,
    windPerSecond: new THREE.Vector3(0, 0, 0), gravityPerSecond: new THREE.Vector3(0, -9.8, 0),
    // keep the fabric's own smooth shading and normal map; the library's per-face normals made the tee look blotchy
    updateMaterial: (base, posNode) => { const mt = new MeshStandardNodeMaterial({ side: THREE.DoubleSide, map: base.map, normalMap: base.normalMap,
      normalScale: base.normalScale, roughness: base.roughness, metalness: base.metalness, color: base.color }); mt.positionNode = posNode; return mt; } });
  const rec = { root: m, cloth, colliders: group }; m.userData.cloth = rec; cloths.push(rec);
  window.dwCloth = rec;
}

// Garments are draped on the first body (v1). To follow the adjustable body, each garment vertex is moved by the
// difference between v1 and body v2 at its nearest body points, plus each body slider's own change there.
// The file holds, per garment vertex, 4 v1 vertex indices, the 4 matching body-v2 vertex indices, then 4 weights (0-255).
function addFitTargets(g, n, buf, v1root, N = n, off = 0) {
  let v1 = null; v1root.traverse((o) => { if (o.isMesh && !v1) v1 = o; });
  const P1 = v1.geometry.attributes.position, bg = morphMesh.geometry, P2 = bg.attributes.position;
  const a = new Uint16Array(buf.slice(off * 8, (off + n) * 8)), b = new Uint16Array(buf.slice(N * 8 + off * 8, N * 8 + (off + n) * 8)), w = new Uint8Array(buf, N * 16 + off * 4, n * 4);
  const names = Object.entries(morphMesh.morphTargetDictionary).sort((x, y) => x[1] - y[1]).map(([k]) => k);
  const base = new Float32Array(n * 3), targets = names.map(() => new Float32Array(n * 3));
  const D = names.map((k) => bg.morphAttributes.position[morphMesh.morphTargetDictionary[k]]);
  for (let i = 0; i < n; i++) for (let k = 0; k < 4; k++) {
    const wt = w[i * 4 + k] / 255; if (!wt) continue;
    const ia = a[i * 4 + k], ib = b[i * 4 + k];
    base[i * 3] += wt * (P2.getX(ib) - P1.getX(ia)); base[i * 3 + 1] += wt * (P2.getY(ib) - P1.getY(ia)); base[i * 3 + 2] += wt * (P2.getZ(ib) - P1.getZ(ia));
    for (let t = 0; t < D.length; t++) { const d = D[t], T = targets[t]; T[i * 3] += wt * d.getX(ib); T[i * 3 + 1] += wt * d.getY(ib); T[i * 3 + 2] += wt * d.getZ(ib); }
  }
  g.morphTargetsRelative = true;
  g.morphAttributes.position = [base, ...targets].map((x) => new THREE.Float32BufferAttribute(x, 3));
  return ['fit_base', ...names];
}

async function wear(slot) {
  const id = state[slot];
  if (worn[slot]) { const k = sims.findIndex((q) => q.root === worn[slot]); if (k >= 0) sims.splice(k, 1);
    const kc = cloths.findIndex((q) => q.root === worn[slot]); if (kc >= 0) { scene.remove(cloths[kc].colliders); cloths.splice(kc, 1); }
    const kd = drapes.findIndex((q) => q.root === worn[slot]); if (kd >= 0) { drapes[kd].off(); drapes.splice(kd, 1); }
    scene.remove(worn[slot]); worn[slot] = null; }
  const it = data.items.find((x) => x.id === id);
  if (!it || !it.model) return;
  $('loading').hidden = false; $('loading').textContent = `Loading ${it.name}…`;
  try {
    const m = await load(it.model);
    let fitted = false;
    try {
      await ensureMorph(); const v1 = await load(data.body);
      let live = !!m.userData.sim;
      if (live && !sims.includes(m.userData.sim)) sims.push(m.userData.sim);
      if (it.sim && !m.userData.sim && !m.userData.skinned) { try { await attachSim(m, it, v1); live = true; } catch (e) { console.warn('live cloth', e); } }
      if (!live && !m.userData.sim) await skinModel(m, it.model.replace(/\.glb$/, '.skin.bin'), data.rigMorph, { fitUrl: it.model.replace(/\.glb$/, '.fit.bin'), v1 });
      if (it.cloth === 'simplecloth') { await rendererReady; try { await clothOn(m, it); } catch (e) { console.warn('simplecloth', e); } }
      if (it.cloth === 'nedo') { await rendererReady; try { await nedoOn(m, it); } catch (e) { console.warn('nedo', e); window.dwErr = String(e && e.stack || e); } }
      fitted = true;
    } catch (e) { console.warn('garment fit', e); }
    if (!fitted && !m.userData.skinned) { try { await skinModel(m, it.model.replace(/\.glb$/, '.skin.bin'), data.rig); } catch (e) {} }
    if (state[slot] === id) { worn[slot] = m; scene.add(m); showBodies(); applyWidths(); }
  } catch (e) { console.error('wear', e); window.dwErr = String(e && e.stack || e); $('loading').textContent = 'Could not load this 3D garment.'; return; }
  $('loading').hidden = true;
  updateNote(); renderFit(); paintGarment(slot);
}
// ---------- size, length, stiffness and colour of each worn garment ----------
// The garment's own colours: a few main colours found in its texture (for the jeans, the denim blue and the pinstripe white).
// Each can be changed on its own; light and dark within each colour (weave, seams, shading) are kept.
const palCache = new Map();
const toLin = (c) => (c / 255) ** 2.2, toHex = (rgb) => '#' + rgb.map((v) => Math.round(255 * Math.min(1, Math.max(0, v)) ** (1 / 2.2)).toString(16).padStart(2, '0')).join('');
function texPixels(tex) {
  let base = palCache.get(tex); if (base) return base;
  const img = tex.image; if (!img || !img.width) return null;
  const W = Math.min(2048, img.width), H = Math.round(img.height * W / img.width);
  const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(img, 0, 0, W, H);
  const d = x.getImageData(0, 0, W, H).data, N = W * H, pix = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) { pix[3 * i] = toLin(d[4 * i]); pix[3 * i + 1] = toLin(d[4 * i + 1]); pix[3 * i + 2] = toLin(d[4 * i + 2]); }
  // brightness against the neighbourhood, so a thin white stripe stands apart from the blue around it whatever the shading
  const B = 16, gw = Math.ceil(W / B), gh = Math.ceil(H / B), grid = new Float32Array(gw * gh), cnt = new Float32Array(gw * gh), rel = new Float32Array(N);
  const lum = (i) => 0.2126 * pix[3 * i] + 0.7152 * pix[3 * i + 1] + 0.0722 * pix[3 * i + 2];
  for (let y = 0; y < H; y++) for (let x0 = 0; x0 < W; x0++) { const gi = Math.floor(y / B) * gw + Math.floor(x0 / B); grid[gi] += lum(y * W + x0); cnt[gi]++; }
  for (let i = 0; i < gw * gh; i++) grid[i] /= Math.max(1, cnt[i]);
  for (let y = 0; y < H; y++) { const gy = Math.min(gh - 1.001, Math.max(0, y / B - 0.5)), y0 = Math.floor(gy), fy = gy - y0;
    for (let x0 = 0; x0 < W; x0++) { const gx = Math.min(gw - 1.001, Math.max(0, x0 / B - 0.5)), x1 = Math.floor(gx), fx = gx - x1;
      const m = (grid[y0 * gw + x1] * (1 - fx) + grid[y0 * gw + x1 + 1] * fx) * (1 - fy) + (grid[(y0 + 1) * gw + x1] * (1 - fx) + grid[(y0 + 1) * gw + x1 + 1] * fx) * fy;
      rel[y * W + x0] = Math.log((lum(y * W + x0) + 1e-4) / (m + 1e-4)); } }
  base = { W, H, N, pix, rel }; palCache.set(tex, base); return base;
}
function paletteOf(tex) {
  const b = texPixels(tex); if (!b) return null; if (b.pal) return b.pal;
  // k-means on a sample, in a space where light and dark of one colour stay close (chroma) but white and blue separate
  const feat = (r, g, bl, rl) => { const l = 0.2126 * r + 0.7152 * g + 0.0722 * bl + 1e-4; return [r / l * 0.6, g / l * 0.6, bl / l * 0.6, rl * 1.6]; };
  const S = []; const step = Math.max(1, Math.floor(b.N / 30000)); for (let i = 0; i < b.N; i += step) S.push(feat(b.pix[3 * i], b.pix[3 * i + 1], b.pix[3 * i + 2], b.rel[i]).concat([i]));
  S.sort((p, q) => p[3] - q[3]);
  let k = 3, C = [0.04, 0.5, 0.97].map((q) => S[Math.floor(q * (S.length - 1))].slice(0, 4));
  const asg = new Int32Array(S.length);
  for (let it = 0; it < 12; it++) {
    for (let i = 0; i < S.length; i++) { let bi = 0, bd = 1e9; for (let j = 0; j < k; j++) { let dd = 0; for (let t = 0; t < 4; t++) dd += (S[i][t] - C[j][t]) ** 2; if (dd < bd) { bd = dd; bi = j; } } asg[i] = bi; }
    const sum = C.map(() => [0, 0, 0, 0, 0]); for (let i = 0; i < S.length; i++) { const z = sum[asg[i]]; for (let t = 0; t < 4; t++) z[t] += S[i][t]; z[4]++; }
    C = sum.map((z, j) => z[4] ? z.slice(0, 4).map((v) => v / z[4]) : C[j]);
  }
  // each group's colour as it looks: the lighter part of a light group (a stripe), the darker part of a dark group (a seam)
  const groups = C.map((c) => ({ c, idx: [] })); for (let i = 0; i < S.length; i++) groups[asg[i]].idx.push(S[i][4]);
  const L = (p) => 0.2126 * b.pix[3 * p] + 0.7152 * b.pix[3 * p + 1] + 0.0722 * b.pix[3 * p + 2];
  for (const g of groups) { g.n = g.idx.length; if (!g.n) continue; g.idx.sort((p, q) => L(p) - L(q));
    const part = g.c[3] > 0.45 ? g.idx.slice(Math.floor(g.idx.length * 0.75)) : g.c[3] < -0.45 ? g.idx.slice(0, Math.max(1, g.idx.length >> 2)) : g.idx;
    g.rgb = [0, 1, 2].map((t) => part.reduce((acc, p) => acc + b.pix[3 * p + t], 0) / part.length); g.hex = toHex(g.rgb); }
  // colours that look alike on screen become one swatch; tiny ones are dropped
  const kept = [], d255 = (x, y) => Math.hypot(...[1, 3, 5].map((k) => parseInt(x.slice(k, k + 2), 16) - parseInt(y.slice(k, k + 2), 16)));
  for (const g of groups.filter((q) => q.n > S.length * 0.02).sort((p, q) => q.n - p.n)) {
    const near = kept.find((h) => d255(h.hex, g.hex) < 30); if (near) { near.fs.push(g.c); near.n += g.n; } else kept.push({ fs: [g.c], n: g.n, rgb: g.rgb, hex: g.hex }); }
  const pal = kept.slice(0, 4).map((g) => ({ fs: g.fs, rgb: g.rgb, hex: g.hex, L: 0.2126 * g.rgb[0] + 0.7152 * g.rgb[1] + 0.0722 * g.rgb[2] }));
  b.pal = pal; b.feat = feat; b.dbg = groups.map((g) => [g.n, g.c.map((v) => +v.toFixed(2)), g.hex]); return pal;
}
function recolorTexture(tex, pal, colors) {
  const b = texPixels(tex); if (!b) return tex; const feat = b.feat || paletteOf(tex) && b.feat;
  const tgt = pal.map((p, j) => colors[j] ? [1, 3, 5].map((k) => toLin(parseInt(colors[j].slice(k, k + 2), 16))) : null);
  const c = document.createElement('canvas'); c.width = b.W; c.height = b.H; const x = c.getContext('2d'); const out = x.createImageData(b.W, b.H), o = out.data;
  const w = new Float32Array(pal.length);
  for (let i = 0; i < b.N; i++) {
    const r = b.pix[3 * i], g = b.pix[3 * i + 1], bl = b.pix[3 * i + 2], f = feat(r, g, bl, b.rel[i]), l = 0.2126 * r + 0.7152 * g + 0.0722 * bl;
    let ws = 0; for (let j = 0; j < pal.length; j++) { w[j] = 0; for (const c of pal[j].fs) { let dd = 0; for (let t = 0; t < 4; t++) dd += (f[t] - c[t]) ** 2; w[j] += Math.exp(-dd / 0.02); } ws += w[j]; }
    let R = 0, G2 = 0, B = 0; if (ws <= 1e-6) { R = r; G2 = g; B = bl; }   // a colour unlike any of the main ones (a label) stays as it is
    for (let j = 0; j < pal.length; j++) { const ww = ws > 1e-6 ? w[j] / ws : 0; if (!ww) continue; const tc = tgt[j];
      if (!tc) { R += ww * r; G2 += ww * g; B += ww * bl; continue; }
      const t = l / Math.max(pal[j].L, 1e-4), lift = (v) => t <= 1 ? v * t : v + (1 - v) * Math.min(1, (t - 1) / 2.2);
      R += ww * lift(tc[0]); G2 += ww * lift(tc[1]); B += ww * lift(tc[2]); }
    o[4 * i] = 255 * Math.min(1, R) ** (1 / 2.2); o[4 * i + 1] = 255 * Math.min(1, G2) ** (1 / 2.2); o[4 * i + 2] = 255 * Math.min(1, B) ** (1 / 2.2); o[4 * i + 3] = 255;
  }
  x.putImageData(out, 0, 0);
  const t2 = new THREE.CanvasTexture(c); t2.flipY = tex.flipY; t2.colorSpace = tex.colorSpace; t2.wrapS = tex.wrapS; t2.wrapT = tex.wrapT; t2.anisotropy = 8;
  t2.channel = tex.channel; t2.needsUpdate = true; return t2;
}
window.dwPalette = (slot) => { const t = mainTexture(slot); paletteOf(t); return palCache.get(t).dbg; };
function mainTexture(slot) { const m = worn[slot]; if (!m) return null; const d = m.userData.drape; const mat = d ? d.mesh.material : null;
  let t = mat && (mat.userData.map0 || mat.map); if (!t) m.traverse((o) => { if (!t && o.isMesh && o.material && (o.material.userData.map0 || o.material.map)) t = o.material.userData.map0 || o.material.map; }); return t; }
function paintGarment(slot) {
  const m = worn[slot]; if (!m) return; const it = data.items.find((x) => x.id === state[slot]); if (!it) return; const G = gset(it.id);
  const main = mainTexture(slot); const pal = main && paletteOf(main); if (!pal) return;
  const colors = G.colors || [], any = colors.some(Boolean);
  const meshes = []; m.traverse((o) => { if (o.isMesh) meshes.push(o); }); const d = m.userData.drape; if (d) meshes.push(d.mesh);
  const made = new Map();
  for (const o of meshes) { const mat = o.material; if (!mat || !(mat.map || mat.userData.map0)) continue;
    if (!mat.userData.map0) mat.userData.map0 = mat.map; const t0 = mat.userData.map0;
    let t = any ? made.get(t0) : t0; if (!t) { t = recolorTexture(t0, pal, colors); made.set(t0, t); }
    if (mat.map && mat.map !== t0 && mat.map !== t && !made.has(mat.map)) mat.map.dispose();
    mat.map = t; mat.needsUpdate = true; }
}
// Size in garment sizes (each about 5% around), length in cm, stiffness in steps (each step x1.4). The sliders cover the usual
// range and widen as you go; the box beside each takes any number.
const FITS = [
  { k: 'size', label: 'Size', min: -3, max: 3, step: 1, unit: '' },
  { k: 'len', label: 'Length', min: -15, max: 15, step: 1, unit: 'cm' },
  { k: 'stiff', label: 'Stiffness', min: -4, max: 4, step: 0.5, unit: '' },
];
const colourName = (p, pal) => { const main = pal[0]; if (p === main) return 'Main colour'; return p.L > main.L ? 'Light details' : 'Dark details'; };
function fitRange(f, v) { const w = Math.max(f.max, Math.ceil(Math.abs(v) * 1.5)); return [-w, w]; }
function renderFit() {
  const box = $('garmentfit'); if (!box) return; let html = '';
  for (const slot of ['top', 'bottom']) { const it = data.items.find((x) => x.id === state[slot]); if (!it || it.cloth !== 'nedo') continue; const G = gset(it.id);
    html += `<div class="gfit" data-id="${it.id}" data-slot="${slot}"><h2>${it.name.replace(/[<>&]/g, '')}</h2>`;
    for (const f of FITS) { const [lo, hi] = fitRange(f, G[f.k]);
      html += `<div class="sl fitrow"><label for="gf-${it.id}-${f.k}">${f.label}</label><input type="range" id="gf-${it.id}-${f.k}" data-k="${f.k}" min="${lo}" max="${hi}" step="${f.step}" value="${G[f.k]}"><span class="num"><input type="number" data-k="${f.k}" step="${f.step}" value="${G[f.k]}" aria-label="${f.label}${f.unit ? ' in ' + f.unit : ''}">${f.unit ? `<small>${f.unit}</small>` : ''}</span><button class="rs" data-k="${f.k}" aria-label="Reset ${f.label.toLowerCase()}" title="Reset ${f.label.toLowerCase()}" ${G[f.k] ? '' : 'disabled'}>↺</button></div>`; }
    const tex = mainTexture(slot), pal = tex ? paletteOf(tex) || [] : [], cols = G.colors || [];
    pal.forEach((p, j) => { const nm = colourName(p, pal);
      html += `<div class="sl colour"><label for="gf-${it.id}-c${j}">${nm}</label><input type="color" id="gf-${it.id}-c${j}" data-k="colors" data-j="${j}" value="${cols[j] || p.hex}"><output>${cols[j] ? 'Changed' : 'Original'}</output><button class="rs" data-k="colors" data-j="${j}" aria-label="Back to the original ${nm.toLowerCase()}" title="Back to the original ${nm.toLowerCase()}" ${cols[j] ? '' : 'disabled'}>↺</button></div>`; });
    html += `</div>`; }
  box.innerHTML = html; box.hidden = !html;
}
function fitChanged(el, value) {
  const card = el.closest('.gfit'); const id = card.dataset.id, slot = card.dataset.slot, k = el.dataset.k, G = gset(id);
  const row = el.closest('.sl'), f = FITS.find((q) => q.k === k);
  if (k === 'colors') { const j = +el.dataset.j; G.colors ||= []; G.colors[j] = value || null;
    if (!value) { const tex = mainTexture(slot), pal = tex && paletteOf(tex); row.querySelector('input').value = pal ? pal[j].hex : '#808080'; }
    row.querySelector('output').textContent = value ? 'Changed' : 'Original'; row.querySelector('.rs').disabled = !value; }
  else { const v = Number(value); if (!Number.isFinite(v)) return; G[k] = v;
    const rng = row.querySelector('input[type=range]'), num = row.querySelector('input[type=number]'), [lo, hi] = fitRange(f, v);
    if (+rng.max < hi) { rng.min = lo; rng.max = hi; } if (el !== rng) rng.value = v; if (el !== num) num.value = v;
    row.querySelector('.rs').disabled = !v; }
  saveGfit();
  if (k === 'stiff') { const d = worn[slot]?.userData.drape; if (d) d.setStiff(); }
  if (k === 'colors') { clearTimeout(fitChanged.t); fitChanged.t = setTimeout(() => paintGarment(slot), 150); }
  // size and length: the cloth remakes itself for the new shape a moment after the slider stops
}
$('garmentfit')?.addEventListener('input', (e) => { if (e.target.dataset.k && e.target.value !== '') fitChanged(e.target, e.target.value); });
$('garmentfit')?.addEventListener('click', (e) => { const b = e.target.closest('.rs'); if (!b) return; const k = b.dataset.k, row = b.closest('.sl'), inp = row.querySelector('input');
  if (k === 'colors') fitChanged(b, null); else { inp.value = 0; fitChanged(inp, 0); } });
function updateNote() {
  const drafts = ['top', 'bottom'].map((s) => data.items.find((x) => x.id === state[s])).filter((x) => x && x.status3d === 'draft');
  $('fitnote').textContent = drafts.length ? `${drafts.map((d) => d.name).join(', ')}: first draft, the drape is still being fixed.` : '';
}
const VIEWS = { front: [0, 1.15, 4.45], side: [4.45, 1.15, 0], back: [0, 1.15, -4.45] };
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => {
  camera.position.set(...VIEWS[b.dataset.view]); controls.target.set(0, 0.84, 0); controls.update();
}));
$('showbody').addEventListener('change', () => showBodies());


/* ---------- body sliders ---------- */
let morphBody = null, morphMesh = null, morphInfo = null, mode = 'try';
/* ---------- hair: thousands of separate curly strands over a dark scalp layer (style from the body videos) ---------- */
let hairMesh = null, hairPlan = null;
function morphedPos(g, inf, i, out) {
  const P = g.attributes.position; out.fromBufferAttribute(P, i);
  const M = g.morphAttributes.position; if (!M) return out;
  for (let t = 0; t < M.length; t++) { const w = inf[t]; if (w) { out.x += M[t].getX(i) * w; out.y += M[t].getY(i) * w; out.z += M[t].getZ(i) * w; } }
  return out;
}
const HAIR_SEG = 14;
function placeHair() {
  if (!hairMesh || !hairPlan) return;
  const { scalp, faces, st, tt, center } = hairPlan, g = morphMesh.geometry, inf = morphMesh.morphTargetInfluences;
  const v = new THREE.Vector3(), P = new Map(), N = new Map();
  for (const i of scalp) { morphedPos(g, inf, i, v); P.set(i, v.clone()); N.set(i, new THREE.Vector3()); }
  const a = new THREE.Vector3(), b = new THREE.Vector3();
  for (const [i, j, k] of faces) { a.subVectors(P.get(j), P.get(i)); b.subVectors(P.get(k), P.get(i)); const n = a.cross(b); N.get(i).add(n); N.get(j).add(n); N.get(k).add(n); }
  for (const n of N.values()) n.normalize();
  const arr = hairMesh.geometry.attributes.position.array; let o = 0;
  for (const i of scalp) { const p = P.get(i), n = N.get(i), th = 0.002 + 0.006 * tt.get(i); arr[o++] = p.x + n.x * th; arr[o++] = p.y + n.y * th; arr[o++] = p.z + n.z * th; }
  const root = new THREE.Vector3(), n = new THREE.Vector3(), gdir = new THREE.Vector3(), u = new THREE.Vector3(), w = new THREE.Vector3(), down = new THREE.Vector3(0, -1, 0);
  const pts = Array.from({ length: HAIR_SEG + 1 }, () => new THREE.Vector3()), tan = new THREE.Vector3(), side = new THREE.Vector3(), radial = new THREE.Vector3();
  const S = st.count;
  for (let q = 0; q < S; q++) {
    const f = faces[st.face[q]], b0 = st.b0[q], b1 = st.b1[q], b2 = 1 - b0 - b1;
    root.set(0, 0, 0).addScaledVector(P.get(f[0]), b0).addScaledVector(P.get(f[1]), b1).addScaledVector(P.get(f[2]), b2);
    n.set(0, 0, 0).addScaledVector(N.get(f[0]), b0).addScaledVector(N.get(f[1]), b1).addScaledVector(N.get(f[2]), b2).normalize();
    radial.set(root.x - center.x, 0, root.z - center.z).normalize();
    // grows out of the scalp, leaning with the head's shape: up and forward on top, down on the sides and back
    gdir.copy(n).multiplyScalar(st.lift[q]).addScaledVector(radial, 0.35).addScaledVector(down, st.fall[q]);
    gdir.x += st.jx[q]; gdir.z += st.jz[q]; gdir.normalize();
    u.crossVectors(gdir, Math.abs(gdir.y) < 0.9 ? down : radial).normalize(); w.crossVectors(gdir, u);
    // each strand belongs to a curl: it starts a few mm from the curl's centre and gathers in towards it along the way
    const sx = st.ox[q], sy = st.oy[q];
    root.addScaledVector(u, sx).addScaledVector(w, sy);
    const L = st.len[q], R = st.rad[q], turns = st.turns[q], ph = st.ph[q];
    for (let k = 0; k <= HAIR_SEG; k++) {
      const s = k / HAIR_SEG, e = s * s * (3 - 2 * s), ang = ph + s * turns * 6.2832, rr = R * Math.min(1, s * 2.2), gather = 1 - 0.75 * Math.min(1, s * 2);
      pts[k].copy(root).addScaledVector(u, -sx * (1 - gather)).addScaledVector(w, -sy * (1 - gather))
        .addScaledVector(gdir, L * s).addScaledVector(down, L * 0.45 * s * s * st.fall[q]).addScaledVector(n, 0.0012 + 0.003 * e)
        .addScaledVector(u, Math.cos(ang) * rr).addScaledVector(w, Math.sin(ang) * rr);
    }
    for (let k = 0; k <= HAIR_SEG; k++) {
      tan.subVectors(pts[Math.min(k + 1, HAIR_SEG)], pts[Math.max(k - 1, 0)]).normalize();
      side.crossVectors(tan, n); if (side.lengthSq() < 1e-8) side.copy(u); side.normalize();
      const hw = st.wid[q] * (1 - 0.6 * k / HAIR_SEG);
      const p = pts[k];
      arr[o++] = p.x - side.x * hw; arr[o++] = p.y - side.y * hw; arr[o++] = p.z - side.z * hw;
      arr[o++] = p.x + side.x * hw; arr[o++] = p.y + side.y * hw; arr[o++] = p.z + side.z * hw;
    }
  }
  hairMesh.geometry.attributes.position.needsUpdate = true; hairMesh.geometry.computeVertexNormals(); hairMesh.geometry.computeBoundingSphere();
}

// Mannequin head: no hair, and the face smoothed into a plain, even shape (no eyes, nose, lips or ears)
function blankFace() {
  const rig = rigs[data.rigMorph] && rigs[data.rigMorph].value; if (!rig || !morphMesh) return;
  const headBones = new Set(rig.r.bones.map((b, i) => (/^(head|eye)/.test(b) ? i : -1)).filter((i) => i >= 0));
  morphBody.traverse((o) => { if (o.isMesh && o !== morphMesh && o.name !== 'hair') o.visible = false; });   // eyes, teeth and the like
  const g = morphMesh.geometry, P = g.attributes.position, SI = g.attributes.skinIndex, SW = g.attributes.skinWeight, n = P.count;
  const w = new Float32Array(n); for (let i = 0; i < n; i++) { let x = 0; for (let k = 0; k < 4; k++) if (headBones.has(SI.getComponent(i, k))) x += SW.getComponent(i, k); w[i] = x; }
  const key = (i) => `${Math.round(P.getX(i) * 1e5)},${Math.round(P.getY(i) * 1e5)},${Math.round(P.getZ(i) * 1e5)}`, id = new Map(), wv = new Int32Array(n);
  for (let i = 0; i < n; i++) { const k = key(i); if (!id.has(k)) id.set(k, i); wv[i] = id.get(k); }
  const sel = []; for (let i = 0; i < n; i++) if (wv[i] === i && w[i] > 0.05) sel.push(i);
  const selSet = new Set(sel), ix = g.index.array;
  // A mannequin head built from the head's own measurements: a rounded skull blended into a tapered jaw and chin, with a
  // smooth face (no eyes, nose, mouth or ears). It is built for the base body and again for every body-shape setting
  // (female, height, weight and the part sliders), so the head keeps a clean shape whatever the settings are.
  const shell = (get) => {
    const core = sel.filter((i) => w[i] > 0.95).map(get);
    const ext = (pts, k) => { let lo = 1e9, hi = -1e9; for (const q of pts) { lo = Math.min(lo, q[k]); hi = Math.max(hi, q[k]); } return [lo, hi]; };
    const [ymin, ymax] = ext(core, 1), H = ymax - ymin;
    const band = (a, b) => core.filter((q) => q[1] > ymin + a * H && q[1] < ymin + b * H);
    const [xl, xr] = ext(band(0.62, 0.8), 0), cx = (xl + xr) / 2, Wd = xr - xl;
    const [zb, zf] = ext(band(0.62, 0.75), 2), D = zf - zb;
    const [jl, jr] = ext(band(0.08, 0.2), 0), JW = jr - jl;
    const [, chinZ] = ext(band(0.02, 0.12), 2);
    const ell = (p, c, r) => { const x = (p[0] - c[0]) / r[0], y = (p[1] - c[1]) / r[1], z = (p[2] - c[2]) / r[2]; return (Math.hypot(x, y, z) - 1) * Math.min(r[0], r[1], r[2]); };
    const skullC = [cx, ymin + 0.6 * H, zb + 0.5 * D], skullR = [Wd / 2, 0.42 * H, 0.5 * D];
    const jawC = [cx, ymin + 0.27 * H, zb + 0.56 * D], jawR = [JW / 2, 0.29 * H, 0.42 * D];
    const cr = 0.11 * H, chinC = [cx, ymin + 0.09 * H, chinZ - 0.028 * H / 0.232], chinR = [cr, cr * 1.23, cr];
    const smin = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; };
    const sdf = (p) => smin(smin(ell(p, skullC, skullR), ell(p, jawC, jawR), 0.04), ell(p, chinC, chinR), 0.035);
    const C0 = [cx, ymin + 0.5 * H, zb + 0.5 * D];
    const surfR = (d) => { let lo = 0, hi = 0.4; for (let it = 0; it < 26; it++) { const m = (lo + hi) / 2; (sdf([C0[0] + d[0] * m, C0[1] + d[1] * m, C0[2] + d[2] * m]) < 0 ? (lo = m) : (hi = m)); } return lo; };
    const out = new Map();
    for (const i of sel) { const q = get(i), d = [q[0] - C0[0], q[1] - C0[1], q[2] - C0[2]], r = Math.hypot(...d) || 1e-6; d[0] /= r; d[1] /= r; d[2] /= r;
      const R = surfR(d), f = Math.min(1, Math.max(0, (w[i] - 0.35) / 0.55)), rr = r + (R - r) * f; out.set(i, [C0[0] + d[0] * rr, C0[1] + d[1] * rr, C0[2] + d[2] * rr]); }
    return { out, C0, H, Wd, D, JW };
  };
  const baseGet = (i) => [P.getX(i), P.getY(i), P.getZ(i)];
  const base = shell(baseGet);
  // inner surfaces (mouth, eyelid backs) face the head's centre: leave them out, so only the outer shell shows
  const C0 = base.C0, drop = new Set();
  for (let t = 0; t < ix.length; t += 3) { const a = wv[ix[t]], b = wv[ix[t + 1]], c2 = wv[ix[t + 2]];
    if (!(selSet.has(a) && selSet.has(b) && selSet.has(c2)) || w[a] < 0.9 || w[b] < 0.9 || w[c2] < 0.9) continue;
    const A = baseGet(a), B = baseGet(b), Cc = baseGet(c2), u1 = [B[0] - A[0], B[1] - A[1], B[2] - A[2]], u2 = [Cc[0] - A[0], Cc[1] - A[1], Cc[2] - A[2]];
    const nrm = [u1[1] * u2[2] - u1[2] * u2[1], u1[2] * u2[0] - u1[0] * u2[2], u1[0] * u2[1] - u1[1] * u2[0]], m = [(A[0] + B[0] + Cc[0]) / 3 - C0[0], (A[1] + B[1] + Cc[1]) / 3 - C0[1], (A[2] + B[2] + Cc[2]) / 3 - C0[2]];
    if (nrm[0] * m[0] + nrm[1] * m[1] + nrm[2] * m[2] < 0) drop.add(t); }
  // every body-shape setting: its own mannequin head, stored as that setting's change from the base head
  const M = g.morphAttributes.position || [];
  const members = new Map(); for (let i = 0; i < n; i++) if (selSet.has(wv[i])) (members.get(wv[i]) || members.set(wv[i], []).get(wv[i])).push(i);
  let reshaped = 0;
  for (const att of M) {
    let moves = false; for (const i of sel) if (Math.abs(att.getX(i)) + Math.abs(att.getY(i)) + Math.abs(att.getZ(i)) > 1e-5) { moves = true; break; }
    if (!moves) continue;
    const sh = shell((i) => [P.getX(i) + att.getX(i), P.getY(i) + att.getY(i), P.getZ(i) + att.getZ(i)]).out;
    for (const i of sel) { const q = sh.get(i), b0 = base.out.get(i); for (const k of members.get(i)) att.setXYZ(k, q[0] - b0[0], q[1] - b0[1], q[2] - b0[2]); }
    att.needsUpdate = true; reshaped++;
  }
  for (const i of sel) { const q = base.out.get(i); for (const k of members.get(i)) P.setXYZ(k, q[0], q[1], q[2]); }
  // the body shapes also carry their own lighting normals, which still had the face in them: clear those on the head
  for (const an of (g.morphAttributes.normal || [])) { for (const i of sel) for (const k of members.get(i)) an.setXYZ(k, 0, 0, 0); an.needsUpdate = true; }
  if (drop.size) { const keep = []; for (let t = 0; t < ix.length; t += 3) if (!drop.has(t)) keep.push(ix[t], ix[t + 1], ix[t + 2]); g.setIndex(keep); }
  P.needsUpdate = true; g.computeVertexNormals(); window.dwFace = sel.length;
  // the renderer keeps body shapes on the GPU per geometry: hand it a fresh geometry so the new head shapes are used
  const g2 = g.clone(); morphMesh.geometry = g2; g.dispose();
  window.dwFaceFit = { H: +base.H.toFixed(3), W: +base.Wd.toFixed(3), D: +base.D.toFixed(3), JW: +base.JW.toFixed(3), inside: drop.size, reshaped };
}
function buildHair() {
  if (hairMesh || !morphMesh || !morphMesh.isSkinnedMesh) return;
  const rig = rigs[data.rigMorph] && rigs[data.rigMorph].value; if (!rig) return;
  const headIdx = rig.r.bones.indexOf('head'); if (headIdx < 0) return;
  const g = morphMesh.geometry, SI = g.attributes.skinIndex, SW = g.attributes.skinWeight, n = g.attributes.position.count, inf = morphMesh.morphTargetInfluences;
  const v = new THREE.Vector3(), head = [];
  for (let i = 0; i < n; i++) { let w = 0; for (let k = 0; k < 4; k++) if (SI.getComponent(i, k) === headIdx) w += SW.getComponent(i, k); if (w > 0.6) head.push(i); }
  let ymax = -1e9, cx = 0, cy = 0, cz = 0; for (const i of head) { morphedPos(g, inf, i, v); ymax = Math.max(ymax, v.y); cx += v.x; cy += v.y; cz += v.z; }
  cx /= head.length; cy /= head.length; cz /= head.length;
  const scalpSet = new Set(), tt = new Map(), front = new Map(), topM = new Map();
  for (const i of head) { morphedPos(g, inf, i, v); const dx = v.x - cx, dz = v.z - cz, r = Math.hypot(dx, dz) || 1, f = (dz / r + 1) / 2;
    const cut = ymax - (0.15 - 0.092 * f) + 0.006 * Math.sin(Math.atan2(dx, dz) * 7);
    if (v.y > cut) { scalpSet.add(i); tt.set(i, Math.min(1, (v.y - cut) / 0.035)); front.set(i, f); topM.set(i, Math.min(1, Math.max(0, (v.y - (ymax - 0.07)) / 0.07))); } }
  const ix = g.index.array, faces = [];
  for (let t = 0; t < ix.length; t += 3) if (scalpSet.has(ix[t]) && scalpSet.has(ix[t + 1]) && scalpSet.has(ix[t + 2])) faces.push([ix[t], ix[t + 1], ix[t + 2]]);
  const scalp = [...scalpSet], sIdx = new Map(scalp.map((i, k) => [i, k]));
  const area = faces.map(([i, j, k]) => { const A = morphedPos(g, inf, i, new THREE.Vector3()), B = morphedPos(g, inf, j, new THREE.Vector3()), C = morphedPos(g, inf, k, new THREE.Vector3()); return B.sub(A).cross(C.sub(A)).length() / 2; });
  const cum = []; let tot = 0; for (const x of area) { tot += x; cum.push(tot); }
  let seed = 11; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const C = 1300, PER = 12, S = C * PER, st = { count: S };
  for (const k of ['face', 'b0', 'b1', 'len', 'rad', 'turns', 'ph', 'lift', 'fall', 'jx', 'jz', 'wid', 'ox', 'oy']) st[k] = k === 'face' ? new Uint32Array(S) : new Float32Array(S);
  for (let c = 0; c < C; c++) {   // one curl: its strands share where they grow, which way they lean and how they turn
    const x = rnd() * tot; let lo = 0, hi = cum.length - 1; while (lo < hi) { const md = (lo + hi) >> 1; if (cum[md] < x) lo = md + 1; else hi = md; }
    let b1 = rnd(), b2 = rnd(); if (b1 + b2 > 1) { b1 = 1 - b1; b2 = 1 - b2; }
    const [i, j, k] = faces[lo], b0 = 1 - b1 - b2, mix = (M) => M.get(i) * b0 + M.get(j) * b1 + M.get(k) * b2;
    const t = mix(tt), top = mix(topM), f = mix(front);
    const len = (0.02 + 0.022 * top + 0.01 * rnd()) * (0.45 + 0.55 * t), rad = 0.004 + 0.004 * rnd(), turns = 0.9 + 0.8 * rnd(), ph = rnd() * 6.2832;
    const lift = 0.3 + 0.3 * top, fall = 0.35 + 0.55 * (1 - top) + (f > 0.8 && t < 0.4 ? 0.35 : 0), jx = (rnd() - 0.5) * 0.45, jz = (rnd() - 0.5) * 0.45 + 0.35 * top;
    for (let m = 0; m < PER; m++) { const q = c * PER + m, a = rnd() * 6.2832, d = 0.0035 * Math.sqrt(rnd());
      st.face[q] = lo; st.b0[q] = b0; st.b1[q] = b1; st.ox[q] = Math.cos(a) * d; st.oy[q] = Math.sin(a) * d;
      st.len[q] = len * (0.85 + 0.3 * rnd()); st.rad[q] = rad * (0.85 + 0.3 * rnd()); st.turns[q] = turns * (0.92 + 0.16 * rnd()); st.ph[q] = ph + (rnd() - 0.5) * 0.5;
      st.lift[q] = lift; st.fall[q] = fall; st.jx[q] = jx + (rnd() - 0.5) * 0.08; st.jz[q] = jz + (rnd() - 0.5) * 0.08; st.wid[q] = 0.0004 + 0.0003 * rnd(); }
  }
  const VS = (HAIR_SEG + 1) * 2, nv = scalp.length + S * VS, pos = new Float32Array(nv * 3), col = new Float32Array(nv * 3), idx = [];
  for (const [i, j, k] of faces) idx.push(sIdx.get(i), sIdx.get(j), sIdx.get(k));
  for (let k = 0; k < scalp.length; k++) col.set([0.35, 0.33, 0.32], k * 3);
  let vo = scalp.length;
  for (let q = 0; q < S; q++) {
    const sh = 0.42 + 0.3 * rnd();
    for (let k = 0; k <= HAIR_SEG; k++) { const c = sh * (0.65 + 0.45 * k / HAIR_SEG); col.set([c, c * 0.95, c * 0.9], (vo + 2 * k) * 3); col.set([c, c * 0.95, c * 0.9], (vo + 2 * k + 1) * 3); }
    for (let k = 0; k < HAIR_SEG; k++) { const a0 = vo + 2 * k; idx.push(a0, a0 + 1, a0 + 3, a0, a0 + 3, a0 + 2); }
    vo += VS;
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); geo.setIndex(idx);
  const si = new Uint16Array(nv * 4), sw = new Float32Array(nv * 4); for (let k = 0; k < nv; k++) { si[k * 4] = headIdx; sw[k * 4] = 1; }
  geo.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(si, 4)); geo.setAttribute('skinWeight', new THREE.Float32BufferAttribute(sw, 4));
  const mat = new THREE.MeshStandardMaterial({ color: 0x120e0c, roughness: 0.58, metalness: 0, vertexColors: true, side: THREE.DoubleSide });
  hairMesh = new THREE.SkinnedMesh(geo, mat); hairMesh.name = 'hair'; hairMesh.castShadow = true; hairMesh.frustumCulled = false;
  hairMesh.position.copy(morphMesh.position); hairMesh.quaternion.copy(morphMesh.quaternion); hairMesh.scale.copy(morphMesh.scale);
  hairMesh.bind(rig.skeleton, new THREE.Matrix4()); morphMesh.parent.add(hairMesh);
  hairPlan = { scalp, faces, st, tt, center: new THREE.Vector3(cx, cy, cz) };
  placeHair(); window.dwHair = { strands: S, scalp: scalp.length };
}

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
  if (rigs[data.rigMorph] && rigs[data.rigMorph].value) {
    const rig = rigs[data.rigMorph].value; rig.shift = {};
    let ground = 0; const fi = rig.r.bones.indexOf('foot.L');
    for (const [k, i] of Object.entries(dict)) { rig.shift[k] = inf[i]; if (rig.r.shift[k]) ground += inf[i] * rig.r.shift[k][fi][1]; }
    updateRig(rig); morphBody.position.y = -ground;
    for (const s of ['top', 'bottom']) {
      const gm = worn[s]; if (!gm || !gm.userData.fit || !gm.userData.skinnedAll) continue;
      gm.position.y = -ground;
      for (const sk of gm.userData.skinnedAll) {
        if (sk.userData.bake) { sk.userData.bake(dict, inf); continue; }
        for (const [k, i] of Object.entries(dict)) { const j = sk.morphTargetDictionary[k]; if (j !== undefined) sk.morphTargetInfluences[j] = inf[i]; }
      }
    }
  }
  placeHair();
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
// The adjustable body (body v2 with shape sliders) is used in both modes, so try-on shows your adjusted shape.
let morphReady = null;
function ensureMorph() {
  if (!morphReady) morphReady = (async () => {
    [morphBody, morphInfo] = await Promise.all([load(data.bodyMorph), fetch(bust(data.bodyMorphInfo)).then((r) => r.json())]);
    try { morphMesh = await skinModel(morphBody, data.bodyMorphSkin, data.rigMorph); } catch (e) { console.warn('pose skin', e); }
    if (!morphMesh) morphBody.traverse((o) => { if (o.isMesh && o.morphTargetDictionary) morphMesh = o; });
    paintSkin(morphBody); morphBody.visible = mode === 'body' || $('showbody').checked; scene.add(morphBody);
    renderSliders(); applyWidths(); try { blankFace(); } catch (e) { console.warn('face', e); window.dwErr = 'face ' + e; } sheetLoad();
    return morphBody;
  })();
  return morphReady;
}
function showBodies() {
  const isBody = mode === 'body';
  for (const s of ['top', 'bottom']) if (worn[s]) worn[s].visible = !isBody;
  if (morphBody) morphBody.visible = isBody || $('showbody').checked;
  if (body) body.visible = !morphBody && !isBody && $('showbody').checked && body.parent === scene;
}
async function setMode(m) {
  mode = m; try { localStorage.setItem('dw-mode', m); } catch (e) {}
  const isBody = m === 'body';
  $('mode-try').classList.toggle('on', !isBody); $('mode-body').classList.toggle('on', isBody);
  $('mode-try').setAttribute('aria-pressed', String(!isBody)); $('mode-body').setAttribute('aria-pressed', String(isBody));
  $('trypanel').hidden = isBody; $('bodypanel').hidden = !isBody;
  showBodies();
}

/* ---------- skin tone ---------- */
const SCAN_SKIN = '#7d5246';
const SKINS = [['#f6e1d3', 'Very light'], ['#ebc8b0', 'Light'], ['#ddb08f', 'Light medium'], ['#c99a75', 'Medium light'], ['#b5835f', 'Medium'],
  ['#9c6b4e', 'Medium tan'], [SCAN_SKIN, 'Your scan'], ['#6a4334', 'Medium deep'], ['#553326', 'Deep'], ['#3f251b', 'Very deep'], ['#2b1912', 'Deepest']];
let skinTone = SCAN_SKIN;
try { skinTone = localStorage.getItem('dw-skin') || SCAN_SKIN; } catch (e) {}
const okHex = (c) => /^#[0-9a-f]{6}$/i.test(c || '');
function paintSkin(root) {
  if (!root) return;
  root.traverse((o) => { if (o.isMesh && o.material && o.material.name === 'skin') o.material.color.set(skinTone); });
}
function setSkin(c, persist = true) {
  if (!okHex(c)) return; skinTone = c.toLowerCase();
  if (persist) { try { localStorage.setItem('dw-skin', skinTone); } catch (e) {} }
  paintSkin(body); paintSkin(morphBody); renderSkins();
}
function renderSkins() {
  const known = SKINS.some(([c]) => c === skinTone);
  $('skins').innerHTML = SKINS.map(([c, n]) => `<button role="radio" aria-checked="${c === skinTone}" class="${c === skinTone ? 'on' : ''}" data-skin="${c}" style="background:${c}" title="${esc(n)}" aria-label="${esc(n)}"></button>`).join('') +
    `<label class="${known ? '' : 'on'}">Any colour <input type="color" id="skin-any" value="${esc(skinTone)}" aria-label="Pick any skin colour"></label>`;
}
$('skins').addEventListener('click', (e) => { const b = e.target.closest('[data-skin]'); if (b) { setSkin(b.dataset.skin); if (typeof queueSheetSave === 'function' && morphInfo) queueSheetSave(); } });
$('skins').addEventListener('input', (e) => { if (e.target.id === 'skin-any') { skinTone = e.target.value; paintSkin(body); paintSkin(morphBody); } });
$('skins').addEventListener('change', (e) => { if (e.target.id === 'skin-any') { setSkin(e.target.value); if (morphInfo) queueSheetSave(); } });
renderSkins();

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
      if (j.body) body0 = { ...BODY0, ...Object.fromEntries(Object.entries(j.body).filter(([k, v]) => v !== '' && v != null && BODY0[k] !== undefined)) };
      if (j.body && okHex(j.body.skin_tone)) setSkin(j.body.skin_tone);
      if (j.body && j.body.pose && POSES.includes(j.body.pose) && j.body.pose !== poseName) { if (motion === 'walk') { poseName = j.body.pose; renderPoses(); } else setPose(j.body.pose); }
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
      body: JSON.stringify({ profile: 'default', widths, body_type: body0.sex, height_in: body0.height_in, weight_lb: body0.weight_lb, est_weight_lb: est.lb, est_waist_in: est.inch, skin_tone: skinTone, pose: poseName }) });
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
  $('grid').innerHTML = data.items.filter((x) => x.catalog).map((x) => {
    const is3d = x.catalogModel && version !== 'photo';
    const ph = is3d
      ? `<div class="ph v3d"><canvas data-model="${esc(x.catalogModel)}" aria-label="${esc(x.name)} in 3D, drag to turn"></canvas><i class="tag3d">3D · drag to turn</i></div>`
      : `<div class="ph flipper"><img class="f" src="${esc(catImg(x, 'front'))}" alt="${esc(x.name)}, front" loading="lazy"><img class="b" src="${esc(catImg(x, 'back'))}" alt="${esc(x.name)}, back" loading="lazy"></div>`;
    return `<div class="card">${ph}
    <div class="meta"><button class="cname" data-card="${esc(x.id)}">${esc(x.name)}</button><small><i class="dot" style="background:${esc(x.swatch)}"></i>${esc(x.color)}</small><small>${esc(x.type)} · ${esc(STATUS[x.status3d])}</small></div></div>`;
  }).join('');
  mountCardViewers();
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
  $('m-front').src = catImg(x, 'front'); $('m-back').src = catImg(x, 'back');
  $('m-name').textContent = x.name;
  const rows = [['Type', x.type], ['Colour', x.color], ['Brand', x.brand], ['Material (est.)', x.material], ['Details', x.details], ['3D', STATUS[x.status3d]]];
  $('m-dl').innerHTML = rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
  $('m-try').hidden = !x.model; $('modal').hidden = false; $('m-close').focus();
  showCat3d(x);
});
const closeModal = () => { $('modal').hidden = true; };
$('m-close').addEventListener('click', closeModal);
$('modal').addEventListener('click', (e) => { if (e.target.id === 'modal') closeModal(); });
addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });
$('m-try').addEventListener('click', () => {
  if (!current?.model) return; state[current.slot] = current.id; save(); renderPicks(); wear(current.slot); closeModal();
  location.hash = 'fit';
});

/* ---------- 3D catalog viewers (garment on its hanger) ---------- */
// One small three.js viewer per canvas: lit grey-white studio, lights that follow the camera, drag to turn.
function makeViewer(canvas, isActive) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  r.setPixelRatio(Math.min(devicePixelRatio, 2)); r.toneMapping = THREE.NeutralToneMapping; r.toneMappingExposure = 1.0;
  const s = new THREE.Scene();
  s.environment = new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(), 0.04).texture; s.environmentIntensity = 0.45;
  const cam = new THREE.PerspectiveCamera(28, 1, 0.05, 50);
  const k = new THREE.DirectionalLight(0xffffff, 1.25); k.position.set(-1.2, 1.6, 1.0); k.target.position.set(0, 0, -2);
  const f = new THREE.DirectionalLight(0xffffff, 0.45); f.position.set(1.5, 0.3, 0.8); f.target.position.set(0, 0, -2);
  cam.add(k, k.target, f, f.target); s.add(cam, new THREE.HemisphereLight(0xffffff, 0xb8b2a8, 0.45));
  const ctl = new OrbitControls(cam, canvas); ctl.enableDamping = true; ctl.minDistance = 0.5; ctl.maxDistance = 4;
  const v = { r, s, cam, ctl, obj: null, url: null };
  r.setAnimationLoop(() => {
    if (!isActive()) return;
    const b = canvas.getBoundingClientRect(); if (!b.width) return;
    if (canvas.width !== Math.round(b.width * r.getPixelRatio())) { r.setSize(b.width, b.height, false); cam.aspect = b.width / b.height; cam.updateProjectionMatrix(); }
    ctl.update(); r.render(s, cam);
  });
  v.show = async (url, dist = 2.3) => {
    v.url = url; const src = await load(url); if (v.url !== url) return;
    const m = src.clone(true);
    if (v.obj) s.remove(v.obj);
    v.obj = m; s.add(m);
    const box = new THREE.Box3().setFromObject(m), c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
    ctl.target.copy(c); cam.position.set(c.x, c.y + size.y * 0.05, c.z + Math.max(size.x, size.y) * dist * 1.07); ctl.update();
  };
  v.dispose = () => { r.setAnimationLoop(null); ctl.dispose(); r.dispose(); r.forceContextLoss(); };
  return v;
}
let cat3d = null, cardViewers = [];
async function showCat3d(x) {
  const on = !!x.catalogModel && version !== 'photo';
  $('m3d').hidden = !on; $('m-front').hidden = on; $('m-back').hidden = on;
  if (!on) return;
  if (!cat3d) cat3d = makeViewer($('m3d-canvas'), () => !$('modal').hidden && !$('m3d').hidden);
  cat3d.show(x.catalogModel);
}
const onScreen = new WeakMap();
const io = 'IntersectionObserver' in window ? new IntersectionObserver((es) => es.forEach((e) => onScreen.set(e.target, e.isIntersecting))) : null;
function mountCardViewers() {
  cardViewers.forEach((v) => v.dispose()); cardViewers = [];
  document.querySelectorAll('#grid canvas[data-model]').forEach((cv) => {
    if (io) io.observe(cv); else onScreen.set(cv, true);
    const v = makeViewer(cv, () => onScreen.get(cv) !== false && $('modal').hidden);
    v.show(cv.dataset.model, 2.15); cardViewers.push(v);
  });
}

/* ---------- boot ---------- */
(async () => {
  data = await (await fetch(bust('data/wardrobe.json'))).json();
  if (!state.top && !state.bottom) { state.top = 'tee-purple'; state.bottom = 'jeans'; }
  for (const s of ['top', 'bottom']) { const it = data.items.find((x) => x.id === state[s]); if (!it || !it.model) state[s] = null; }
  renderGrid(); renderPicks();
  let saved = null; try { saved = localStorage.getItem('dw-mode'); } catch (e) {}
  if (saved === 'body') setMode('body');
  try { await ensureMorph(); $('loading').hidden = true; }
  catch (e) {
    console.warn('adjustable body', e);
    try { body = await load(data.body); paintSkin(body); try { await skinModel(body, data.bodySkin, data.rig); } catch (e2) {} scene.add(body); showBodies(); $('loading').hidden = true; }
    catch (e2) { $('loading').textContent = 'Could not load the 3D body.'; }
  }
  wear('bottom'); wear('top');
})();
