# Solve a few body poses for the Anny body by matching bone directions, and export
# per-pose bone world matrices (glTF frame) for skinning in the browser.
import sys, json, math, numpy as np, torch
which = sys.argv[1] if len(sys.argv) > 1 else 'v2'
sys.argv = ['x', '0']
if which == 'v2':
    exec(open('scripts/build_morph_body.py').read().split("V0,mass0,waist0=run(base)")[0])
    LCD = {k: torch.tensor([v]) for k, v in base.items()}; PH = ph
else:
    src = open('scripts/fit_body.py').read()
    exec(src.split('# ---- params')[0]); exec(src.split('# ---- params')[1].split('opt_groups')[0])
    st = torch.load('body_fit.pt'); PH = torch.sigmoid(st['ph_raw']); lcv = (0.8*torch.tanh(st['lc_raw']))[:, GI]
    LCD = {k: lcv[:, i] for i, k in enumerate(LC)}
L = list(m.bone_labels); NB = m.bone_count
def fwd(P):
    return m(pose_parameters=P, phenotype_kwargs={k: PH[:, i] for i, k in enumerate(PL)}, local_changes_kwargs=LCD)
def rod(aa):
    th = aa.norm(dim=-1, keepdim=True).clamp_min(1e-8); k = aa/th
    K = torch.zeros(aa.shape[0], 3, 3)
    K[:, 0, 1] = -k[:, 2]; K[:, 0, 2] = k[:, 1]; K[:, 1, 0] = k[:, 2]; K[:, 1, 2] = -k[:, 0]; K[:, 2, 0] = -k[:, 1]; K[:, 2, 1] = k[:, 0]
    th = th[..., None]; return torch.eye(3)[None] + torch.sin(th)*K + (1-torch.cos(th))*K@K
SEG = {'UA': ('upperarm01', 'lowerarm01'), 'LA': ('lowerarm01', 'wrist'), 'UL': ('upperleg01', 'lowerleg01'), 'LL': ('lowerleg01', 'foot')}
def mir(v): return (-v[0], v[1], v[2])
def both(seg, v):  # left side value, mirrored to right
    return {(seg, 'L'): v, (seg, 'R'): mir(v)}
POSES = {
  'relaxed': {**both('UA', (0.13, 0.03, -1)), **both('LA', (0.07, -0.22, -1))},
  'walking': {('UL', 'L'): (0.03, -0.36, -1), ('LL', 'L'): (0.0, -0.06, -1), ('UL', 'R'): (-0.03, 0.26, -1), ('LL', 'R'): (0.0, 0.55, -1),
              ('UA', 'L'): (0.12, 0.32, -1), ('LA', 'L'): (0.08, 0.05, -1), ('UA', 'R'): (-0.12, -0.32, -1), ('LA', 'R'): (-0.06, -0.65, -1)},
  'hands_on_hips': {**both('UA', (0.6, 0.25, -0.75)), **both('LA', (-0.5, -0.25, -0.5))},
  'arms_crossed': {('UA', 'L'): (0.3, -0.4, -1), ('LA', 'L'): (-1, -0.62, 0.25), ('UA', 'R'): (-0.3, -0.45, -1), ('LA', 'R'): (1, -0.75, 0.1)},
}
FREE = ['upperarm01', 'lowerarm01', 'upperleg01', 'lowerleg01', 'foot', 'spine03']
fidx = [i for i, l in enumerate(L) if any(l.startswith(f) for f in FREE)]
def solve(spec):
    aa = torch.zeros(len(fidx), 3, requires_grad=True)
    opt = torch.optim.Adam([aa], lr=0.03)
    tgt = [(L.index(f'{SEG[s][0]}.{side}'), L.index(f'{SEG[s][1]}.{side}'), torch.tensor(d, dtype=torch.float32)/np.linalg.norm(d)) for (s, side), d in spec.items()]
    for it in range(300):
        P = torch.eye(4)[None, None].repeat(1, NB, 1, 1).clone()
        P[0, fidx, :3, :3] = rod(aa)
        out = fwd(P); H = out['bone_poses'][0][:, :3, 3]
        loss = sum((1 - torch.dot((H[b]-H[a])/(H[b]-H[a]).norm(), d))*20 for a, b, d in tgt)
        reg = (aa**2).sum()*0.02 + sum((aa[j]**2).sum()*0.5 for j, i in enumerate(fidx) if L[i].startswith(('clavicle', 'spine', 'foot')))
        opt.zero_grad(); (loss+reg).backward(); opt.step()
    with torch.no_grad():
        P = torch.eye(4)[None, None].repeat(1, NB, 1, 1).clone(); P[0, fidx, :3, :3] = rod(aa); out = fwd(P)
    return out, float(loss)
with torch.no_grad():
    out0 = fwd(torch.eye(4)[None, None].repeat(1, NB, 1, 1))
V0 = out0['vertices'][0].numpy()
C = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)
off = (V0 @ C.T)[:, 1].min()
T = np.eye(4); T[:3, :3] = C; T[1, 3] = -off; Ti = np.linalg.inv(T)
def gl(G): return np.einsum('ij,bjk,kl->bil', T, G.astype(np.float64), Ti)
bind = gl(out0['bone_poses'][0].numpy())
res = {'T': T.round(6).tolist(), 'bones': L, 'bind': bind.reshape(NB, 16).round(6).tolist(), 'poses': {'scan': bind.reshape(NB, 16).round(6).tolist()}}
posedV = {}
for name, spec in POSES.items():
    out, ls = solve(spec); print(name, 'loss', round(ls, 3))
    res['poses'][name] = gl(out['bone_poses'][0].numpy()).reshape(NB, 16).round(6).tolist()
    posedV[name] = out['vertices'][0].numpy()
# skin weights: top 4 of Anny's 9 influences, renormalised
W = m.vertex_bone_weights.numpy(); I = m.vertex_bone_indices.numpy()
o = np.argsort(-W, 1)[:, :4]; W4 = np.take_along_axis(W, o, 1); I4 = np.take_along_axis(I, o, 1)
W4 = W4/np.clip(W4.sum(1, keepdims=True), 1e-9, None)
np.save(f'body/skin_{which}_idx.npy', I4.astype(np.uint16)); np.save(f'body/skin_{which}_w.npy', W4.astype(np.float32))
# check: my LBS in glTF frame vs Anny's own posed vertices
Vg0 = V0 @ C.T; Vg0[:, 1] -= off
G = np.array(res['poses']['relaxed']).reshape(NB, 4, 4); S = G @ np.linalg.inv(bind)
Vh = np.c_[Vg0, np.ones(len(Vg0))]
mine = sum(W4[:, k:k+1]*np.einsum('nij,nj->ni', S[I4[:, k]], Vh)[:, :3] for k in range(4))
ref = posedV['relaxed'] @ C.T; ref[:, 1] -= off
print('LBS check max err mm', round(float(np.abs(mine-ref).max()*1000), 2), 'mean', round(float(np.abs(mine-ref).mean()*1000), 3))
json.dump(res, open(f'body/poses_{which}.json', 'w'))
np.save(f'body/posed_{which}_relaxed.npy', ref)
