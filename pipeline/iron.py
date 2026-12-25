"""Digital ironing: remove crease / wrinkle shading from a flat-lay cutout, keep weave, stitching, colour and prints."""
import numpy as np, cv2, sys, glob, os
from PIL import Image
def iron(rgba, keep_mid=0.10, hue_thr=70, max_blob=0.015, protect=True, seam=0.0):
    rgb=rgba[...,:3].astype(np.uint8); a=rgba[...,3].astype(np.float32)/255
    m=a>0.5; mi=cv2.erode(m.astype(np.uint8),np.ones((9,9),np.uint8))>0
    lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype(np.float32)
    L,A,B=lab[...,0],lab[...,1],lab[...,2]
    Lm,Am,Bm=[np.median(c[mi]) for c in (L,A,B)]
    # print / trim mask: colour clearly different from the main fabric, or much lighter/darker
    a_,b_=A-128,B-128; am,bm_=Am-128,Bm-128
    chroma=np.hypot(a_,b_); cm=np.hypot(am,bm_)
    hue=np.degrees(np.arctan2(b_,a_)); hm=np.degrees(np.arctan2(bm_,am))
    dh=np.abs((hue-hm+180)%360-180)
    if cm>8:   # coloured fabric: prints/trims are clearly desaturated (navy, grey, white) or a very different hue
        pm=(chroma<0.45*cm)|((dh>90)&(chroma>6))
    else:      # near-neutral fabric (black tee): only clearly coloured areas
        pm=(chroma>14)
    pm=pm&mi
    if not protect: pm=np.zeros_like(pm)
    pm=cv2.morphologyEx(pm.astype(np.uint8),cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
    n_,lab_,st_,_=cv2.connectedComponentsWithStats(pm)
    big=[i for i in range(1,n_) if st_[i,4]>max_blob*mi.sum() or st_[i,4]<0.0008*mi.sum()]
    for i in big: pm[lab_==i]=0
    pm=cv2.dilate(pm,np.ones((7,7),np.uint8)).astype(np.float32)
    pm=cv2.GaussianBlur(pm,(0,0),3)
    # masked blurs (ignore background and prints)
    w=(m&(pm<0.5)).astype(np.float32)
    def mblur(x,s): return cv2.GaussianBlur(x*w,(0,0),s)/np.maximum(cv2.GaussianBlur(w,(0,0),s),1e-4)
    if seam>0:
        g2=cv2.GaussianBlur(L,(0,0),2.0); g6=cv2.GaussianBlur(L,(0,0),6.0)
        Lfine=L-g2; Lseam=g2-g6; Lmid=g6-mblur(L,40)
        Lout=Lm+Lfine+seam*Lseam+keep_mid*Lmid
    else:
        Lfine=L-cv2.GaussianBlur(L,(0,0),2.5)                 # weave, stitching, fibre texture
        Lmid=cv2.GaussianBlur(L,(0,0),2.5)-mblur(L,25)        # creases and folds
        Lout=Lm+Lfine+keep_mid*Lmid
    Aout=0.4*A+0.6*mblur(A,20); Bout=0.4*B+0.6*mblur(B,20)
    t=1-pm   # flatten fabric, leave prints/trims as photographed
    L2=t*Lout+(1-t)*L; A2=t*Aout+(1-t)*A; B2=t*Bout+(1-t)*B
    out=cv2.cvtColor(np.clip(np.dstack([L2,A2,B2]),0,255).astype(np.uint8),cv2.COLOR_LAB2RGB)
    out=np.where(m[...,None],out,rgb)
    return np.dstack([out,rgba[...,3]]).astype(np.uint8), pm
if __name__=='__main__':
    src,dst=sys.argv[1],sys.argv[2]
    for f in sorted(glob.glob(f'{src}/*_front.png')+glob.glob(f'{src}/*_back.png')):
        im=np.asarray(Image.open(f).convert('RGBA'))
        g=os.path.basename(f).split('_')[0]
        o,pm=iron(im,max_blob=0.08 if g=='hoodie' else 0.015); Image.fromarray(o).save(f'{dst}/'+os.path.basename(f))
        wb=Image.new('RGB',(o.shape[1],o.shape[0]),(255,255,255)); I=Image.fromarray(o); wb.paste(I,mask=I.split()[3])
        wb.save(f'{dst}/'+os.path.basename(f).replace('.png','_white.jpg'),quality=92)
        print(os.path.basename(f), 'print-protected %.1f%%'%(100*(pm>0.5).sum()/(im[...,3]>127).sum()))
