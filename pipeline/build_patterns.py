"""Turn each flat-lay front/back cutout into a 2D sewing pattern (front + back panel), UVs and a texture atlas."""
import numpy as np, cv2, json, triangle, math, sys
from PIL import Image
IN='ironed'; OUT='garments'
BODY=json.load(open('body/body_info.json'))['bone_heads']
def bl(k): x,y,z=BODY[k]; return np.array([x,-z,y])
ARM_ANG=math.degrees(math.atan2(-(bl('wrist.L')[2]-bl('upperarm01.L')[2]),bl('wrist.L')[0]-bl('upperarm01.L')[0]))  # deg below horizontal
LEG_ANG=math.degrees(math.atan2(bl('foot.L')[0]-bl('upperleg01.L')[0],bl('upperleg01.L')[2]-bl('foot.L')[2]))       # deg out from vertical
CFG={
 'tee-purple':dict(kind='top',width_cm=57,neck_hw=11,cuff=True,sleeve='short',material='cotton_jersey'),
 'tee-black': dict(kind='top',width_cm=58,neck_hw=11,cuff=True,sleeve='short',material='cotton_jersey'),
 'hoodie':    dict(kind='top',width_cm=56,neck_hw=10.5,cuff=True,sleeve='long',hood=True,material='fleece'),
 'jacket':    dict(kind='top',width_cm=58,length_cm=70,neck_hw=9.0,cuff=True,sleeve='long',material='twill'),
 'jeans':     dict(kind='pants',width_cm=44,length_cm=106,material='denim'),
}
def bleed(rgb,a):
    """extend garment colours outward so UVs near the edge never sample background"""
    out=rgb.astype(np.float32).copy(); w=(a>0.5).astype(np.float32)
    for s in [2,4,8,16,32,64,128]:
        num=cv2.GaussianBlur(out*w[...,None],(0,0),s); den=cv2.GaussianBlur(w,(0,0),s)[...,None]
        fill=(w<0.5)&(den[...,0]>1e-3)
        out[fill]=(num/np.maximum(den,1e-6))[fill]; w=np.maximum(w,(den[...,0]>1e-3).astype(np.float32))
    return out
def delight(rgb,a,strength=0.5):
    """soften large flat-lay wrinkle shading, keep weave, prints and colour"""
    lum=rgb.mean(-1)+1; m=(a>0.5).astype(np.float32)
    bl_=cv2.GaussianBlur(lum*m,(0,0),70)/np.maximum(cv2.GaussianBlur(m,(0,0),70),1e-3)
    mean=(lum*m).sum()/m.sum()
    g=np.clip((mean/np.maximum(bl_,1))**strength,0.75,1.35)
    return np.clip(rgb*g[...,None],0,255)
def run_width(mask,row,cx):
    r=mask[row]; 
    if not r[cx]: 
        xs=np.where(r)[0]; cx=xs[np.argmin(abs(xs-cx))]
    l=cx; 
    while l>0 and r[l-1]: l-=1
    rr=cx
    while rr<len(r)-1 and r[rr+1]: rr+=1
    return l,rr
for gid,cfg in CFG.items():
    F=np.asarray(Image.open(f'{IN}/{gid}_front.png')).astype(np.float32)
    B=np.asarray(Image.open(f'{IN}/{gid}_back.png')).astype(np.float32)[:,::-1]   # mirror: seen from behind
    N=F.shape[0]
    fm=F[...,3]>127; bm=B[...,3]>127
    ys,xs=np.where(fm); top,bot=ys.min(),ys.max()
    # torso measurement row and centre
    if cfg['kind']=='top':
        row=int(top+0.62*(bot-top))
    else:
        row=int(top+0.02*(bot-top))
    l,r=run_width(fm,row,int(xs.mean()))
    cx=(l+r)/2; s=cfg['width_cm']/(r-l)      # cm per pixel
    if cfg['kind']=='pants': cx=xs.mean()
    if 'length_cm' in cfg: s=cfg['length_cm']/(bot-top); cfg=dict(cfg,width_cm=(r-l)*s)
    # --- symmetrise outline with averaged signed distance (front mask)
    k=4; small=cv2.resize(fm.astype(np.uint8),(N//k,N//k),interpolation=cv2.INTER_AREA)>0
    def sdf(m): return cv2.distanceTransform(m.astype(np.uint8),cv2.DIST_L2,5)-cv2.distanceTransform((~m).astype(np.uint8),cv2.DIST_L2,5)
    cxs=cx/k
    M=np.float32([[-1,0,2*cxs],[0,1,0]])
    sm=cv2.warpAffine(small.astype(np.uint8),M,(N//k,N//k))>0
    sd=(sdf(small)+sdf(sm))/2
    sd=cv2.GaussianBlur(sd.astype(np.float32),(0,0),max(1.0,0.8/(s*k)))   # smooth the outline (ironed edges)
    sym=sd>0
    sym=cv2.morphologyEx(sym.astype(np.uint8),cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    n_,lab,st,_=cv2.connectedComponentsWithStats(sym); sym=(lab==1+np.argmax(st[1:,4])).astype(np.uint8)
    hood_cut=None
    if cfg['kind']=='pants':
        # carve the crotch slit up to the real rise
        ys2=np.where(sym.any(1))[0]; t2=ys2.min()
        r0=t2+int(cfg.get('rise_cm',28)/(s*k)); hw=max(1,int(0.5/(s*k)))
        sym[r0:,int(cxs)-hw:int(cxs)+hw+1]=0
        n_,lab,st,_=cv2.connectedComponentsWithStats(sym); sym=(lab==1+np.argmax(st[1:,4])).astype(np.uint8)
    if cfg.get('hood'):
        # remove the hood: cut the centre region above the shoulder line
        ys2=np.where(sym.any(1))[0]; t2=ys2.min()
        colc=sym[:,int(cxs)]; 
        # shoulder line: highest row at x = cx +/- 14cm
        xo=int(cxs+14/(s*k)); sh=np.where(sym[:,xo])[0].min()
        hood_cut=sh+int(3/(s*k))
        hw=int(11/(s*k))
        hood_region=np.zeros_like(sym); hood_region[:hood_cut,int(cxs)-hw*2:int(cxs)+hw*2+1]=1
        hood_mask=sym&hood_region
        sym=sym&(1-hood_region)
        n_,lab,st,_=cv2.connectedComponentsWithStats(sym); sym=(lab==1+np.argmax(st[1:,4])).astype(np.uint8)
    cnts,_=cv2.findContours(sym,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    c=max(cnts,key=len)[:,0,:].astype(np.float64)*k+k/2   # full-res px
    c=cv2.approxPolyDP(c.astype(np.float32),0.35/s,True)[:,0,:].astype(np.float64)
    # resample to <=1.4cm spacing
    pts=[]
    step=1.4/s
    for i in range(len(c)):
        p,q=c[i],c[(i+1)%len(c)]; n=max(1,int(math.ceil(np.linalg.norm(q-p)/step)))
        for t in range(n): pts.append(p+(q-p)*t/n)
    P=np.array(pts)
    segs=np.array([[i,(i+1)%len(P)] for i in range(len(P))])
    tri=triangle.triangulate(dict(vertices=P,segments=segs),f'pq28Ya{(1.6/s)**2*0.5:.2f}')
    V2=tri['vertices']; T=tri['triangles']
    nb=len(P)  # boundary vertices are the first nb (Y flag keeps them)
    assert np.allclose(V2[:nb],P)
    # --- to cm, centred at (cx, top)
    ys_s=np.where(sym.any(1))[0]; topp=ys_s.min()*k
    cm=np.stack([(V2[:,0]-cx)*s,(V2[:,1]-topp)*s],1)   # x right, y down, cm
    bcm=cm[:nb]
    H=cm[:,1].max(); Wd=cm[:,0].max()-cm[:,0].min()
    # --- openings
    opening=np.zeros(nb,bool); tag=['']*nb
    if cfg['kind']=='top':
        torso_hw=cfg['width_cm']/2
        yc_top=bcm[np.abs(bcm[:,0])<cfg['neck_hw'],1].min()
        neck=(np.abs(bcm[:,0])<cfg['neck_hw'])&(bcm[:,1]<yc_top+ (14 if cfg.get('hood') else 7))
        hem=(bcm[:,1]>H-2.2)&(np.abs(bcm[:,0])<torso_hw+3)
        for i in np.where(neck)[0]: tag[i]='neck'
        for i in np.where(hem)[0]: tag[i]='hem'
        sleeves={}
        for side in (-1,1):
            sel=np.where(bcm[:,0]*side>torso_hw+2)[0]
            piv=np.array([side*(torso_hw-3),yc_top+8])
            d=bcm[sel]-piv; tip=sel[np.argmax(np.linalg.norm(d,axis=1))]
            ax=(bcm[tip]-piv)/np.linalg.norm(bcm[tip]-piv)
            proj=(bcm[sel]-piv)@ax
            cuff=sel[proj>proj.max()-2.0]
            for i in cuff: tag[i]='cuff'
            ang=math.degrees(math.atan2(ax[1],abs(ax[0])))   # deg below horizontal (y down)
            # armpit = boundary point on that side, below the sleeve, closest to pivot, inside torso band
            sleeves[side]=dict(pivot=piv.tolist(),axis=ax.tolist(),angle=ang,length=float(proj.max()))
        opening=np.array([t!='' for t in tag])
    else:
        waist=bcm[:,1]<2.0
        for i in np.where(waist)[0]: tag[i]='waist'
        crotch_y=None
        for side in (-1,1):
            sel=np.where(bcm[:,0]*side>0)[0]
            lo=sel[np.argmax(bcm[sel,1])]
            chain=[lo]
            for dirn in (1,-1):
                j=lo
                for _ in range(80):
                    jn=(j+dirn)%nb; d=bcm[jn]-bcm[j]
                    if abs(d[1])>abs(d[0])*0.75 or bcm[jn,1]<bcm[lo,1]-15: break
                    chain.append(jn); j=jn
            for i in chain: tag[i]='leg'
        opening=np.array([t!='' for t in tag])
        # crotch apex: highest boundary point near centre below waist region
        cen=np.where((np.abs(bcm[:,0])<6)&(bcm[:,1]>15))[0]
        crotch_y=float(bcm[cen,1].min()) if len(cen) else H*0.35
        sleeves={'crotch_y':crotch_y}
    # --- texture atlas: left half = front, right half = back(mirrored, aligned to front bbox)
    Fr=bleed(F[...,:3],F[...,3]/255)
    Br=bleed(B[...,:3],B[...,3]/255)
    def bbox(m): ys,xs=np.where(m); return np.array([xs.min(),ys.min()]),np.array([xs.max(),ys.max()])
    if cfg.get('hood'):
        # align using the body without hood: rows below the cut
        fm2=fm.copy(); fm2[:hood_cut*k]=False; bm2=bm.copy(); 
        ysb=np.where(bm.any(1))[0]; bm2[:ysb.min()+ (hood_cut*k-np.where(fm.any(1))[0].min())]=False
        f0,f1=bbox(fm2); b0,b1=bbox(bm2)
    else:
        f0,f1=bbox(fm); b0,b1=bbox(bm)
    uvF=np.stack([V2[:,0]/N*0.5,1-V2[:,1]/N],1)
    q=(V2-f0)/(f1-f0)*(b1-b0)+b0
    uvB=np.stack([0.5+q[:,0]/N*0.5,1-q[:,1]/N],1)
    atlas=np.concatenate([Fr,Br],1).astype(np.uint8)
    Image.fromarray(atlas).resize((4096,2048),Image.LANCZOS).save(f'{OUT}/{gid}_albedo.jpg',quality=92)
    # normal map from fine detail (weave / stitching)
    g=cv2.cvtColor(atlas,cv2.COLOR_RGB2GRAY).astype(np.float32)/255
    g=g-cv2.GaussianBlur(g,(0,0),6)
    gx=cv2.Sobel(g,cv2.CV_32F,1,0,ksize=3); gy=cv2.Sobel(g,cv2.CV_32F,0,1,ksize=3)
    st_=6.0; nx,ny,nz=-gx*st_,gy*st_,np.ones_like(g); nn=np.sqrt(nx**2+ny**2+nz**2)
    nm=np.stack([nx/nn,ny/nn,nz/nn],-1)*0.5+0.5
    Image.fromarray((nm*255).astype(np.uint8)).resize((4096,2048),Image.LANCZOS).save(f'{OUT}/{gid}_normal.jpg',quality=92)
    res=dict(id=gid,cfg=cfg,cm_per_px=s,v2=cm.tolist(),tris=T.tolist(),nb=int(nb),tags=tag,uvF=uvF.tolist(),uvB=uvB.tolist(),
             info=sleeves,height_cm=float(H),width_cm=float(Wd),arm_angle=ARM_ANG,leg_angle=LEG_ANG)
    # hood flap (single layer, from the back photo's hood), attached to back neckline
    if cfg.get('hood'):
        hm=hood_mask.astype(np.uint8)
        # extend down a little to overlap neckline
        cnts,_=cv2.findContours(hm,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
        hc=max(cnts,key=len)[:,0,:].astype(np.float64)*k+k/2
        hc=cv2.approxPolyDP(hc.astype(np.float32),0.35/s,True)[:,0,:].astype(np.float64)
        hp=[]
        for i in range(len(hc)):
            p,q2=hc[i],hc[(i+1)%len(hc)]; n=max(1,int(math.ceil(np.linalg.norm(q2-p)/step)))
            for t in range(n): hp.append(p+(q2-p)*t/n)
        hp=np.array(hp); hs=np.array([[i,(i+1)%len(hp)] for i in range(len(hp))])
        ht=triangle.triangulate(dict(vertices=hp,segments=hs),f'pq28Ya{(1.6/s)**2*0.5:.2f}')
        hv=ht['vertices']; hq=(hv-f0)/(f1-f0)*(b1-b0)+b0
        res['hood']=dict(v2=np.stack([(hv[:,0]-cx)*s,(hv[:,1]-topp)*s],1).tolist(),tris=ht['triangles'].tolist(),nb=len(hp),
                         uv=np.stack([0.5+hq[:,0]/N*0.5,1-hq[:,1]/N],1).tolist())
    json.dump(res,open(f'{OUT}/{gid}_pattern.json','w'))
    # debug drawing
    dbg=np.full((900,900,3),255,np.uint8); sc=800/max(H,Wd); o=np.array([450,50])
    for t_ in T: cv2.polylines(dbg,[(cm[t_]*sc+o).astype(np.int32)],True,(200,200,200),1)
    col={'':(0,0,0),'neck':(255,0,0),'hem':(0,160,0),'cuff':(0,0,255),'waist':(255,0,0),'leg':(0,0,255)}
    for i in range(nb): cv2.circle(dbg,tuple((bcm[i]*sc+o).astype(int)),3,col[tag[i]],-1)
    if 'hood' in res:
        hv_=np.array(res['hood']['v2'])
        for t_ in res['hood']['tris']: cv2.polylines(dbg,[(hv_[t_]*sc+o).astype(np.int32)],True,(255,180,0),1)
    Image.fromarray(dbg).save(f'prev/pat_{gid}.png')
    print(gid,'cm/px %.4f'%s,'verts',len(cm),'tris',len(T),'boundary',nb,'size %.0fx%.0f cm'%(Wd,H),'openings',{t:tag.count(t) for t in set(tag)},
          {k_:(round(v['angle']) if isinstance(v,dict) else round(v,1)) for k_,v in sleeves.items()})
print('arm angle',ARM_ANG,'leg angle',LEG_ANG)
