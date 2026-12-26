"""Hang the tee's sewing pattern on a hanger with Newton's Style3D garment solver (CPU).
Writes hang/<gid>_newton.npz with welded vertices, faces and per-corner UVs."""
import json, sys, os, time, numpy as np, triangle as tr
import warp as wp, newton
from newton import Mesh
from newton.solvers import style3d
W = '/home/user/work'; GID = sys.argv[1] if len(sys.argv) > 1 else 'tee-purple'
AREA = float(os.environ.get('AREA', '1.0'))  # max triangle area, cm^2
P = json.load(open(f'{W}/garments/{GID}_pattern.json'))
V2 = np.array(P['v2']); nb = P['nb']; tags = list(P['tags'])
_PS = float(os.environ.get('PATSCALE', '1'))
if _PS != 1:   # the photo's scale came out wrong for this garment: grow the whole pattern
    V2 = V2 * _PS; P['cfg']['width_cm'] = P['cfg'].get('width_cm', 50) * _PS
    for _k in ('-1', '1'):
        if _k in P.get('info', {}): P['info'][_k]['pivot'] = [c * _PS for c in P['info'][_k]['pivot']]
B = V2[:nb].copy()
# --- the whole slanted sleeve end is the opening (the pattern tagged only its lower corner, which sewed most sleeve ends shut)
if os.environ.get('RETAG', '1') == '1' and P['cfg'].get('kind') == 'top':
    for side in (-1, 1):
        sl = [i for i in range(nb) if side * B[i, 0] > 30 and B[i, 1] < 34]
        o = max((i for i in sl if B[i, 1] < 24), key=lambda i: side * B[i, 0])          # outer sleeve corner
        c = max((i for i in sl if tags[i] == 'cuff'), key=lambda i: B[i, 1])            # lower corner of the sleeve end
        run1 = [(o + k) % nb for k in range((c - o) % nb + 1)]; run2 = [(c + k) % nb for k in range((o - c) % nb + 1)]
        run = run1 if len(run1) < len(run2) else run2
        for i in sl:
            if tags[i] == 'cuff': tags[i] = ''
        for i in run: tags[i] = 'cuff'
# --- shape fixes for a real tee: round underarms, cut a real front neck scoop, keep the back neck shallow
def smooth_run(B, i0, i1, it=60):
    for _ in range(it):
        B[i0 + 1:i1] = 0.5 * B[i0 + 1:i1] + 0.25 * (B[i0:i1 - 1] + B[i0 + 2:i1 + 1])
    return B
if os.environ.get('UNDERARM', '1') == '1':
    for k in range(nb - 3):
        pass
    ys = B[:, 1]
    for side in (-1, 1):
        cand = [i for i in range(nb) if tags[i] == '' and 26 < side * B[i, 0] < 38 and 24 < B[i, 1] < 32]
        c = min(cand, key=lambda i: B[i, 1] - abs(B[i, 0]) * 0.001)  # underarm corner: highest point of the notch
        B = smooth_run(B, c - 7, c + 7, int(os.environ.get('UA_IT', '80')))
FRONT_D = float(os.environ.get('FRONT_D', '8.0')); BACK_D = float(os.environ.get('BACK_D', '1.6'))
neck_ids = [i for i in range(nb) if tags[i] == 'neck']
i0, i1 = neck_ids[0] - 1, neck_ids[-1] + 1        # shoulder points on each side of the neck
xa, xb = B[i0, 0], B[i1, 0]; ytop = (B[i0, 1] + B[i1, 1]) / 2; hw = (abs(xa) + abs(xb)) / 2
def neck_y(x, D): return ytop + D * np.sqrt(np.clip(1 - (x / hw) ** 2, 0, 1))
NN = 33
nx = np.linspace(xa, xb, NN + 2)[1:-1]
newneck = np.c_[nx, neck_y(nx, FRONT_D)]
B = np.r_[B[:i0 + 1], newneck, B[i1:]]
tags = tags[:i0 + 1] + ['neck'] * NN + tags[i1:]
nb = len(B)
if os.environ.get('RESAMPLE', '1') == '1':   # even ~1 cm spacing on the outline, so cuffs and hems get small triangles too
    MAXL = float(os.environ.get('MAXL', '1.1')); nB, nT = [], []
    for i in range(nb):
        a, b = B[i], B[(i + 1) % nb]; k = max(1, int(np.ceil(np.linalg.norm(b - a) / MAXL)))
        ta, tb = tags[i], tags[(i + 1) % nb]
        for j in range(k):
            nB.append(a + (b - a) * j / k); nT.append(ta if j == 0 else (ta if ta == tb else ''))
    B = np.array(nB); tags = nT; nb = len(B)
seg = np.array([(i, (i + 1) % nb) for i in range(nb)])
sewn_seg = np.array([2 if (tags[a] != '' and tags[b] != '') else 1 for a, b in seg])
t = tr.triangulate(dict(vertices=B, segments=seg, segment_markers=sewn_seg), f'pq30a{AREA}')
X = t['vertices']; T = t['triangles']; vm = t['vertex_markers'].ravel()
# a boundary vertex is sewn if every boundary segment touching it is a sewn one
S = t['segments']; sm = t['segment_markers'].ravel()
open_v = set(S[sm == 2].ravel().tolist()); bnd = set(S.ravel().tolist())
sewn_v = set(S[sm == 1].ravel().tolist())
sew = np.array(sorted(v for v in bnd if v in sewn_v))  # corners between a seam and an opening are joined too, so no slits
N = len(X); print('panel verts', N, 'tris', len(T), 'sewn', len(sew), flush=True)
GAP = float(os.environ.get('GAP', '0.02')); ZB = 1.50; ZTOP = ZB + float(os.environ.get('ZUP', '0.05'))
pos_f = np.c_[X[:, 0] / 100, np.full(N, -GAP), ZTOP - X[:, 1] / 100]
# back panel: lift the neck scoop from FRONT_D to BACK_D, fading out over a band below it
Xb = X.copy()
inside = np.abs(X[:, 0]) < hw
yf = neck_y(X[:, 0], FRONT_D); yb = neck_y(X[:, 0], BACK_D)
band = float(os.environ.get('BAND', '14'))
g = np.clip(1 - (X[:, 1] - yf) / band, 0, 1) * inside * (X[:, 1] >= yf - 1e-6)
Xb[:, 1] = X[:, 1] - (yf - yb) * g
pos_b = np.c_[Xb[:, 0] / 100, np.full(N, GAP), ZTOP - Xb[:, 1] / 100]
# start the back neck rim folded forward over the top of the bar, so the hanger ends up inside the tee
wn = np.clip(1 - (Xb[:, 1] - yb) / 3.0, 0, 1) * np.clip((hw + 1.5 - np.abs(X[:, 0])) / 3.0, 0, 1)
pos_b[:, 1] = GAP * (1 - wn)
issew = np.zeros(N, bool); issew[sew] = True
bmap = np.full(N, -1); nxt = N
for i in range(N):
    if issew[i]: bmap[i] = i
    else: bmap[i] = nxt; nxt += 1
verts = np.zeros((nxt, 3)); verts[:N] = pos_f; verts[bmap[~issew]] = pos_b[~issew]; verts[sew, 1] = 0.0
Ff = T; Fb = bmap[T[:, ::-1]]
F = np.r_[Ff, Fb]
# panel space (metres): front as is, back mirrored so both panels keep a positive winding
pv = np.r_[X / 100, Xb / 100 * [-1, 1]]
pf = np.r_[T, T[:, ::-1] + N]
# UVs per corner (pattern->uv is affine)
A = np.c_[V2, np.ones(len(V2))]
cF = np.linalg.lstsq(A, np.array(P['uvF']), rcond=None)[0]; cB = np.linalg.lstsq(A, np.array(P['uvB']), rcond=None)[0]
uvF = np.c_[X, np.ones(N)] @ cF; uvB = np.c_[Xb, np.ones(N)] @ cB
cuv = np.r_[uvF[T], uvB[T[:, ::-1]]]  # (nF,3,2)
wp.init(); wp.set_device('cpu')
builder = newton.ModelBuilder(up_axis=newton.Axis.Z)
newton.solvers.SolverStyle3D.register_custom_attributes(builder)
KE = float(os.environ.get('KE', '100')); BE = float(os.environ.get('BEND', '2e-5'))
style3d.add_cloth_mesh(builder, pos=wp.vec3(0, 0, 0), rot=wp.quat_identity(), vel=wp.vec3(0, 0, 0),
    panel_verts=pv.tolist(), panel_indices=pf.ravel().tolist(), vertices=verts.tolist(), indices=F.ravel().tolist(),
    density=float(os.environ.get('DENS', '0.16')), scale=1.0, particle_radius=float(os.environ.get('PR', '0.004')),
    tri_aniso_ke=wp.vec3(KE, KE, KE / 10), edge_aniso_ke=wp.vec3(BE, BE / 2, BE / 4))
H = np.load(f'{W}/hang/hanger.npz')
for k in ('bar_m', 'hook_m'):
    HV = H[k + '_V'].astype(np.float32).copy()
    if k == 'bar_m': HV[:, 0] *= float(os.environ.get('BARX', '0.94'))
    builder.add_shape_mesh(body=-1, mesh=Mesh(HV, H[k + '_F'].ravel().astype(np.int32)))
model = builder.finalize()
model.soft_contact_ke = float(os.environ.get('CKE', '1e3')); model.soft_contact_kd = 1.0e-5; model.soft_contact_mu = float(os.environ.get('MU', '0.5'))
model.set_gravity((0.0, 0.0, -9.81))
solver = newton.solvers.SolverStyle3D(model=model, config=newton.solvers.SolverStyle3D.Config(iterations=int(os.environ.get('IT', '4'))))
s0, s1 = model.state(), model.state(); ctrl = model.control()
pipe = newton.CollisionPipeline(model); contacts = pipe.contacts()
fps = 60; sub = int(os.environ.get('SUB', '10')); dt = 1 / fps / sub
NFR = int(os.environ.get('NFR', '150')); t0 = time.time()
for f in range(NFR):
    pipe.collide(s0, contacts)
    for _ in range(sub):
        s0.clear_forces(); solver.step(s0, s1, ctrl, contacts, dt); s0, s1 = s1, s0
    if f % 15 == 0:
        q = s0.particle_q.numpy(); print('frame', f, round(time.time() - t0), 's', 'z range', q[:, 2].min().round(3), q[:, 2].max().round(3), 'nan', np.isnan(q).any(), flush=True)
q = s0.particle_q.numpy()
if os.environ.get('SYM', '1') == '1':   # average each point with its mirror partner so both sides hang alike
    from scipy.spatial import cKDTree
    rest = np.zeros((len(q), 3)); rest[:N, :2] = X; rest[bmap[~issew], :2] = Xb[~issew]; rest[bmap[~issew], 2] = 50
    mir = rest.copy(); mir[:, 0] *= -1
    _, pt = cKDTree(rest).query(mir)
    qm = q[pt].copy(); qm[:, 0] *= -1
    q = 0.5 * (q + qm)
np.savez(os.environ.get('OUTNPZ', f'{W}/hang/{GID}_newton.npz'), V=q, F=F, UV=cuv)
print('saved', q.shape, round(time.time() - t0), 's')
