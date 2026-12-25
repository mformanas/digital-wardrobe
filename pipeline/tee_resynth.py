"""Rebuild a plain tee's fabric: flat base colour + its own weave (patch quilting), then lay real collar/label,
hem and cuff stitching back on top. Writes cat2/<gid>_{side}.png, _white.jpg, _albedo.png"""
import numpy as np, cv2, sys
from PIL import Image
gid=sys.argv[1] if len(sys.argv)>1 else 'tee-purple'
D='cat2'; rng=np.random.default_rng(3)
PXCM=None
def lab(rgb): return cv2.cvtColor(rgb.astype(np.uint8),cv2.COLOR_RGB2LAB).astype(np.float32)
def quilt(src,N,B=96,O=32):
    out=np.zeros((N,N),np.float32); wsum=np.zeros((N,N),np.float32)
    win=np.ones(B,np.float32); r=np.linspace(0,1,O); win[:O]=r; win[-O:]=r[::-1]; W2=np.outer(win,win)
    step=B-O; H,Wd=src.shape
    for y in range(-O,N,step):
        for x in range(-O,N,step):
            sy=rng.integers(0,H-B); sx=rng.integers(0,Wd-B); p=src[sy:sy+B,sx:sx+B]
            p=np.rot90(p,rng.integers(0,4)); p=p[:,::-1] if rng.random()<0.5 else p
            y0,x0=max(y,0),max(x,0); y1,x1=min(y+B,N),min(x+B,N)
            out[y0:y1,x0:x1]+=(p*W2)[y0-y:y1-y,x0-x:x1-x]; wsum[y0:y1,x0:x1]+=W2[y0-y:y1-y,x0-x:x1-x]
    return out/np.maximum(wsum,1e-6)
F=np.asarray(Image.open(f'{D}/{gid}_front_albedo.png').convert('RGBA')).astype(np.float32)
Bk=np.asarray(Image.open(f'{D}/{gid}_back_albedo.png').convert('RGBA')).astype(np.float32)
N=F.shape[0]
# common base colour from both sides
masks=[x[...,3]>200 for x in (F,Bk)]
labs=[lab(x[...,:3]) for x in (F,Bk)]
core=[cv2.erode(m.astype(np.uint8),np.ones((41,41),np.uint8))>0 for m in masks]
base=np.median(np.concatenate([labs[0][core[0]],labs[1][core[1]]]),0)
# weave source: cleanest 320px window (lowest crease energy) of the front
L=labs[0][...,0]; band=cv2.GaussianBlur(L,(0,0),2)-cv2.GaussianBlur(L,(0,0),20)
en=cv2.boxFilter(band**2,-1,(320,320)); en[~cv2.erode(core[0].astype(np.uint8),np.ones((321,321),np.uint8)).astype(bool)]=1e9
yx=np.unravel_index(np.argmin(en),en.shape); y0,x0=yx[0]-160,yx[1]-160
patch=L[y0:y0+320,x0:x0+320]; weave=patch-cv2.GaussianBlur(patch,(0,0),1.3)
print('weave patch at',x0,y0,'energy',round(float(en[yx]),2))
mB=masks[1]; aB=Bk[...,3]
for side,img,m0,lb in (('front',F,masks[0],labs[0]),('back',Bk,masks[1],labs[1])):
    m=mB
    tex=quilt(weave,N)*1.0
    Ls=base[0]+tex
    # details to keep: collar band + label (top centre), stitching bands along the outline
    ys,xs=np.where(m); top=ys.min(); cx=(xs.min()+xs.max())/2; W=xs.max()-xs.min()
    pxcm=W/94.0
    dist=cv2.distanceTransform(m.astype(np.uint8),cv2.DIST_L2,5)
    yy,xx=np.mgrid[0:N,0:N]
    neck=(((xx-cx)/(10*pxcm))**2+((yy-top)/(5.5*pxcm))**2)<1
    keep=np.clip(1.6-dist/(1.2*pxcm),0,1)          # 1.2-1.6 cm band along every edge (hem/cuff stitching, collar edge)
    hem=(yy>ys.max()-3.2*pxcm); keep=np.maximum(keep,hem*np.clip(1.6-dist/(3*pxcm),0,1))
    keep=np.maximum(keep,neck.astype(np.float32)); keep=cv2.GaussianBlur(keep,(0,0),4)*m
    # original detail with its low-frequency shading replaced by the base colour
    Lo=lb[...,0]; Lb_=labs[1][...,0]
    Ld=base[0]+(Lb_-cv2.GaussianBlur(Lb_,(0,0),12))      # edge stitching from the back photo
    Ln=base[0]+(Lo-cv2.GaussianBlur(Lo,(0,0),12))         # collar from this side
    nk=cv2.GaussianBlur(neck.astype(np.float32),(0,0),4); Ld=Ld*(1-nk)+Ln*nk
    # label & collar keep full colour, elsewhere keep only luminance detail
    Lf=Ls*(1-keep)+Ld*keep
    A=np.full((N,N),base[1],np.float32); Bc=np.full((N,N),base[2],np.float32)
    lab_n=(neck&(np.abs(lb[...,1]-base[1])+np.abs(lb[...,2]-base[2])>12)) | (neck&(np.abs(Lo-base[0])>45))
    lab_n=cv2.GaussianBlur(lab_n.astype(np.float32),(0,0),1.5)
    A=A*(1-lab_n)+lb[...,1]*lab_n; Bc=Bc*(1-lab_n)+lb[...,2]*lab_n; Lf=Lf*(1-lab_n)+Lo*lab_n
    rgb=cv2.cvtColor(np.clip(np.dstack([Lf,A,Bc]),0,255).astype(np.uint8),cv2.COLOR_LAB2RGB).astype(np.float32)
    a=aB
    Image.fromarray(np.dstack([rgb,a]).astype(np.uint8),'RGBA').save(f'{D}/{gid}_{side}_albedo.png')
    # catalog version: soft pressed-garment light + shadow on white
    roll=(1-0.05*np.exp(-dist/14.0))*(1-0.05*np.exp(-dist/60.0)); grad=1.03-0.05*(0.6*yy/N+0.4*xx/N)
    rc=np.clip(rgb*(roll*grad)[...,None],0,255)
    I=Image.fromarray(np.dstack([rc,a]).astype(np.uint8),'RGBA'); I.save(f'{D}/{gid}_{side}.png')
    af=a/255; sh=cv2.GaussianBlur(np.roll(np.roll(af,14,0),8,1),(0,0),18)*0.22
    comp=np.full((N,N,3),255,np.float32)*(1-sh[...,None]); comp=comp*(1-af[...,None])+rc*af[...,None]
    Image.fromarray(comp.astype(np.uint8)).save(f'{D}/{gid}_{side}_white.jpg',quality=93)
print('done',gid)
