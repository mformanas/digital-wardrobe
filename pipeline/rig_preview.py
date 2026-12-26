import json, sys, numpy as np, trimesh as tm
from scipy.spatial.transform import Rotation as Rot
REPO='/home/claude/digital-wardrobe'
def fk(r, pose, heads):
    R=Rot.from_quat(r['rot']).as_matrix(); n=len(R); B=np.tile(np.eye(4),(n,1,1)); B[:,:3,:3]=R; B[:,:3,3]=heads
    Q=Rot.from_quat(r['poses'][pose]['q']).as_matrix(); G=np.zeros_like(B)
    for b,p in enumerate(r['parents']):
        L=np.eye(4); L[:3,:3]=Q[b]
        G[b]=B[b]@L if p<0 else G[p]@np.linalg.inv(B[p])@B[b]@L
    return G@np.linalg.inv(B)
def skin(path, V, S):
    raw=np.frombuffer(open(path,'rb').read(),np.uint8); n=len(V); I=raw[:n*4].reshape(n,4).astype(int); W=raw[n*4:].reshape(n,4)/255.
    Vh=np.c_[V,np.ones(n)]; return sum(W[:,k:k+1]*np.einsum('nij,nj->ni',S[I[:,k]],Vh)[:,:3] for k in range(4))
r=json.load(open(f'{REPO}/data/rig_v1.json')); H=np.array(r['head'])
items=sys.argv[1].split(',')
cols={'body':(0.55,0.4,0.33),'tee-purple':(0.35,0.25,0.5),'jeans':(0.25,0.35,0.55),'jacket':(0.4,0.3,0.2),'hoodie':(0.7,0.55,0.2),'tee-black':(0.1,0.1,0.1)}
parts=[]
for k,pose in enumerate(sys.argv[2].split(',') if len(sys.argv)>2 else ['relaxed','walking','hands_on_hips','arms_crossed']):
    S=fk(r,pose,H)
    for it in items:
        f='body' if it=='body' else it
        g=tm.load(f'{REPO}/assets/models/{f}.glb',force='mesh',process=False)
        V=skin(f'{REPO}/assets/models/{f}.skin.bin',g.vertices,S); V[:,0]+=(k-1.5)*0.9
        m=tm.Trimesh(V,g.faces,process=False); m.visual=tm.visual.ColorVisuals(m,face_colors=[int(c*255) for c in cols[it]]+[255]); parts.append(m)
tm.Scene(parts).export('/tmp/rigprev.glb')
