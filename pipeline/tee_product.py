"""Shop-style product image of a plain crew-neck tee rebuilt from the garment's own colour, knit, label and measurements.
Writes cat2/<gid>_{front,back}.png / _white.jpg (catalog) and _albedo.png (flat, for 3D)."""
import numpy as np, cv2, sys
from PIL import Image
gid='tee-purple'; D='cat2'; N=2048; SS=2; rng=np.random.default_rng(5)
PX=18.0                      # px per cm
W=57.0; L=70.0               # chest width, body length (cm) from the pattern
NECK_W=20.0; FRONT_DROP=8.5; BACK_DROP=2.2; RIB=2.0
SH_DROP=3.5; SH_X=W/2+2.5    # shoulder point: dropped shoulder
SL_LEN=23.0; SL_ANG=32.0; CUFF=19.0
ARMPIT_Y=25.0
cx=N/2; top=270.0
def P(x,y): return (cx+x*PX, top+y*PX)
def lab(rgb): return cv2.cvtColor(rgb.astype(np.uint8),cv2.COLOR_RGB2LAB).astype(np.float32)
src=np.asarray(Image.open(f'{D}/{gid}_back_albedo.png').convert('RGBA'))
srcF=np.asarray(Image.open(f'{D}/{gid}_front_albedo.png').convert('RGBA'))
m0=src[...,3]>200; core=cv2.erode(m0.astype(np.uint8),np.ones((41,41),np.uint8))>0
base=np.median(lab(src[...,:3])[core],0)
# knit grain from the cleanest window of the original cutout
orig=np.asarray(Image.open(f'out/{gid}_front.png').convert('RGBA')); mo=orig[...,3]>200
Lo=lab(orig[...,:3])[...,0]; band=cv2.GaussianBlur(Lo,(0,0),2)-cv2.GaussianBlur(Lo,(0,0),20)
en=cv2.boxFilter(band**2,-1,(256,256)); ok=cv2.erode(mo.astype(np.uint8),np.ones((257,257),np.uint8))>0; en[~ok]=1e9
y0,x0=np.unravel_index(np.argmin(en),en.shape); patch=Lo[y0-128:y0+128,x0-128:x0+128]
weave=patch-cv2.GaussianBlur(patch,(0,0),1.4)
def quilt(src_,n,B=96,O=32):
    out=np.zeros((n,n),np.float32); ws=np.zeros((n,n),np.float32)
    w=np.ones(B,np.float32); r=np.linspace(0,1,O); w[:O]=r; w[-O:]=r[::-1]; W2=np.outer(w,w)
    for y in range(-O,n,B-O):
        for x in range(-O,n,B-O):
            sy=rng.integers(0,src_.shape[0]-B); sx=rng.integers(0,src_.shape[1]-B); p=src_[sy:sy+B,sx:sx+B]
            if rng.random()<0.5: p=p[:,::-1]
            ya,xa=max(y,0),max(x,0); yb,xb=min(y+B,n),min(x+B,n)
            out[ya:yb,xa:xb]+=(p*W2)[ya-y:yb-y,xa-x:xb-x]; ws[ya:yb,xa:xb]+=W2[ya-y:yb-y,xa-x:xb-x]
    return out/np.maximum(ws,1e-6)
# ---------- silhouette (one side; mirrored) ----------
def half_outline(drop):
    a=np.radians(SL_ANG); ux,uy=np.cos(a),np.sin(a)          # sleeve direction (down-out)
    shp=np.array([SH_X,SH_DROP]); tip_top=shp+SL_LEN*np.array([ux,uy])
    nrm=np.array([-uy,ux])                                       # perpendicular (towards the body/underside)
    tip_bot=tip_top+CUFF*nrm
    armpit=np.array([W/2,ARMPIT_Y])
    pts=[(NECK_W/2,0),(shp[0]*0.55+NECK_W/2*0.45,SH_DROP*0.5),tuple(shp),tuple(tip_top),tuple(tip_bot),tuple(armpit),(W/2,L),(0,L)]
    return pts
def neck_curve(depth,n=40):
    t=np.linspace(0,np.pi/2,n); return [(NECK_W/2*np.cos(tt), depth*np.sin(tt)) for tt in t]   # from side to centre
def full_poly(depth):
    h=half_outline(depth)
    right=h[:-1]+[(W/2,L)]; 
    pts=[(0,depth)]+[(x,y) for (x,y) in neck_curve(depth)[::-1][:-1]][::-1]
    poly=[]
    # build: right side from neck centre going clockwise
    nc=neck_curve(depth)                          # side->centre
    right_neck=nc[::-1]                           # centre->side
    poly=[(x,y) for x,y in right_neck]+h[1:-1]+[(W/2,L),(-W/2,L)]+[(-x,y) for x,y in h[1:-1][::-1]]+[(-x,y) for x,y in nc]
    return poly
def mask_of(poly,ss=SS):
    img=np.zeros((N*ss,N*ss),np.uint8); pts=np.array([[ (cx+x*PX)*ss,(top+y*PX)*ss] for x,y in poly],np.int32)
    cv2.fillPoly(img,[pts],255,lineType=cv2.LINE_AA); return cv2.resize(img,(N,N),interpolation=cv2.INTER_AREA).astype(np.float32)/255
def line(img,pts,val,th=2):
    p=np.array([[ (cx+x*PX)*SS,(top+y*PX)*SS] for x,y in pts],np.int32)
    cv2.polylines(img,[p],False,val,th*SS,lineType=cv2.LINE_AA)
yy,xx=np.mgrid[0:N,0:N].astype(np.float32); X=(xx-cx)/PX; Y=(yy-top)/PX
label=None
# label crop from the front albedo (inside back neck)
mF=srcF[...,3]>200; ysF,xsF=np.where(mF); tF=ysF.min(); cF=(xsF.min()+xsF.max())/2
crop=srcF[tF:tF+120,int(cF-110):int(cF+110),:3].astype(np.float32)
lc=lab(crop); lmask=((lc[...,0]>base[0]+35)|(lc[...,0]<base[0]-40)).astype(np.float32)
lmask=cv2.morphologyEx(lmask,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8)); n_,lb,st,_=cv2.connectedComponentsWithStats(lmask.astype(np.uint8))
if n_>1:
    i=1+np.argmax(st[1:,4]); x,y,w,h=st[i,:4]; y_,x_=max(0,y-3),max(0,x-3)
    lm=cv2.GaussianBlur(cv2.dilate((lb==i).astype(np.uint8),np.ones((5,5),np.uint8)).astype(np.float32),(0,0),1.5)
    label=(crop[y_:y+h+3,x_:x+w+3],lm[y_:y+h+3,x_:x+w+3])
for side in ('front','back'):
    depth=FRONT_DROP if side=='front' else BACK_DROP
    poly=full_poly(BACK_DROP)          # outer silhouette uses the back neckline (front neck is a cut-out showing the inside back)
    A=mask_of(poly)
    A_=A
    tex=quilt(weave,N)*2.6
    Lc=np.full((N,N),base[0],np.float32)+tex
    detail=np.zeros((N*SS,N*SS),np.float32)
    # stitching: hem (double needle), sleeve hems, shoulder seam, dropped armhole seam
    for off in (2.3,2.9): line(detail,[(-W/2+0.3,L-off),(W/2-0.3,L-off)],-1.0,1)
    a=np.radians(SL_ANG); ux,uy=np.cos(a),np.sin(a); shp=np.array([SH_X,SH_DROP]); tt=shp+SL_LEN*np.array([ux,uy]); nr=np.array([-uy,ux])
    for s in (1,-1):
        for off in (2.3,2.9):
            p0=tt-off*np.array([ux,uy]); p1=p0+CUFF*nr; line(detail,[(s*p0[0],p0[1]),(s*p1[0],p1[1])],-1.0,1)
        line(detail,[(s*NECK_W/2,0.2),(s*shp[0],shp[1])],-0.7,1)
        arm=[(s*shp[0],shp[1]),(s*(shp[0]-0.6),shp[1]+8),(s*(W/2+0.2),ARMPIT_Y-0.3)]
        line(detail,arm,-0.8,1)
    detail=cv2.resize(detail,(N,N),interpolation=cv2.INTER_AREA)
    Lc+=detail*14
    # crew-neck rib band
    rr=np.hypot(X/(NECK_W/2),np.where(Y>0,Y/max(depth,0.1),Y/max(BACK_DROP,0.1)))
    if side=='front':
        inner=(np.hypot(X/(NECK_W/2),Y/depth)<1)&(Y>0)                        # front neck opening
        backin=inner&(np.hypot(X/(NECK_W/2),np.maximum(Y,0)/BACK_DROP)>1)     # inside of the back, seen through
        band=(np.hypot(X/(NECK_W/2+RIB),Y/(depth+RIB))<1)&~inner&(Y>-1)
    else:
        inner=np.zeros_like(A,bool); backin=inner
        band=(np.hypot(X/(NECK_W/2+RIB),np.maximum(Y,0)/(BACK_DROP+RIB))<1)&(Y>-1)&(np.hypot(X/(NECK_W/2),np.maximum(Y,0)/BACK_DROP)>1)
    ang=np.arctan2(Y*PX,X*PX); ribtex=np.sin(ang*260)                  # radial rib ridges
    Lc=np.where(band,Lc+ribtex*3.5+2.0,Lc)
    # seam lines at both edges of the rib
    eo=np.abs(np.hypot(X/(NECK_W/2+RIB),np.maximum(Y,-5)/(depth+RIB if side=='front' else BACK_DROP+RIB))-1)<0.012
    Lc=np.where(eo&(A>0),Lc-8,Lc)
    Lc=np.where(backin,Lc-14,Lc)                                         # inside back, in shadow
    alb_L=Lc.copy()
    rgbA=lambda Lx: cv2.cvtColor(np.clip(np.dstack([Lx,np.full_like(Lx,base[1]),np.full_like(Lx,base[2])]),0,255).astype(np.uint8),cv2.COLOR_LAB2RGB).astype(np.float32)
    alb=rgbA(alb_L)
    if side=='front' and label is not None:   # paste the real label inside the back neck
        lab_img=label[0]; h,w=lab_img.shape[:2]; px=int(cx-w/2); py=int(top+(BACK_DROP+RIB+0.5)*PX)
        lm=label[1][...,None]; alb[py:py+h,px:px+w]=alb[py:py+h,px:px+w]*(1-lm)+lab_img*lm
    # ---------- product shading (catalog only) ----------
    dist=cv2.distanceTransform((A>0.5).astype(np.uint8),cv2.DIST_L2,5)/PX
    vol=1-0.07*np.exp(-dist/1.0)-0.07*np.exp(-dist/7)+0.03*np.exp(-((X/18)**2+((Y-30)/22)**2))   # rounded edges, soft centre light
    vol*=1-0.05*np.clip((np.abs(X)-W/2+4)/6,0,1)*(Y>ARMPIT_Y-2)          # sides fall away
    arm_sh=np.exp(-(((np.abs(X)-W/2)/2.5)**2+((Y-ARMPIT_Y-1)/3)**2))*0.10
    vol*=1-arm_sh
    vol*=1.03-0.05*(0.6*yy/N+0.4*xx/N)
    rim=np.where(band,1+0.05*np.clip(np.cos((rr-1)*8),0,1),1)
    cat=np.clip(alb*(vol*rim)[...,None],0,255)
    if side=='front':
        cat=np.where(backin[...,None],cat*0.93,cat)
    a8=(A*255).astype(np.uint8)
    Image.fromarray(np.dstack([alb,a8]).astype(np.uint8),'RGBA').save(f'{D}/{gid}_{side}_albedo.png')
    Image.fromarray(np.dstack([cat,a8]).astype(np.uint8),'RGBA').save(f'{D}/{gid}_{side}.png')
    bgc=np.array([232,233,235],np.float32)
    sh=cv2.GaussianBlur(np.roll(A,10,0),(0,0),16)*0.12
    comp=bgc*(1-sh[...,None]); comp=comp*(1-A[...,None])+cat*A[...,None]
    Image.fromarray(comp.astype(np.uint8)).save(f'{D}/{gid}_{side}_white.jpg',quality=94)
print('done')
