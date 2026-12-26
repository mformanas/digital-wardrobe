# Joint (bone head) shifts for each morph target of body v2, so posed joints follow the body sliders.
import json, numpy as np, torch, sys
src = open('scripts/build_morph_body.py').read().split('# ---- write GLB')[0]
src = src.replace("print(pid,{k:rec[k] for k in ('wider','narrower')})", "pass").replace("print(name,gmeta[name])", "pass")
HEADS = {}
src = src.replace("    a=anth(o['rest_vertices']); V=conv(o['vertices'][0].numpy())",
                  "    a=anth(o['rest_vertices']); V=conv(o['vertices'][0].numpy()); HEADS['last']=conv(o['bone_poses'][0][:,:3,3].numpy())")
src = src.replace("    a=anth(o['rest_vertices'])\n    return conv(", "    a=anth(o['rest_vertices']); HEADS['last']=conv(o['bone_poses'][0][:,:3,3].numpy())\n    return conv(")
src = src.replace("        targets.append((f'{pid}_{name}',dP,dN))", "        targets.append((f'{pid}_{name}',dP,dN)); SH[f'{pid}_{name}']=HEADS['last']")
src = src.replace("    targets.append((name,dP,dN))\n    gmeta", "    targets.append((name,dP,dN)); SH[name]=HEADS['last']\n    gmeta")
src = src.replace("V0,mass0,waist0=run(base); off", "V0,mass0,waist0=run(base); H0b=HEADS['last']; off")
SH = {}
exec(src)
json.dump({k: np.round(v - H0b, 5).tolist() for k, v in SH.items()}, open('body/joint_shifts_v2.json', 'w'))
print(len(SH), {k: round(float(np.abs(v - H0b).max() * 100), 1) for k, v in SH.items()})
