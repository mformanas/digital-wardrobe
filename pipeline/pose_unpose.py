"""Drape made in a named pose (.npz, z-up) -> the same garment in the A-pose bind, with the bone weights that undo the pose exactly.
Writes <dst> (z-up, for hang_scene2) and <dst>_w.npz (bind points y-up, bone idx, weights) for garment_web."""
import sys, numpy as np
sys.path.insert(0, '/home/user/work/scripts'); from pose_tools import *
src, pose, dst = sys.argv[1:4]
D = dict(np.load(src)); Vp = yup(D['V'].astype(float)); F = D['F']
Bp = body_posed(pose)
# which points are sleeve and which are body panel, from the sewing pattern
import os, json, math
GID = os.environ.get('GID', 'tee-purple'); P = json.load(open(f'{W}/garments/{GID}_pattern.json'))
os.environ.setdefault('FRONT_D', '9.5'); os.environ.setdefault('BACK_D', '1.8'); os.environ['AREA'] = '1.0'
src_ = open(f'{W}/scripts/hang_newton.py').read().split("wp.init()")[0].replace("import warp as wp, newton", "").replace("from newton import Mesh", "").replace("from newton.solvers import style3d", "")
ns = {'__name__': 'x'}; sys.argv = ['x', GID]; exec(src_, ns)
pc = np.zeros((ns['nxt'], 2)); pc[:ns['N']] = ns['X']; bk = ns['bmap'][~ns['issew']]; pc[bk] = ns['Xb'][~ns['issew']]
assert len(pc) == len(Vp)
hwT = P['cfg']['width_cm'] / 2; sl = np.zeros(len(pc))
for side in ('-1', '1'):
    sv = P['info'][side]; s_ = int(side); piv = np.array(sv['pivot']); ax = np.array(sv['axis'])
    proj = (pc - piv) @ ax
    sl = np.maximum(sl, np.clip((proj + 1) / 6, 0, 1) * np.clip((s_ * pc[:, 0] - (hwT - 4)) / 5, 0, 1))
print('sleeve points', int((sl > 0.5).sum()), 'of', len(sl))
idx, w = garment_weights(Vp, F, Vbody=Bp, sleeve=sl)          # weights from the posed body, where the drape was made
A = blend(mats(pose), idx, w); Va = np.einsum('nij,nj->ni', np.linalg.inv(A), np.c_[Vp, np.ones(len(Vp))])[:, :3]
D['V'] = zup(Va); np.savez(dst, **D)
np.savez(dst.replace('.npz', '_w.npz'), V=Va, idx=idx, w=w)
chk = apply(blend(mats(pose), idx, w), Va); print('round trip err mm', np.abs(chk - Vp).max() * 1000)
