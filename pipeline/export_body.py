import torch, numpy as np, trimesh, json, sys
sys.argv=['x','0']
src=open('scripts/fit_body.py').read()
exec(src.split('# ---- params')[0]); exec(src.split('# ---- params')[1].split('opt_groups')[0])
st=torch.load('body_fit.pt'); ph_raw.data=st['ph_raw']; lc_raw.data=st['lc_raw']
with torch.no_grad():
    ph=torch.sigmoid(ph_raw); lc=(0.8*torch.tanh(lc_raw))[:,GI]
    out=m(phenotype_kwargs={k:ph[:,i] for i,k in enumerate(PL)},local_changes_kwargs={k:lc[:,i] for i,k in enumerate(LC)})
    V=out['vertices'][0].numpy(); a=anth(out['rest_vertices'])
    bones=out['bone_poses'][0].numpy()
# to glTF frame: Y up, facing +Z, feet at y=0, metres
def conv(P): return np.stack([P[...,0],P[...,2],-P[...,1]],-1)
Vg=conv(V); off=Vg[:,1].min(); Vg[:,1]-=off
tm=trimesh.Trimesh(Vg,m.faces.numpy(),process=False)
skin=[125,82,70,255]
lin=lambda c:((c/255+0.055)/1.055)**2.4
skin_lin=[int(round(lin(c)*255)) for c in skin[:3]]+[255]
tm.visual=trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(name='skin',baseColorFactor=skin_lin,roughnessFactor=0.55,metallicFactor=0.0))
_=tm.vertex_normals
tm.export('body/manas_body_apose.glb'); tm.export('body/manas_body_apose.obj')
heads={b:(conv(bones[i][:3,3])-[0,off,0]).round(4).tolist() for i,b in enumerate(L)}
info=dict(height_m=float(a['height']),mass_kg=float(a['mass']),waist_circ_m=float(a['waist_circumference']),
  phenotype={k:float(ph[0,i]) for i,k in enumerate(PL)},
  local_changes={k:float(lc[0,i]) for i,k in enumerate(LC) if abs(float(lc[0,i]))>0.05},bone_heads=heads,skin_rgb=skin[:3])
json.dump(info,open('body/body_info.json','w'),indent=1)
print({k:info[k] for k in ['height_m','mass_kg','waist_circ_m','phenotype']}, Vg.min(0).round(2),Vg.max(0).round(2))
