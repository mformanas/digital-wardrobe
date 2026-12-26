"""Drape a top's sewing pattern on the body (A-pose, v1) with Newton's Style3D solver, same cloth set-up as the hanger tee.
usage: drape_newton.py <gid>; env OUTNPZ. Writes V (Blender z-up coords), F, UV like hang_newton."""
import json, sys, os, time, math, numpy as np
W = '/home/user/work'; GID = sys.argv[1] if len(sys.argv) > 1 else 'tee-purple'
src = open(f'{W}/scripts/hang_newton.py').read().split("wp.init()")[0]
exec(src)                       # pattern fixes, triangulation, sewing, back neck, panel space, UVs
import warp as wp, newton, trimesh as tm
from newton import Mesh
from scipy.spatial import cKDTree
cfg = P['cfg']; info = P['info']
BI = json.load(open(f'{W}/body/body_info.json'))['bone_heads']
bl = lambda k: np.array([BI[k][0], -BI[k][2], BI[k][1]])
if os.environ.get('INITNPZ'):
    _I = np.load(os.environ['INITNPZ']); BV = _I['body'].astype(np.float32); BF = _I['bodyF'].astype(np.int32)
else:
    body = tm.load(f'{W}/body/manas_body_apose.glb', force='mesh', process=False)
    BV = np.c_[body.vertices[:, 0], -body.vertices[:, 2], body.vertices[:, 1]].astype(np.float32); BF = np.asarray(body.faces, np.int32)
def arm_rot(XY):
    X, Y = XY[:, 0].copy(), XY[:, 1].copy(); hwT = cfg['width_cm'] / 2
    for side in ('-1', '1'):
        sv = info[side]; s = int(side); piv = np.array(sv['pivot']); ax = np.array(sv['axis'])
        d = math.radians(P['arm_angle'] + float(os.environ.get('ARMADD', '4')) - sv['angle']) * s
        rel = np.stack([X - piv[0], Y - piv[1]], 1); proj = rel @ ax
        w = np.clip((proj + 2) / 10, 0, 1) * np.clip((s * X - (hwT - 3)) / 5, 0, 1)
        th = w * d; c, sn = np.cos(th), np.sin(th)
        rx = c * rel[:, 0] - sn * rel[:, 1]; ry = sn * rel[:, 0] + c * rel[:, 1]
        X = np.where(w > 0, piv[0] + rx, X); Y = np.where(w > 0, piv[1] + ry, Y)
    return np.c_[X, Y]
# start from the earlier Blender drape of this garment on the same body: map each new pattern point into the old
# panel layout (bounding-box match per panel) and take the old 3D position there
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
og = list(tm.load(os.environ.get('INIT', f'{W}/garments/{GID}_blenderdrape.glb'), process=False).geometry.values())[0]
ouv = og.visual.uv; OV = np.c_[og.vertices[:, 0], -og.vertices[:, 2], og.vertices[:, 1]]
A2 = np.c_[V2, np.ones(len(V2))]
def panel_init(key, m, Q):
    c = np.linalg.lstsq(A2, np.array(P[key]), rcond=None)[0]
    pat = (ouv[m] - c[2]) @ np.linalg.inv(c[:2]); lo, hi = pat.min(0), pat.max(0)
    qlo, qhi = V2[:nb].min(0), V2[:nb].max(0)
    Qm = lo + (Q - qlo) / (qhi - qlo) * (hi - lo)
    li = LinearNDInterpolator(pat, OV[m]); out = li(Qm); bad = np.isnan(out[:, 0])
    out[bad] = NearestNDInterpolator(pat, OV[m])(Qm[bad]); return out
if os.environ.get('INITNPZ'):
    verts = _I['V'].astype(float).copy(); assert len(verts) == nxt
else:
    pf3 = panel_init('uvF', ouv[:, 0] < 0.5, X); pb3 = panel_init('uvB', ouv[:, 0] >= 0.5, Xb)
    verts = np.zeros((nxt, 3)); verts[:N] = pf3; verts[bmap[~issew]] = pb3[~issew]; verts[sew] = 0.5 * (pf3[sew] + pb3[sew])
# push anything inside the body back out along the body normal
bm = tm.Trimesh(BV, BF, process=False); VN = bm.vertex_normals
dI, nI = cKDTree(BV).query(verts); off = np.einsum('ij,ij->i', verts - BV[nI], VN[nI])
inside = off < 0.004
verts[inside] += VN[nI[inside]] * (0.006 - off[inside])[:, None]
verts += np.random.default_rng(0).normal(0, 3e-4, verts.shape)
print('init inside body', inside.sum(), flush=True)
wp.init(); wp.set_device('cpu')
builder = newton.ModelBuilder(up_axis=newton.Axis.Z)
newton.solvers.SolverStyle3D.register_custom_attributes(builder)
KE = float(os.environ.get('KE', '60')); BE = float(os.environ.get('BEND', '5e-6'))
style3d.add_cloth_mesh(builder, pos=wp.vec3(0, 0, 0), rot=wp.quat_identity(), vel=wp.vec3(0, 0, 0),
    panel_verts=pv.tolist(), panel_indices=pf.ravel().tolist(), vertices=verts.tolist(), indices=F.ravel().tolist(),
    density=float(os.environ.get('DENS', '0.16')), scale=1.0, particle_radius=float(os.environ.get('PR', '0.005')),
    tri_aniso_ke=wp.vec3(KE, KE, KE / 10), edge_aniso_ke=wp.vec3(BE, BE / 2, BE / 4))
builder.add_shape_mesh(body=-1, mesh=Mesh(BV, BF.ravel()))
model = builder.finalize()
model.soft_contact_ke = float(os.environ.get('CKE', '3e3')); model.soft_contact_kd = 1.0e-5; model.soft_contact_mu = float(os.environ.get('MU', '0.6'))
solver = newton.solvers.SolverStyle3D(model=model, config=newton.solvers.SolverStyle3D.Config(iterations=int(os.environ.get('IT', '4'))))
s0, s1 = model.state(), model.state(); ctrl = model.control()
pipe = newton.CollisionPipeline(model); contacts = pipe.contacts()
fps = 60; sub = int(os.environ.get('SUB', '10')); dt = 1 / fps / sub
NFR = int(os.environ.get('NFR', '200')); G0 = int(os.environ.get('G0', '0')); t0 = time.time()
for f in range(NFR):
    g = min(1.0, max(0.0, (f - G0) / 20)); model.set_gravity((0.0, 0.0, -9.81 * g))
    pipe.collide(s0, contacts)
    for _ in range(sub):
        s0.clear_forces(); solver.step(s0, s1, ctrl, contacts, dt); s0, s1 = s1, s0
    if f % 20 == 0:
        q = s0.particle_q.numpy(); print('frame', f, round(time.time() - t0), 's z', q[:, 2].min().round(3), q[:, 2].max().round(3), 'nan', np.isnan(q).any(), flush=True)
    if f in [int(x) for x in os.environ.get('SNAPS', '').split(',') if x]:
        np.savez(f'{W}/fit/snap_{f}.npz', V=s0.particle_q.numpy(), F=F, UV=cuv)
q = s0.particle_q.numpy()
np.savez(os.environ.get('OUTNPZ', f'{W}/fit/{GID}_body.npz'), V=q, F=F, UV=cuv)
d, _ = cKDTree(BV).query(q); np.savez(f'{W}/fit/init.npz', V=verts, F=F, UV=cuv)
print('saved', q.shape, round(time.time() - t0), 's  body dist cm min/median', round(d.min() * 100, 2), round(np.median(d) * 100, 2))
