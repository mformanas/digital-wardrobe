"""Drape made in a named pose (.npz, z-up) -> the same garment in the A-pose bind, with the bone weights that undo the pose exactly.
Writes <dst> (z-up, for hang_scene2) and <dst>_w.npz (bind points y-up, bone idx, weights) for garment_web."""
import sys, numpy as np
sys.path.insert(0, '/home/user/work/scripts'); from pose_tools import *
src, pose, dst = sys.argv[1:4]
D = dict(np.load(src)); Vp = yup(D['V'].astype(float)); F = D['F']
Bp = body_posed(pose)
idx, w = garment_weights(Vp, F, Vbody=Bp)          # weights from the posed body, where the drape was made
A = blend(mats(pose), idx, w); Va = np.einsum('nij,nj->ni', np.linalg.inv(A), np.c_[Vp, np.ones(len(Vp))])[:, :3]
D['V'] = zup(Va); np.savez(dst, **D)
np.savez(dst.replace('.npz', '_w.npz'), V=Va, idx=idx, w=w)
chk = apply(blend(mats(pose), idx, w), Va); print('round trip err mm', np.abs(chk - Vp).max() * 1000)
