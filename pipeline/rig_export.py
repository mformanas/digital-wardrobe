# Turn solved poses into a small rig the web page can pose: bind frames, per-pose local rotations,
# per-morph-target joint shifts (v2) and skin weights for the bodies and garments.
SMOOTH = 25
import json, sys, numpy as np, trimesh as tm, torch
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot
REPO = '/home/claude/digital-wardrobe'
NAMES = {'scan': 'Scan pose', 'relaxed': 'Relaxed', 'walking': 'Walking', 'hands_on_hips': 'Hands on hips', 'arms_crossed': 'Arms crossed'}
def rig(which, parents):
    d = json.load(open(f'body/poses_{which}.json')); T = np.array(d['T']); B = np.array(d['bind']).reshape(-1, 4, 4) @ T
    out = {'bones': d['bones'], 'parents': parents, 'rot': [], 'head': B[:, :3, 3].round(5).tolist(), 'poses': {}}
    out['rot'] = Rot.from_matrix(B[:, :3, :3]).as_quat().round(6).tolist()  # x,y,z,w
    for name, flat in d['poses'].items():
        G = np.array(flat).reshape(-1, 4, 4) @ T; Q = []; err = 0
        for b, p in enumerate(parents):
            rel = np.linalg.inv(B[b]) @ G[b] if p < 0 else np.linalg.inv(G[p] @ np.linalg.inv(B[p]) @ B[b]) @ G[b]
            err = max(err, np.abs(rel[:3, 3]).max()); Q.append(Rot.from_matrix(rel[:3, :3]).as_quat())
        print(which, name, 'translation residual mm', round(err * 1000, 3))
        out['poses'][name] = {'label': NAMES[name], 'q': np.round(Q, 5).tolist()}
    return out, B
def skinfile(path, idx, w):
    w = np.round(w * 255).astype(np.int32); w[np.arange(len(w)), w.argmax(1)] += 255 - w.sum(1)
    open(path, 'wb').write(idx.astype(np.uint8).tobytes() + w.astype(np.uint8).tobytes())
import anny
parents = list(anny.Anny(local_changes="default").bone_parents)
assert max(parents) < 256
for which in ('v1', 'v2'):
    r, B = rig(which, parents)
    I4 = np.load(f'body/skin_{which}_idx.npy').astype(int); W4 = np.load(f'body/skin_{which}_w.npy')
    if which == 'v2':
        sh = json.load(open('body/joint_shifts_v2.json')); r['shift'] = sh
        av = np.load('body/v2_vertmap.npy')[:, 0]
        skinfile(f'{REPO}/assets/models/body_v2_morph.skin.bin', I4[av], W4[av])
    else:
        skinfile(f'{REPO}/assets/models/body.skin.bin', I4, W4)
        Vb = tm.load(f'{REPO}/assets/models/body.glb', force='mesh', process=False).vertices
        tree = cKDTree(Vb)
        for g in ('tee-purple', 'tee-black', 'jeans', 'hoodie', 'jacket'):
            s = tm.load(f'{REPO}/assets/models/{g}.glb', process=False)
            assert all(np.allclose(s.graph[n][0], np.eye(4)) for n in s.graph.nodes_geometry), g
            Vg = list(s.geometry.values())[0].vertices
            dist, nn = tree.query(Vg, k=4); wd = 1 / np.maximum(dist, 1e-4) ** 2; wd /= wd.sum(1, keepdims=True)
            acc = np.zeros((len(Vg), len(B)))
            for k in range(4):
                for j in range(4): np.add.at(acc, (np.arange(len(Vg)), I4[nn[:, k], j]), wd[:, k] * W4[nn[:, k], j])
            # smooth weights over the garment surface so sleeves and hems bend instead of tearing
            import scipy.sparse as sp
            F = list(s.geometry.values())[0].faces
            _, key = np.unique(np.round(Vg, 5), axis=0, return_inverse=True); key = key.ravel()
            e = np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]; e = key[e]
            nk = key.max() + 1
            A = sp.coo_matrix((np.ones(len(e) * 2), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(nk, nk)).tocsr()
            A.data[:] = 1; Dg = np.asarray(A.sum(1)).ravel(); M = sp.diags(1 / np.maximum(Dg, 1)) @ A
            Pm = sp.coo_matrix((np.ones(len(key)), (key, np.arange(len(key)))), shape=(nk, len(key))).tocsr()
            cnt = np.asarray(Pm.sum(1)).ravel()[:, None]
            Wk = (Pm @ acc) / cnt
            for _ in range(SMOOTH): Wk = 0.5 * Wk + 0.5 * (M @ Wk)
            acc = Wk[key]
            o = np.argsort(-acc, 1)[:, :4]; w = np.take_along_axis(acc, o, 1); w /= w.sum(1, keepdims=True)
            skinfile(f'{REPO}/assets/models/{g}.skin.bin', o, w); print(g, len(Vg), 'max body dist cm', round(dist[:, 0].max() * 100, 1))
    json.dump(r, open(f'{REPO}/data/rig_{which}.json', 'w'), separators=(',', ':'))
