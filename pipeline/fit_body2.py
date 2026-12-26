import torch, anny, numpy as np, cv2, json, math, sys, time
from PIL import Image
torch.manual_seed(0)
HEIGHT=1.727; MASS=77.1
FR=['010','019','021','024','030','035','038','040','044','047','051','054','056','059','062','065']
YAW0=[0,-8,-35,-65,-90,-95,-110,-135,-170,-180,-195,-225,-250,-270,-285,-315]
YW=[60,3,3,3,40,3,3,3,3,60,3,3,3,40,3,3]
S=2  # downsample
m=anny.Anny(local_changes="default").to(dtype=torch.float32)
from anny.anthropometry import Anthropometry
anth=Anthropometry(m)
L=m.bone_labels; PL=m.phenotype_labels
skip=('ear','eye','nose','mouth','chin','cheek','forehead','head-','breast','bulge','nipple','measure-neck','neck-')
LC=[l for l in m.local_change_labels if not any(s in l for s in skip) and '-trans-' not in l and 'hand' not in l and 'foot' not in l and 'valgus' not in l and 'pregnant' not in l and 'navel' not in l and 'measure-wrist' not in l and 'measure-ankle' not in l]
GRP=sorted(set(l[2:] if l[:2] in ('l-','r-') else l for l in LC))
WIDEN=[i for i,g in enumerate(GRP) if any(k in g for k in ('hip-scale-horiz','hip-trans-out','buttocks','upperleg-fat','upperleg-scale-horiz','measure-hips-circ','pelvis-tone','measure-thigh-circ','hip-scale-depth'))]
print('widen groups',[GRP[i] for i in WIDEN])
GI=torch.tensor([GRP.index(l[2:] if l[:2] in ('l-','r-') else l) for l in LC])
print(len(GRP),'shape groups')
print(len(LC),'local changes used')
# ---- data
data=[]
for n in FR:
    msk=np.asarray(Image.open(f'fseg/f_{n}.png').convert('L'))
    img=np.asarray(Image.open(f'frames/f_{n}.png').convert('RGB'))
    H,W=msk.shape; h,w=H//S,W//S
    mk=cv2.resize(msk,(w,h),interpolation=cv2.INTER_AREA)>127
    hsv=cv2.cvtColor(cv2.resize(img,(w,h)),cv2.COLOR_RGB2HSV)
    shirt=(hsv[...,1]<45)&(hsv[...,2]>150)&mk
    shirt=cv2.dilate(shirt.astype(np.uint8),np.ones((5,5),np.uint8))>0
    dt_out=cv2.distanceTransform((~mk).astype(np.uint8),cv2.DIST_L2,5)
    cnts,_=cv2.findContours(mk.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    c=max(cnts,key=len)[:,0,:].astype(np.float32)
    c=c[np.linspace(0,len(c)-1,700).astype(int)]
    wsh=np.where(shirt[c[:,1].astype(int),c[:,0].astype(int)],0.25,1.0).astype(np.float32)
    ys_,_=np.where(mk); hh=ys_.max()-ys_.min(); wsh=wsh*np.where(c[:,1]>ys_.min()+0.52*hh,2.0,1.0).astype(np.float32)
    ys,xs=np.where(mk)
    if n in ('010','047'):
        ys2,_=np.where(mk); hh2=ys2.max()-ys2.min(); armband=(c[:,1]>ys2.min()+0.2*hh2)&(c[:,1]<ys2.min()+0.55*hh2)
        wsh=wsh*np.where(armband,0.0,1.0).astype(np.float32)
    data.append(dict(dt=torch.tensor(dt_out)[None,None],cont=torch.tensor(c),wc=torch.tensor(wsh),
        top=ys.min(),bot=ys.max(),cx=xs.mean(),h=h,w=w))
h,w=data[0]['h'],data[0]['w']
# ---- params
f0=930/S
ph_raw=torch.nn.Parameter(torch.tensor([[-2.5,0.9,0.0,0.0,0.0,-1.0]]))  # logits
lc_raw=torch.nn.Parameter(torch.zeros(1,len(GRP)))
POSE_B=['upperarm01.L','upperarm01.R','lowerarm01.L','lowerarm01.R','upperleg01.L','upperleg01.R','lowerleg01.L','lowerleg01.R','spine03','neck01','head','clavicle.L','clavicle.R','foot.L','foot.R']
pose_aa=torch.nn.Parameter(torch.zeros(len(POSE_B),3))
PW=torch.tensor([1,1,1,1,3,3,3,3,5,5,5,2,2,5,5],dtype=torch.float32)[:,None]
logf=torch.nn.Parameter(torch.tensor(math.log(f0)))
pitch=torch.nn.Parameter(torch.zeros(2))  # camera pitch, roll
yaw=torch.nn.Parameter(torch.tensor([math.radians(y) for y in YAW0]))
d0=[f0*HEIGHT/(D['bot']-D['top']) for D in data]
dep=torch.nn.Parameter(torch.tensor(d0))
txy=torch.nn.Parameter(torch.tensor([[ (D['cx']-w/2)*d0[i]/f0, ((D['top']+D['bot'])/2-h/2)*d0[i]/f0 ] for i,D in enumerate(data)]))
def rodrigues(aa):
    th=aa.norm(dim=-1,keepdim=True).clamp_min(1e-8); k=aa/th
    K=torch.zeros(aa.shape[0],3,3)
    K[:,0,1]=-k[:,2];K[:,0,2]=k[:,1];K[:,1,0]=k[:,2];K[:,1,2]=-k[:,0];K[:,2,0]=-k[:,1];K[:,2,1]=k[:,0]
    th=th[...,None]; I=torch.eye(3)[None]
    return I+torch.sin(th)*K+(1-torch.cos(th))*K@K
def forward():
    ph=torch.sigmoid(ph_raw)
    lc=(0.8*torch.tanh(lc_raw))[:,GI]
    P=torch.eye(4)[None,None].repeat(1,m.bone_count,1,1)
    R=rodrigues(pose_aa)
    idx=[L.index(b) for b in POSE_B]
    P=P.clone(); P[0,idx,:3,:3]=R
    out=m(pose_parameters=P,phenotype_kwargs={k:ph[:,i] for i,k in enumerate(PL)},
          local_changes_kwargs={k:lc[:,i] for i,k in enumerate(LC)})
    return out,ph,lc
def project(V,i):
    f=logf.exp(); c,s=torch.cos(yaw[i]),torch.sin(yaw[i])
    X=c*V[:,0]-s*V[:,1]; Y=s*V[:,0]+c*V[:,1]; Z=V[:,2]
    # body pelvis z=0 is at image center-ish; shift so mid-height at origin
    # camera coords before tilt: x right, y down, z depth
    xc=X+txy[i,0]; yc=-(Z-zmid)+txy[i,1]; zc=Y+dep[i]
    cp,sp=torch.cos(pitch[0]),torch.sin(pitch[0])
    yc,zc=cp*yc-sp*zc+sp*dep[i], sp*yc+cp*zc-sp*0+ (1-cp)*0
    cr,sr=torch.cos(pitch[1]),torch.sin(pitch[1])
    xc,yc=cr*xc-sr*yc, sr*xc+cr*yc
    u=f*xc/zc+w/2
    v=f*yc/zc+h/2
    return torch.stack([u,v],-1)
opt_groups=[{'params':[ph_raw,lc_raw],'lr':0.015},{'params':[pose_aa],'lr':0.02},{'params':[yaw,txy,dep,logf,pitch],'lr':0.01}]
opt=torch.optim.Adam(opt_groups)
NIT=int(sys.argv[1]) if len(sys.argv)>1 else 400
sub=torch.randperm(13718)[:3500]
with torch.no_grad():
    _o,_,_=forward(); _V=_o['vertices'][0]
    neckz=_o['bone_poses'][0][L.index('neck01')][2,3]
    headv=(_V[:,2]>neckz)
HEADOK=list(range(len(FR)))
VW=torch.where(_V[:,2]<_o['bone_poses'][0][L.index('spine03')][2,3],2.0,1.0)
subH=sub[~headv[sub]]
t0=time.time()
for it in range(NIT):
    out,ph,lc=forward()
    V=out['vertices'][0]; RV=out['rest_vertices']
    zmid=((V[:,2].max()+V[:,2].min())/2).detach()
    lsil=0; lcov=0
    for i,D in enumerate(data):
        sv=sub if i in HEADOK else subH
        uv=project(V[sv],i)
        g=torch.stack([uv[:,0]/(w-1)*2-1,uv[:,1]/(h-1)*2-1],-1)[None,None]
        dto=torch.nn.functional.grid_sample(D['dt'],g,align_corners=True,padding_mode='border')[0,0,0]
        lsil=lsil+((dto**2)*VW[sv]).mean()
        dd=torch.cdist(D['cont'],uv)          # contour -> nearest projected vertex
        mn=dd.min(1).values
        wc=D['wc']
        if i not in HEADOK:
            vh=project(V[headv],i)[:,1].max().detach()   # lowest head vertex row
            wc=wc*(D['cont'][:,1]>vh+3).float()
        lcov=lcov+(wc*mn**2).sum()/wc.sum().clamp_min(1)
    a=anth(RV)
    lh=(a['height'][0]-HEIGHT)**2*1e4
    lm=((a['mass'][0]-MASS)/MASS)**2*3000
    lreg=(lc**2).mean()*40+ (torch.relu(0.8*torch.tanh(lc_raw[0,WIDEN]))**2).sum()*60+ (pose_aa**2*PW).sum()*20
    lyaw=sum(YW[i]*(yaw[i]-math.radians(YAW0[i]))**2 for i in range(len(FR)))
    loss=3*lsil+lcov+lh+lm+lreg+lyaw*10
    opt.zero_grad(); loss.backward()
    if it<150:
        for p_ in (ph_raw,lc_raw,pose_aa): p_.grad=None
    opt.step()
    if it%25==0 or it==NIT-1:
        print(f"{it} loss {loss.item():.2f} sil {lsil.item():.2f} cov {lcov.item():.2f} H {a['height'].item():.3f} M {a['mass'].item():.1f} f {logf.exp().item()*S:.0f} ph {ph.detach().numpy().round(2)} t {time.time()-t0:.0f}s",flush=True)
torch.save(dict(pitch=pitch.data,ph_raw=ph_raw.data,lc_raw=lc_raw.data,pose_aa=pose_aa.data,logf=logf.data,yaw=yaw.data,dep=dep.data,txy=txy.data,LC=LC,GRP=GRP,POSE_B=POSE_B),'body_fit2.pt')
# overlays
with torch.no_grad():
    out,ph,lc=forward(); V=out['vertices'][0]; zmid=(V[:,2].max()+V[:,2].min())/2
    tiles=[]
    for i,n in enumerate(FR):
        img=cv2.resize(np.asarray(Image.open(f'frames/f_{n}.png').convert('RGB')),(w,h))
        uv=project(V,i).numpy()
        sil=np.zeros((h,w),np.uint8)
        [cv2.fillConvexPoly(sil,p,1) for p in uv[m.faces.numpy()].astype(np.int32)]
        mk=cv2.resize(np.asarray(Image.open(f'fseg/f_{n}.png').convert('L')),(w,h))>127
        col=np.zeros_like(img); col[(sil>0)&mk]=(255,220,0); col[(sil>0)&~mk]=(255,0,0); col[(sil==0)&mk]=(0,200,0)
        ov=np.where(col.sum(-1,keepdims=True)>0,col,img)
        iou=((sil>0)&mk).sum()/((sil>0)|mk).sum(); print(n,'IoU',round(float(iou),3))
        tiles.append(cv2.addWeighted(img,0.35,ov,0.65,0))
    Image.fromarray(np.vstack([np.hstack(tiles[:8]),np.hstack(tiles[8:])])).save('prev/fit_overlay2.jpg')
    a=anth(out['rest_vertices']); print({k:float(v) for k,v in a.items()})
