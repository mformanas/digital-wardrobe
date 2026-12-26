"""Hang the tee's sewing pattern on a hanger with Newton's Style3D garment solver (CPU).
Writes hang/<gid>_newton.npz with welded vertices, faces and per-corner UVs."""
import json, sys, os, time, numpy as np, triangle as tr
import warp as wp, newton
from newton import Mesh
from newton.solvers import style3d
W = '/home/user/work'; GID = sys.argv[1] if len(sys.argv) > 1 else 'tee-purple'
AREA = float(os.environ.get('AREA', '1.0'))  # max triangle area, cm^2
P = json.load(open(f'{W}/garments/{GID}_pattern.json'))
V2 = np.array(P['v2']); nb = P['nb']; tags = P['tags']
B = V2[:nb]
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
GAP = float(os.environ.get('GAP', '0.02')); ZB = 1.50; ZTOP = ZB + 0.03
pos_f = np.c_[X[:, 0] / 100, np.full(N, -GAP), ZTOP - X[:, 1] / 100]
pos_b = pos_f.copy(); pos_b[:, 1] = GAP
issew = np.zeros(N, bool); issew[sew] = True
bmap = np.full(N, -1); nxt = N
for i in range(N):
    if issew[i]: bmap[i] = i
    else: bmap[i] = nxt; nxt += 1
verts = np.zeros((nxt, 3)); verts[:N] = pos_f; verts[bmap[~issew]] = pos_b[~issew]; verts[sew, 1] = 0.0
Ff = T; Fb = bmap[T[:, ::-1]]
F = np.r_[Ff, Fb]
# panel space (metres): front as is, back mirrored so both panels keep a positive winding
pv = np.r_[X / 100, X / 100 * [-1, 1]]
pf = np.r_[T, T[:, ::-1] + N]
# UVs per corner (pattern->uv is affine)
A = np.c_[V2, np.ones(len(V2))]
cF = np.linalg.lstsq(A, np.array(P['uvF']), rcond=None)[0]; cB = np.linalg.lstsq(A, np.array(P['uvB']), rcond=None)[0]
uvF = np.c_[X, np.ones(N)] @ cF; uvB = np.c_[X, np.ones(N)] @ cB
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
    builder.add_shape_mesh(body=-1, mesh=Mesh(H[k + '_V'].astype(np.float32), H[k + '_F'].ravel().astype(np.int32)))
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
np.savez(os.environ.get('OUTNPZ', f'{W}/hang/{GID}_newton.npz'), V=q, F=F, UV=cuv)
print('saved', q.shape, round(time.time() - t0), 's')
