"""Helpers: body v1 rig (A-pose bind -> named pose) with the same linear blend skinning the page uses."""
import json, numpy as np, trimesh as tm, scipy.sparse as sp
from scipy.spatial import cKDTree
W = '/home/user/work'; REPO = '/home/claude/digital-wardrobe'
I4 = np.load(f'{W}/body/skin_v1_idx.npy').astype(int); W4 = np.load(f'{W}/body/skin_v1_w.npy')
BV = tm.load(f'{REPO}/assets/models/body.glb', force='mesh', process=False)
BODY_V = BV.vertices.copy(); BODY_F = BV.faces.copy()
def mats(pose):
    d = json.load(open(f'{W}/body/poses_v1.json')); T = np.array(d['T'])
    B = np.array(d['bind']).reshape(-1, 4, 4) @ T; G = np.array(d['poses'][pose]).reshape(-1, 4, 4) @ T
    return G @ np.linalg.inv(B)
def blend(M, idx, w):
    A = np.zeros((len(idx), 4, 4))
    for k in range(idx.shape[1]): A += w[:, k, None, None] * M[idx[:, k]]
    return A
def apply(A, V): return np.einsum('nij,nj->ni', A, np.c_[V, np.ones(len(V))])[:, :3]
def body_posed(pose): return apply(blend(mats(pose), I4, W4), BODY_V)
def zup(V): return np.c_[V[:, 0], -V[:, 2], V[:, 1]]
def yup(V): return np.c_[V[:, 0], V[:, 2], -V[:, 1]]
RIG_BONES = json.load(open(f'{REPO}/data/rig_v1.json'))['bones']
ARM = np.array([any(k in b for k in ('upperarm', 'lowerarm', 'wrist', 'finger', 'metacarpal')) for b in RIG_BONES])
ARMW = (W4 * ARM[I4]).sum(1)          # how much each body point follows the arms
def _near_weights(Vg, Vbody, sel):
    NB = I4.max() + 1; n = len(Vg); ids = np.where(sel)[0]
    dist, nn = cKDTree(Vbody[ids]).query(Vg, k=4); nn = ids[nn]; wd = 1 / np.maximum(dist, 1e-4) ** 2; wd /= wd.sum(1, keepdims=True)
    acc = np.zeros((n, NB))
    for k in range(4):
        for j in range(4): np.add.at(acc, (np.arange(n), I4[nn[:, k], j]), wd[:, k] * W4[nn[:, k], j])
    return acc
def garment_weights(Vg, F, Vbody=BODY_V, smooth=25, sleeve=None):
    """Bone weights for garment points (y-up) from the nearest body points, smoothed over the garment surface.
    sleeve (0..1 per point): body-panel points (0) only look at the torso, so the sides don't follow the arms."""
    n = len(Vg); acc = _near_weights(Vg, Vbody, np.ones(len(Vbody), bool))
    if sleeve is not None: acc = sleeve[:, None] * acc + (1 - sleeve[:, None]) * _near_weights(Vg, Vbody, ARMW < 0.25)
    e = np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]
    A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); A.data[:] = 1
    M = sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    for _ in range(smooth): acc = 0.5 * acc + 0.5 * (M @ acc)
    o = np.argsort(-acc, 1)[:, :4]; w = np.take_along_axis(acc, o, 1); w /= w.sum(1, keepdims=True)
    return o, w
