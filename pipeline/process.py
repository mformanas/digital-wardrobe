import numpy as np, cv2, json, sys
from PIL import Image
OUT=sys.argv[1]
items={'4908':('hoodie','front'),'4909':('hoodie','back'),'4910':('tee-purple','front'),'4911':('tee-purple','back'),
 '4912':('tee-black','front'),'4913':('tee-black','back'),'4914':('jeans','front'),'4915':('jeans','back'),
 '4916':('jacket','front'),'4917':('jacket','back')}
def s2l(x): return np.where(x<=0.04045,x/12.92,((x+0.055)/1.055)**2.4)
def l2s(x): x=np.clip(x,0,1); return np.where(x<=0.0031308,x*12.92,1.055*x**(1/2.4)-0.055)
info={}
for n,(item,side) in items.items():
    img=np.asarray(Image.open(f'up/{n}.png').convert('RGB')).astype(np.float32)/255
    a=np.asarray(Image.open(f'seg/{n}_birefnet-general.png').convert('L')).astype(np.float32)/255
    H,W=a.shape
    # clean mask: remove thin structures (hanger hooks, threads), keep largest blob
    hard=(a>0.5).astype(np.uint8)
    k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(25,25))
    op=cv2.morphologyEx(hard,cv2.MORPH_OPEN,k)
    nl,lab,st,_=cv2.connectedComponentsWithStats(op)
    big=(lab==1+np.argmax(st[1:,cv2.CC_STAT_AREA])).astype(np.uint8)
    keep=cv2.dilate(big,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(41,41)))
    a=a*keep
    # background reference: sheet ring around garment, bright non-shadow pixels
    ring=cv2.dilate(hard,np.ones((151,151),np.uint8)) & (1-cv2.dilate(hard,np.ones((31,31),np.uint8)))
    lin=s2l(img)
    px=lin[ring>0]; L=px.mean(1)
    lo,hi=np.percentile(L,[60,97]); sel=px[(L>=lo)&(L<=hi)]
    sat=(sel.max(1)-sel.min(1))/(sel.max(1)+1e-6); sel=sel[sat<=np.percentile(sat,50)]
    ref=sel.mean(0)
    target=0.80   # sheet -> about sRGB 231
    gain=target/ref
    lin2=lin*gain
    # edge decontamination: remove sheet colour bleeding into semi-transparent edges
    B=np.full(3,target)
    aa=a[...,None]; m=(aa>0.02)&(aa<0.98)
    F=np.where(m,(lin2-(1-aa)*B)/np.maximum(aa,0.02),lin2)
    F=np.where(m,np.clip(F,0,lin2.max()),F)
    out=l2s(F)
    rgba=np.dstack([out,a]); 
    ys,xs=np.where(a>0.05); y0,y1,x0,x1=ys.min(),ys.max(),xs.min(),xs.max()
    crop=rgba[y0:y1+1,x0:x1+1]
    h,w=crop.shape[:2]; S=int(max(h,w)*1.08)
    can=np.zeros((S,S,4),np.float32); oy=(S-h)//2; ox=(S-w)//2; can[oy:oy+h,ox:ox+w]=crop
    im=Image.fromarray((can*255+0.5).astype(np.uint8),'RGBA').resize((2048,2048),Image.LANCZOS)
    base=f'{OUT}/{item}_{side}'
    im.save(base+'.png')
    wb=Image.new('RGB',im.size,(255,255,255)); wb.paste(im,mask=im.split()[3]); wb.save(base+'_white.jpg',quality=93)
    # garment colour (median of interior, sRGB)
    inner=cv2.erode((a>0.9).astype(np.uint8),np.ones((41,41),np.uint8))>0
    med=np.median(out[inner],0)
    info[f'{item}_{side}']=dict(src=f'IMG_{n}',gain=[round(float(g),3) for g in gain],
        median_rgb='#%02x%02x%02x'%tuple((med*255).round().astype(int)))
    print(n,item,side,info[f'{item}_{side}'],flush=True)
json.dump(info,open(f'{OUT}/_processing.json','w'),indent=1)
