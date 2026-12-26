# Clean body: keep fitted proportions (lengths), drop shape changes that came from loose clothes,
# then re-solve the 'weight' phenotype so mass stays at 77.1 kg.
import torch, numpy as np, trimesh, json, sys
sys.argv=['x','0']
src=open('scripts/fit_body2.py').read()
exec(src.split('# ---- data')[0])
st=torch.load('body_fit2.pt')
ph=torch.sigmoid(st['ph_raw']).clone(); lcg=(0.8*torch.tanh(st['lc_raw'])).clone()
KEEP=('vert','height','length','dist','napetowaist','waist-up','shoulder-dist')
DROP_LIMB=('fat','horiz','circ','depth','muscle')
for i,g in enumerate(GRP):
    keep=any(k in g for k in KEEP)
    if keep: lcg[0,i]*=0.7
    elif g.startswith('torso') or g.startswith('measure-waist') or g.startswith('stomach'):
        lcg[0,i]*=0.4
    else: lcg[0,i]=0
lc=lcg[:,GI]
MASS=77.1; HEIGHT=1.727
wi=PL.index('weight'); hi=PL.index('height')
def build(ph):
    with torch.no_grad():
        return m(phenotype_kwargs={k:ph[:,i] for i,k in enumerate(PL)},local_changes_kwargs={k:lc[:,i] for i,k in enumerate(LC)})
for it in range(3):
    lo,hi_=0.3,1.0
    for _ in range(18):
        ph[0,wi]=(lo+hi_)/2; a=anth(build(ph)['rest_vertices'])
        if a['mass'][0]>MASS: hi_=ph[0,wi].item()
        else: lo=ph[0,wi].item()
    lo,hi2=0.0,1.0
    for _ in range(18):
        ph[0,hi]=(lo+hi2)/2; a=anth(build(ph)['rest_vertices'])
        if a['height'][0]>HEIGHT: hi2=ph[0,hi].item()
        else: lo=ph[0,hi].item()
out=build(ph); a=anth(out['rest_vertices'])
V=out['vertices'][0].numpy(); bones=out['bone_poses'][0].numpy()
def conv(P): return np.stack([P[...,0],P[...,2],-P[...,1]],-1)
Vg=conv(V); off=Vg[:,1].min(); Vg[:,1]-=off
F=m.faces.numpy(); FT=m.face_texture_coordinate_indices.numpy(); UVs=m.texture_coordinates.numpy()
pairs=np.stack([F.ravel(),FT.ravel()],1); uniq,inv=np.unique(pairs,axis=0,return_inverse=True)
tm=trimesh.Trimesh(Vg[uniq[:,0]],inv.reshape(-1,3),process=False)
skin=[125,82,70]; lin=lambda c:((c/255+0.055)/1.055)**2.4
tm.visual=trimesh.visual.TextureVisuals(uv=UVs[uniq[:,1]],material=trimesh.visual.material.PBRMaterial(name='skin',baseColorFactor=[int(round(lin(c)*255)) for c in skin]+[255],roughnessFactor=0.55,metallicFactor=0.0))
Nfull=trimesh.Trimesh(Vg,F,process=False).vertex_normals
tm.vertex_normals=Nfull[uniq[:,0]]
tm.export('body/manas_body_v3.glb')
heads={b:(conv(bones[i][:3,3])-[0,off,0]).round(4).tolist() for i,b in enumerate(L)}
info=dict(height_m=float(a['height']),mass_kg=float(a['mass']),waist_circ_m=float(a['waist_circumference']),
  phenotype={k:float(ph[0,i]) for i,k in enumerate(PL)},bone_heads=heads,skin_rgb=skin,
  note='Proportions from video fit; limb/hip girth from phenotype only (loose clothing in video).')
json.dump(info,open('body/body_info_v3.json','w'),indent=1)
print({k:info[k] for k in ['height_m','mass_kg','waist_circ_m','phenotype']})
