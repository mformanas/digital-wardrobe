import numpy as np, cv2
from PIL import Image
# hand-placed regions around the hanger; line = collar edge (pixels in poly above it become background)
cfg={'4916':dict(poly=[(1010,325),(1075,310),(1117,296),(1138,293),(1154,306),(1156,359),(1140,360),(1100,351),(1037,349),(1010,344)],
                 line=((1010,331),(1156,306)),zero=[(1068,185,1155,305)],roi=(960,250,1210,420)),
     '4917':dict(poly=[(1060,285),(1088,285),(1088,310),(1060,310)],line=((1060,299),(1088,299)),zero=[(1058,215,1090,299)],roi=(1000,240,1150,360))}
for n,c in cfg.items():
    img=np.asarray(Image.open(f'up/{n}_orig.png').convert('RGB')).copy()
    m=np.asarray(Image.open(f'seg/{n}_orig.png').convert('L')).copy()
    H,W=m.shape
    pm=np.zeros((H,W),np.uint8); cv2.fillPoly(pm,[np.array(c['poly'])],1)
    yy,xx=np.mgrid[0:H,0:W]; (x0,y0),(x1,y1)=c['line']
    Ly=y0+(xx-x0)*(y1-y0)/(x1-x0)
    above=(pm>0)&(yy<Ly); below=(pm>0)&(yy>=Ly)
    if n=='4916':
        hsv=cv2.cvtColor(img,cv2.COLOR_RGB2HSV)
        hang=(pm>0)&(hsv[...,2]<110)&(hsv[...,1]<130)
        hang=cv2.dilate(hang.astype(np.uint8),np.ones((7,7),np.uint8))>0
        hang&=(pm>0)|(yy<306)
        fab=((m>128)&~hang).astype(np.uint8)
        fab=cv2.morphologyEx(fab,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(15,15)))
        win=np.zeros_like(fab); win[250:365,960:1210]=fab[250:365,960:1210]
        pts=cv2.findNonZero(win); hull=cv2.convexHull(pts)
        hm=np.zeros_like(fab); cv2.fillPoly(hm,[hull],1); hm[365:]=0
        cl=(hm>0)|(fab>0)
        m[(yy<365)&(xx>960)&(xx<1210)&~cl]=0
        below=((pm>0)|hang)&cl; above=(pm>0)&~cl
    m[above]=0
    for a,b,cc,d in c['zero']: m[b:d,a:cc]=np.where(below[b:d,a:cc],m[b:d,a:cc],0)
    m[below]=255
    rx0,ry0,rx1,ry1=c['roi']
    roi=img[ry0:ry1,rx0:rx1].copy(); mr=m[ry0:ry1,rx0:rx1]; br=below[ry0:ry1,rx0:rx1]
    hole=(br|(mr<128)).astype(np.uint8)
    hole=cv2.dilate(hole,np.ones((3,3),np.uint8))
    filled=cv2.inpaint(roi,hole,15,cv2.INPAINT_TELEA)
    bd=cv2.dilate(br.astype(np.uint8),np.ones((5,5),np.uint8))>0
    roi[bd]=filled[bd]; img[ry0:ry1,rx0:rx1]=roi
    Image.fromarray(img).save(f'up/{n}.png'); Image.fromarray(m).save(f'seg/{n}_birefnet-general.png')
