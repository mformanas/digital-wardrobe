"""Shop-style catalog: symmetric pressed silhouette, warped & ironed texture, even light, soft shadow."""
import numpy as np, cv2, sys, os, json
from PIL import Image
from scipy.interpolate import RBFInterpolator
sys.path.insert(0,'/home/user/work/scripts')
from iron import iron
IN='out'; OUT='cat2'
IDS=sys.argv[1:] or ['tee-purple','tee-black','hoodie','jacket','jeans']
def sdf(m): m=m.astype(np.uint8); return cv2.distanceTransform(m,cv2.DIST_L2,5)-cv2.distanceTransform(1-m,cv2.DIST_L2,5)
def contour(m,n):
    c,_=cv2.findContours(m.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE); c=max(c,key=len)[:,0,:].astype(np.float64)
    d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]; t=np.linspace(0,d[-1],n,endpoint=False)
    return np.stack([np.interp(t,d,c[:,0]),np.interp(t,d,c[:,1])],1)
def center_x(m):
    ys,xs=np.where(m); top,bot=ys.min(),ys.max(); r=int(top+0.6*(bot-top)); x=np.where(m[r])[0]
    # central run
    runs=np.split(x,np.where(np.diff(x)>1)[0]+1); mid=xs.mean()
    best=min(runs,key=lambda r_: abs((r_[0]+r_[-1])/2-mid)); return (best[0]+best[-1])/2
def tilt(m,cx):
    # angle of the garment's vertical axis from the centres of horizontal runs in the torso band
    ys,xs=np.where(m); top,bot=ys.min(),ys.max(); pts=[]
    for f in np.linspace(0.45,0.9,12):
        r=int(top+f*(bot-top)); x=np.where(m[r])[0]
        if len(x)==0: continue
        runs=np.split(x,np.where(np.diff(x)>1)[0]+1)
        best=min(runs,key=lambda r_: abs((r_[0]+r_[-1])/2-cx)); pts.append(((best[0]+best[-1])/2,r))
    p=np.array(pts); a=np.polyfit(p[:,1],p[:,0],1)[0]; return np.degrees(np.arctan(a))
N=2048
meta={}
for gid in IDS:
    F=np.asarray(Image.open(f'{IN}/{gid}_front.png').convert('RGBA'))
    B=np.asarray(Image.open(f'{IN}/{gid}_back.png').convert('RGBA'))
    res={}
    for side,img in (('front',F),('back',B)):
        img=iron(img,keep_mid=0.08,seam=0.55,max_blob=0.08 if gid=='hoodie' else 0.015,protect=not gid.startswith('tee'))[0]
        m=img[...,3]>127
        if gid=='jeans':
            ys_,xs_=np.where(m); r_=int(ys_.min()+0.03*(ys_.max()-ys_.min())); xr=np.where(m[r_])[0]; cx=(xr.min()+xr.max())/2
        else: cx=center_x(m)
        # 1. straighten: rotate about garment centre so the torso axis is vertical (pants: skip, legs splay)
        ang=0 if gid=='jeans' else tilt(m,cx)
        ys,xs=np.where(m); cy=(ys.min()+ys.max())/2
        R=cv2.getRotationMatrix2D((cx,cy),-ang,1.0); R[0,2]+=N/2-cx; R[1,2]+=N/2-cy
        img=cv2.warpAffine(img,R,(N,N),flags=cv2.INTER_CUBIC,borderValue=(0,0,0,0))
        m=img[...,3]>127
        res[side]=dict(img=img,m=m,ang=ang)
    labs={}
    for side in ('front','back'):
        L_=cv2.cvtColor(res[side]['img'][...,:3],cv2.COLOR_RGB2LAB).astype(np.float32); mm=cv2.erode(res[side]['m'].astype(np.uint8),np.ones((15,15),np.uint8))>0
        labs[side]=(L_,np.median(L_[mm],0))
    L_,mb_=labs['back']; mf_=labs['front'][1]
    L_=L_+(mf_-mb_)[None,None,:]*np.array([0.5,1,1])[None,None,:]
    res['back']['img']=np.dstack([cv2.cvtColor(np.clip(L_,0,255).astype(np.uint8),cv2.COLOR_LAB2RGB),res['back']['img'][...,3]])
    # 2. per-side symmetric, smoothed silhouette (mirror about the canvas centre = garment axis)
    for side in ('front','back'):
        m=res[side]['m']
        # straighten the outline: polygon simplification gives straight hems and side seams
        cc,_=cv2.findContours(m.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE); cc=max(cc,key=len)
        poly=cv2.approxPolyDP(cc,7.0 if gid=='jeans' else 12.0,True); m2=np.zeros_like(m,np.uint8); cv2.fillPoly(m2,[poly],1)
        sd=sdf(m2>0); sd=(sd+sd[:,::-1])/2
        sd=cv2.GaussianBlur(sd.astype(np.float32),(0,0),3 if gid=='jeans' else 5)
        t=sd>0; n_,lab,st,_=cv2.connectedComponentsWithStats(t.astype(np.uint8)); t=lab==1+np.argmax(st[1:,4])
        res[side]['target']=t; res[side]['alpha']=np.clip(sd/1.5+0.5,0,1)*t
    for side in ('front','back'):
        img=res[side]['img']; m=res[side]['m']; target=res[side]['target']; alpha=res[side]['alpha']; tc=contour(target,360)
        sc=contour(m,1200)
        # correspondences: nearest source contour point for each target contour point
        d=((tc[:,None,:]-sc[None,:,:])**2).sum(-1); src=sc[d.argmin(1)]
        rbf=RBFInterpolator(tc,src,kernel='thin_plate_spline',smoothing=2000.0,degree=1)
        g=8; gy,gx=np.mgrid[0:N:g,0:N:g]; P=np.stack([gx.ravel(),gy.ravel()],1).astype(np.float64)
        Q=rbf(P).reshape(gy.shape[0],gy.shape[1],2).astype(np.float32)
        mapx=cv2.resize(Q[...,0],(N,N),interpolation=cv2.INTER_CUBIC); mapy=cv2.resize(Q[...,1],(N,N),interpolation=cv2.INTER_CUBIC)
        # fill outside-source pixels: push colours outward first
        rgb=img[...,:3].astype(np.float32); w=cv2.erode(m.astype(np.uint8),np.ones((7,7),np.uint8)).astype(np.float32)
        for sg in [2,4,8,16,32,64]:
            num=cv2.GaussianBlur(rgb*w[...,None],(0,0),sg); den=cv2.GaussianBlur(w,(0,0),sg)[...,None]
            fill=(w<0.5)&(den[...,0]>1e-3); rgb[fill]=(num/np.maximum(den,1e-6))[fill]; w=np.maximum(w,(den[...,0]>1e-3).astype(np.float32))
        warped=cv2.remap(rgb,mapx,mapy,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
        wa=np.dstack([np.clip(warped,0,255),alpha*255]).astype(np.uint8)
        # 3. second ironing pass on the pressed shape (removes leftover creases)
        rgbf=wa[...,:3].astype(np.float32)
        # suppress thin crease lines: band 1.5-6 px attenuated on plain fabric
        lab_=cv2.cvtColor(wa[...,:3],cv2.COLOR_RGB2LAB).astype(np.float32); L=lab_[...,0]
        b1=cv2.GaussianBlur(L,(0,0),1.2); b2=cv2.GaussianBlur(L,(0,0),6)
        band=b1-b2; L2=L
        lab_[...,0]=L2; rgbf=cv2.cvtColor(np.clip(lab_,0,255).astype(np.uint8),cv2.COLOR_LAB2RGB).astype(np.float32)
        # flat albedo (no added lighting) for the 3D textures
        alb=np.dstack([rgbf,alpha*255]).astype(np.uint8)
        # 4. pressed-garment light: soft top-left gradient + slight roll at the edges
        dist=cv2.distanceTransform(target.astype(np.uint8),cv2.DIST_L2,5)
        roll=1-0.06*np.exp(-dist/14.0)
        yy,xx=np.mgrid[0:N,0:N]/N; grad=1.02-0.04*(0.6*yy+0.4*xx)
        rgbf=np.clip(rgbf*(roll*grad)[...,None],0,255)
        outa=np.dstack([rgbf,alpha*255]).astype(np.uint8)
        # crop to square with margin
        ys,xs=np.where(target); 
        cxx=(xs.min()+xs.max())/2; cyy=(ys.min()+ys.max())/2; S=int(max(np.ptp(xs),np.ptp(ys))*1.1)
        x0=int(cxx-S/2); y0=int(cyy-S/2)
        pad=np.zeros((N+2*S,N+2*S,4),np.uint8); pad[S:S+N,S:S+N]=outa
        crop=pad[y0+S:y0+S+S,x0+S:x0+S+S]
        I=Image.fromarray(crop,'RGBA').resize((2048,2048),Image.LANCZOS)
        I.save(f'{OUT}/{gid}_{side}.png')
        pa=np.zeros((N+2*S,N+2*S,4),np.uint8); pa[S:S+N,S:S+N]=alb
        Image.fromarray(pa[y0+S:y0+S+S,x0+S:x0+S+S],'RGBA').resize((2048,2048),Image.LANCZOS).save(f'{OUT}/{gid}_{side}_albedo.png')
        # white with soft shadow
        a=np.asarray(I)[...,3].astype(np.float32)/255
        sh=cv2.GaussianBlur(np.roll(np.roll(a,14,0),8,1),(0,0),18)*0.22
        bg=np.full((2048,2048,3),255,np.float32)*(1-sh[...,None])
        comp=bg*(1-a[...,None])+np.asarray(I)[...,:3].astype(np.float32)*a[...,None]
        Image.fromarray(comp.astype(np.uint8)).save(f'{OUT}/{gid}_{side}_white.jpg',quality=93)
        meta[f'{gid}_{side}']=dict(rot_deg=round(res[side]['ang'] if side in res else 0,2))
    print(gid,'done',{k:v for k,v in meta.items() if k.startswith(gid)},flush=True)
