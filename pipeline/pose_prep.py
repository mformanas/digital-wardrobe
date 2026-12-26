"""A-pose drape (.npz, z-up) -> starting shape in a named pose + the posed body, for drape_newton.py."""
import sys, numpy as np
sys.path.insert(0, '/home/user/work/scripts'); from pose_tools import *
src, pose, dst = sys.argv[1:4]
D = dict(np.load(src)); Va = yup(D['V'].astype(float)); F = D['F']
idx, w = garment_weights(Va, F)
Vp = apply(blend(mats(pose), idx, w), Va)
Bp = body_posed(pose)
np.savez(dst, V=zup(Vp), F=F, UV=D['UV'], body=zup(Bp), bodyF=BODY_F)
print('posed init', Vp.shape)
