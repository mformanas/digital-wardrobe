"""Sew and drape one garment pattern on the body with Blender cloth. usage: python drape.py <gid> [collider.glb ...]"""
import bpy, bmesh, json, math, sys, os, numpy as np, mathutils
args=sys.argv[1:]
GID=args[0]; EXTRA=args[1:]
W='/home/user/work'
P=json.load(open(f'{W}/garments/{GID}_pattern.json'))
cfg=P['cfg']; kind=cfg['kind']
BODY=json.load(open(f'{W}/body/body_info.json'))['bone_heads']
def bl(k): x,y,z=BODY[k]; return np.array([x,-z,y])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
# ---- body collider
bpy.ops.import_scene.gltf(filepath=f'{W}/body/manas_body_apose.glb')
body=[o for o in sc.objects if o.type=='MESH'][0]; body.name='body'
def add_collision(o,outer=0.006):
    m=o.modifiers.new('col','COLLISION'); o.collision.thickness_outer=outer; o.collision.thickness_inner=0.01; o.collision.cloth_friction=20; o.collision.damping=0.5
add_collision(body)
for f in EXTRA:
    before=set(sc.objects); bpy.ops.import_scene.gltf(filepath=f)
    for o in set(sc.objects)-before:
        if o.type=='MESH': add_collision(o,0.004)
# floor
bpy.ops.mesh.primitive_plane_add(size=4,location=(0,0,0)); floor=bpy.context.object; add_collision(floor,0.002)
# ---- pattern -> 3D panels
V2=np.array(P['v2']); T=np.array(P['tris']); nb=P['nb']; tags=P['tags']
X=V2[:,0].copy(); Y=V2[:,1].copy()
info=P['info']
if kind=='top':
    torso_hw=cfg['width_cm']/2
    for side in ('-1','1'):
        sv=info[side]; s=int(side); piv=np.array(sv['pivot']); ax=np.array(sv['axis'])
        d=math.radians(P['arm_angle']-sv['angle'])*s
        rel=np.stack([X-piv[0],Y-piv[1]],1)
        proj=rel@ax
        w=np.clip((proj+2)/10,0,1)*np.clip((s*X-(torso_hw-3))/5,0,1)
        th=w*d; c,sn=np.cos(th),np.sin(th)
        rx=c*rel[:,0]-sn*rel[:,1]; ry=sn*rel[:,0]+c*rel[:,1]
        X=np.where(w>0,piv[0]+rx,X); Y=np.where(w>0,piv[1]+ry,Y)
    Ztop=bl('neck01')[2]+0.06
    Zof=lambda y: Ztop-y/100
else:
    cy=info['crotch_y']
    for s in (-1,1):
        side=(X*s>0)
        # current leg axis: from crotch to the leg hem midpoint
        hem=[i for i in range(nb) if tags[i]=='leg' and V2[i,0]*s>0]
        hm=V2[hem].mean(0); piv=np.array([s*3.0,cy])
        cur=math.degrees(math.atan2(s*(hm[0]-piv[0]),hm[1]-piv[1]))
        d=math.radians(max(P['leg_angle']+8,cur-6)-cur)
        rel=np.stack([X-piv[0],Y-piv[1]],1)
        w=np.clip((Y-(cy-8))/16,0,1)*side
        th=-w*d*s; c,sn=np.cos(th),np.sin(th)
        rx=c*rel[:,0]-sn*rel[:,1]; ry=sn*rel[:,0]+c*rel[:,1]
        X=np.where(w>0,piv[0]+rx,X); Y=np.where(w>0,piv[1]+ry,Y)
    Ztop=1.0
    Zof=lambda y: Ztop-y/100
Bv=np.array(body.data.vertices[0].co)  # dummy
bco=np.array([v.co[:] for v in body.data.vertices]); 
# body occupancy in Y within the garment's height range
zr=(max(Zof(Y.max()),0.35),Ztop)
sel=(bco[:,2]>zr[0])&(bco[:,2]<zr[1])&(np.abs(bco[:,0])<np.abs(X).max()/100)
yf=bco[sel,1].min()-0.04; yb=bco[sel,1].max()+0.04
n=len(X)
front=np.stack([X/100,np.full(n,yf),Zof(Y)],1)
back=np.stack([X/100,np.full(n,yb),Zof(Y)],1)
verts=np.concatenate([front,back]).tolist()
faces=[list(t) for t in T]+[list(t[::-1]+n) for t in T]
sew=[(i,i+n) for i in range(nb) if tags[i]=='']
hood_off=None
if 'hood' in P:
    H=P['hood']; hv=np.array(H['v2']); hn=len(hv); hood_off=2*n
    hz=Zof(hv[:,1]); 
    # flip the hood down behind the back: mirror its height about the neck line and place behind
    neck_y=min(V2[i,1] for i in range(nb) if tags[i]=='neck')
    hood3=np.stack([hv[:,0]/100,np.full(hn,yb+0.03),Zof(2*neck_y-hv[:,1])],1)
    verts+=hood3.tolist(); faces+=[list(np.array(t)+hood_off) for t in H['tris']]
    # sew hood boundary points near the neckline to the back-panel neck vertices
    neck_ids=[i+n for i in range(nb) if tags[i]=='neck']
    nk=np.array([back[i-n] for i in neck_ids])
    for j in range(H['nb']):
        p=hood3[j]
        if abs(p[2]-Zof(neck_y))<0.03:
            k=np.argmin(np.linalg.norm(nk-p,axis=1)); sew.append((hood_off+j,neck_ids[k]))
me=bpy.data.meshes.new(GID); me.from_pydata(verts,sew,faces); me.update()
ob=bpy.data.objects.new(GID,me); sc.collection.objects.link(ob)
# UVs
uv=me.uv_layers.new(name='UVMap')
uvF=np.array(P['uvF']); uvB=np.array(P['uvB'])
UV=np.concatenate([uvF,uvB]+([np.array(P['hood']['uv'])] if 'hood' in P else []))
for poly in me.polygons:
    for li in poly.loop_indices:
        uv.data[li].uv=UV[me.loops[li].vertex_index]
for p in me.polygons: p.use_smooth=True
# ---- cloth
MAT=dict(cotton_jersey=dict(mass=0.15,tension=20,compression=20,shear=8,bending=0.3,thick=0.0015),
         fleece=dict(mass=0.30,tension=30,compression=30,shear=15,bending=1.2,thick=0.004),
         twill=dict(mass=0.30,tension=50,compression=50,shear=25,bending=2.5,thick=0.0025),
         denim=dict(mass=0.30,tension=120,compression=120,shear=60,bending=8.0,thick=0.003))[cfg['material']]
cl=ob.modifiers.new('cloth','CLOTH'); s=cl.settings
s.quality=10; s.mass=MAT['mass']; s.air_damping=2.0
s.tension_stiffness=MAT['tension']; s.compression_stiffness=MAT['compression']; s.shear_stiffness=MAT['shear']; s.bending_stiffness=MAT['bending']
s.tension_damping=10; s.compression_damping=10; s.shear_damping=10
s.use_sewing_springs=True; s.sewing_force_max=8.0
s.shrink_min=0.0
cs=cl.collision_settings; cs.collision_quality=4; cs.distance_min=0.004; cs.use_self_collision=False
NF=int(os.environ.get('NF','90'))
pc=cl.point_cache; pc.frame_start=1; pc.frame_end=NF
ew=s.effector_weights
ew.gravity=0.0
if kind=='top':
    ew.keyframe_insert('gravity',frame=1); ew.keyframe_insert('gravity',frame=int(os.environ.get('G0','60'))); ew.gravity=1.0; ew.keyframe_insert('gravity',frame=int(os.environ.get('G0','60'))+20)
sc.frame_start=1; sc.frame_end=NF
import time; t0=time.time()
def snap(tag):
    dg=bpy.context.evaluated_depsgraph_get(); mm=bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    tmp=bpy.data.objects.new('snap',mm); sc.collection.objects.link(tmp)
    for o in sc.objects: o.select_set(False)
    tmp.select_set(True); bpy.context.view_layer.objects.active=tmp
    bpy.ops.export_scene.gltf(filepath=f'{W}/garments/snap_{GID}_{tag}.glb',use_selection=True)
    bpy.data.objects.remove(tmp)
SNAPS=[int(x) for x in os.environ.get('SNAPS','').split(',') if x]
for f in range(1,NF+1):
    sc.frame_set(f)
    if f in SNAPS: snap(f)
    if f%15==0: print(GID,'frame',f,round(time.time()-t0),'s',flush=True)
# ---- stage A result -> welded mesh
def bake(o,name):
    dg=bpy.context.evaluated_depsgraph_get(); mm=bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    r=bpy.data.objects.new(name,mm); sc.collection.objects.link(r); return r
res=bake(ob,GID+'_sewn'); m2=res.data
vg=res.vertex_groups.new(name='pin')
if kind=='pants':
    pin=[i for i in range(nb) if tags[i]=='waist']; pin=pin+[i+n for i in pin]
    vg.add(pin,1.0,'REPLACE')
else:
    yct=min(V2[i,1] for i in range(nb) if tags[i]=='neck')
    pin=[i for i in range(nb) if tags[i] in ('','neck') and V2[i,1]<yct+7 and abs(V2[i,0])<cfg['width_cm']/2+2]
    pin=pin+[i+n for i in pin]
    if os.environ.get("PINTOP"): vg.add(pin,1.0,"REPLACE")
bm=bmesh.new(); bm.from_mesh(m2); bm.verts.ensure_lookup_table()
targetmap={}
for a_,b_ in sew:
    va,vb=bm.verts[a_],bm.verts[b_]
    if (va.co-vb.co).length<float(os.environ.get("WELD","0.04")):
        mid=(va.co+vb.co)/2; va.co=mid; vb.co=mid; targetmap[vb]=va
for e in [e for e in bm.edges if not e.link_faces]: bm.edges.remove(e)
bmesh.ops.weld_verts(bm,targetmap=targetmap)
bm.to_mesh(m2); bm.free()
print('stage A done, open seams:',len(sew)-len(targetmap),flush=True)
bpy.data.objects.remove(ob)
# ---- stage B: gravity drape on the closed garment (pants only)
if kind=='pants':
  pass
for f in [sc.frame_start]: pass
SKIPB=False
cl=None if SKIPB else res.modifiers.new('cloth','CLOTH'); s2=cl.settings if cl else None
if not SKIPB:
    for k_ in ['quality','mass','air_damping','tension_stiffness','compression_stiffness','shear_stiffness','bending_stiffness','tension_damping','compression_damping','shear_damping']:
        setattr(s2,k_,getattr(s,k_)) if False else None
    s2.quality=10; s2.mass=MAT['mass']; s2.air_damping=2.0
    s2.tension_stiffness=MAT['tension']; s2.compression_stiffness=MAT['compression']; s2.shear_stiffness=MAT['shear']; s2.bending_stiffness=MAT['bending']
    s2.vertex_group_mass='pin'; s2.pin_stiffness=1.0
    cs=cl.collision_settings; cs.collision_quality=4; cs.distance_min=0.004; cs.use_self_collision=False
    NB=int(os.environ.get('NB','60'))
    cl.point_cache.frame_start=1; cl.point_cache.frame_end=NB
    sc.frame_set(1)
    for f in range(1,NB+1):
        sc.frame_set(f)
        if f%15==0: print(GID,'drape frame',f,round(time.time()-t0),'s',flush=True)
if not SKIPB:
    fin=bake(res,GID+'_draped'); bpy.data.objects.remove(res); res=fin; m2=res.data
for p in m2.polygons: p.use_smooth=True
# ---- material
mat=bpy.data.materials.new(GID); mat.use_nodes=True; mat.use_backface_culling=False
nt=mat.node_tree; bsdf=nt.nodes['Principled BSDF']
tex=nt.nodes.new('ShaderNodeTexImage'); tex.image=bpy.data.images.load(f'{W}/garments/{GID}_albedo.jpg')
nt.links.new(tex.outputs['Color'],bsdf.inputs['Base Color'])
ntex=nt.nodes.new('ShaderNodeTexImage'); ntex.image=bpy.data.images.load(f'{W}/garments/{GID}_normal.jpg'); ntex.image.colorspace_settings.name='Non-Color'
nm=nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value=0.35
nt.links.new(ntex.outputs['Color'],nm.inputs['Color']); nt.links.new(nm.outputs['Normal'],bsdf.inputs['Normal'])
bsdf.inputs['Roughness'].default_value={'denim':0.85,'fleece':0.95,'twill':0.8,'cotton_jersey':0.9}[cfg['material']]
m2.materials.append(mat)
# light thickness for realism
so=res.modifiers.new('thick','SOLIDIFY'); so.thickness=MAT['thick']; so.offset=1.0
# export garment only
for o in sc.objects: o.select_set(False)
res.select_set(True); bpy.context.view_layer.objects.active=res
os.makedirs(f'{W}/garments/glb',exist_ok=True)
bpy.ops.export_scene.gltf(filepath=f'{W}/garments/glb/{GID}.glb',use_selection=True,export_apply=True,export_image_format='JPEG',export_jpeg_quality=88)
bpy.ops.wm.save_as_mainfile(filepath=f'{W}/garments/{GID}.blend')
print('done',GID,len(m2.vertices),'verts',round(time.time()-t0),'s')
