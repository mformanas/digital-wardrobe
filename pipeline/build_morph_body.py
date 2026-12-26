# Body v2 with per-part width morph targets (wider / narrower) for the web sliders.
import sys, json, struct, numpy as np, torch, trimesh
sys.argv=['x','0']
exec(open('scripts/export_body3.py').read().split("out=build(ph)")[0])
PARTS=[  # id, label, local-change groups, amount
 ('neck','Neck',['measure-neck-circ-incr'],0.8),
 ('shoulders','Shoulders',['measure-shoulder-dist-incr'],0.8),
 ('chest','Chest',['measure-bust-circ-incr'],0.8),
 ('waist','Waist',['measure-waist-circ-incr'],0.8),
 ('hips','Hips',['measure-hips-circ-incr'],0.8),
 ('upperarms','Upper arms',['measure-upperarm-circ-incr'],0.8),
 ('forearms','Forearms',['lowerarm-scale-horiz-incr','lowerarm-scale-depth-incr'],0.6),
 ('thighs','Thighs',['measure-thigh-circ-incr'],0.8),
 ('calves','Calves',['measure-calf-circ-incr'],0.8),
]
def strip(l): return l[2:] if l[:2] in ('l-','r-') else l
def conv(P): return np.stack([P[...,0],P[...,2],-P[...,1]],-1)
F=m.faces.numpy(); FT=m.face_texture_coordinate_indices.numpy(); UVs=m.texture_coordinates.numpy()
pairs=np.stack([F.ravel(),FT.ravel()],1); uniq,inv=np.unique(pairs,axis=0,return_inverse=True); Fu=inv.reshape(-1,3).astype(np.uint32)
ALL=list(m.local_change_labels)
base={k:float(lc[0,i]) for i,k in enumerate(LC)}
def run(d):
    with torch.no_grad():
        o=m(phenotype_kwargs={k:ph[:,i] for i,k in enumerate(PL)},local_changes_kwargs={k:torch.tensor([v]) for k,v in d.items()})
    a=anth(o['rest_vertices']); V=conv(o['vertices'][0].numpy())
    return V,float(a['mass'][0]),float(a['waist_circumference'][0])
V0,mass0,waist0=run(base); off=V0[:,1].min()
def norms(V): return trimesh.Trimesh(V,F,process=False).vertex_normals
N0=norms(V0)
targets=[]; meta=[]
for pid,label,groups,amt in PARTS:
    labs=[l for l in ALL if strip(l) in groups]
    assert labs,pid
    rec=dict(id=pid,label=label)
    for sgn,name in ((1,'wider'),(-1,'narrower')):
        dx=dict(base)
        for l in labs: dx[l]=float(np.clip(dx.get(l,0.0)+sgn*amt,-1,1))
        V,ms,wc=run(dx); N=norms(V)
        dP=(V-V0)[uniq[:,0]].astype(np.float32); dN=(N-N0)[uniq[:,0]].astype(np.float32)
        targets.append((f'{pid}_{name}',dP,dN))
        rec[name]=dict(mass_kg=ms-mass0,waist_cm=(wc-waist0)*100,max_mm=float(np.linalg.norm(dP,axis=1).max()*1000))
    meta.append(rec); print(pid,{k:rec[k] for k in ('wider','narrower')})
# ---- write GLB by hand (sparse morph targets)
Vb=V0.copy(); Vb[:,1]-=off
P=Vb[uniq[:,0]].astype(np.float32); Nn=N0[uniq[:,0]].astype(np.float32); UV=UVs[uniq[:,1]].astype(np.float32).copy()
UV[:,1]=1-UV[:,1]
blob=bytearray(); views=[]; accs=[]
def add_view(arr,target=None):
    while len(blob)%4: blob.append(0)
    b=arr.tobytes(); v=dict(buffer=0,byteOffset=len(blob),byteLength=len(b))
    if target: v['target']=target
    blob.extend(b); views.append(v); return len(views)-1
def add_acc(arr,typ,ctype,minmax=False,target=None):
    a=dict(bufferView=add_view(arr,target),componentType=ctype,count=int(arr.shape[0]),type=typ)
    if minmax: a['min']=arr.min(0).tolist(); a['max']=arr.max(0).tolist()
    accs.append(a); return len(accs)-1
def add_sparse(d,thr):
    idx=np.where(np.abs(d).max(1)>thr)[0].astype(np.uint32)
    a=dict(componentType=5126,count=int(d.shape[0]),type='VEC3',min=d.min(0).tolist(),max=d.max(0).tolist())
    if len(idx):
        a['sparse']=dict(count=int(len(idx)),indices=dict(bufferView=add_view(idx),componentType=5125),values=dict(bufferView=add_view(np.ascontiguousarray(d[idx]))))
    accs.append(a); return len(accs)-1
aP=add_acc(P,'VEC3',5126,True,34962); aN=add_acc(Nn,'VEC3',5126,False,34962); aT=add_acc(UV,'VEC2',5126,False,34962)
aI=add_acc(Fu.ravel(),'SCALAR',5125,False,34963)
tg=[]
for name,dP,dN in targets:
    tg.append(dict(POSITION=add_sparse(dP,1e-5),NORMAL=add_sparse(dN,2e-3)))
skin=[125,82,70]; lin=lambda c:((c/255+0.055)/1.055)**2.4
gl=dict(asset=dict(version='2.0',generator='digital-wardrobe build_morph_body.py'),scene=0,scenes=[dict(nodes=[0])],
 nodes=[dict(mesh=0,name='Manas_body')],
 meshes=[dict(name='body',primitives=[dict(attributes=dict(POSITION=aP,NORMAL=aN,TEXCOORD_0=aT),indices=aI,material=0,targets=tg)],
   weights=[0.0]*len(tg),extras=dict(targetNames=[t[0] for t in targets]))],
 materials=[dict(name='skin',pbrMetallicRoughness=dict(baseColorFactor=[lin(c) for c in skin]+[1.0],metallicFactor=0.0,roughnessFactor=0.55))],
 accessors=accs,bufferViews=views,buffers=[dict(byteLength=0)])
while len(blob)%4: blob.append(0)
gl['buffers'][0]['byteLength']=len(blob)
js=json.dumps(gl,separators=(',',':')).encode()
while len(js)%4: js+=b' '
glb=struct.pack('<III',0x46546C67,2,12+8+len(js)+8+len(blob))+struct.pack('<II',len(js),0x4E4F534A)+js+struct.pack('<II',len(blob),0x004E4942)+bytes(blob)
open('body/manas_body_v2_morph.glb','wb').write(glb)
json.dump(dict(base=dict(mass_kg=mass0,waist_cm=waist0*100,height_cm=172.7),parts=meta),open('body/body_v2_morph.json','w'),indent=1)
print('glb MB',len(glb)/1e6)
