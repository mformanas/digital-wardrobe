import sys, numpy as np, cv2
from PIL import Image
gid=sys.argv[1]; base=np.array([float(x) for x in sys.argv[2:5]]); W,H=512,128
x=np.arange(W)[None,:]; prof=0.5+0.5*np.cos(2*np.pi*x*20/W); amp=float(sys.argv[5]) if len(sys.argv)>5 else 16
rng=np.random.default_rng(3); n=cv2.GaussianBlur(rng.standard_normal((H,W)).astype(np.float32),(0,0),0.8)*2
img=np.clip(base+(((prof-0.5)*amp)+n)[...,None],0,255).astype(np.uint8); img=np.broadcast_to(img,(H,W,3)).copy()
Image.fromarray(img).save(f'/home/user/work/garments/{gid}_rib_albedo.jpg',quality=92)
h=(prof*np.ones((H,1))).astype(np.float32); gx=cv2.Sobel(h,cv2.CV_32F,1,0,ksize=3)*3
nrm=np.dstack([-gx,np.zeros_like(gx),np.ones_like(gx)]); nrm/=np.linalg.norm(nrm,axis=-1,keepdims=True)
Image.fromarray(((nrm*0.5+0.5)*255).astype(np.uint8)).save(f'/home/user/work/garments/{gid}_rib_normal.jpg',quality=92)
