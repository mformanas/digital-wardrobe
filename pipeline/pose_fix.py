import json, sys, numpy as np, trimesh as tm
from scipy.spatial.transform import Rotation as Rr
sys.path.insert(0,'/home/user/work/scripts'); from pose_tools import *
from trimesh.proximity import closest_point
REPO='/home/claude/digital-wardrobe'
def fk(rig, Q):
    n=len(rig['bones']); B=[]; G=[None]*n
    for i in range(n):
        M=np.eye(4); M[:3,:3]=Rr.from_quat(rig['rot'][i]).as_matrix(); M[:3,3]=rig['head'][i]; B.append(M)
    for i in range(n):
        L=np.eye(4); L[:3,:3]=Rr.from_quat(Q[i]).as_matrix(); p=rig['parents'][i]
        G[i]=B[i]@L if p<0 else G[p]@np.linalg.inv(B[p])@B[i]@L
    return np.array(B),np.array(G)
def skin(rig,Q):
    B,G=fk(rig,Q); M=G@np.linalg.inv(B); return apply(blend(M,I4,W4),BODY_V),B,G
r1=json.load(open(f'{REPO}/data/rig_v1.json')); b=r1['bones']
Q=np.array(r1['poses']['hands_on_hips']['q'])
V,B,G=skin(r1,Q)
print('check vs body_posed', np.abs(V-body_posed('hands_on_hips')).max())
hand=np.array([any(k in x for k in ('wrist','finger','metacarpal')) for x in b]); H=(W4*hand[I4]).sum(1)>0.5
torso=np.array([x.startswith(('root','pelvis','spine','upperleg01')) for x in b]); T=(W4*torso[I4]).sum(1)>0.5
keep=T[BODY_F].all(1)
def depth(V,side):
    M=tm.Trimesh(V,BODY_F[keep],process=False); sel=H&(np.sign(V[:,0])==side)
    cp,d,tri=closest_point(M,V[sel]); s=np.einsum('ij,ij->i',V[sel]-cp,M.face_normals[tri]); return np.percentile(s,[5,50])*100, np.abs(d).min()*100
def withdelta(rig,Q,th,ax_world):
    Q=Q.copy(); B,G=fk(rig,Q)
    for side,nm in ((1,'upperarm01.L'),(-1,'upperarm01.R')):
        i=rig['bones'].index(nm); p=rig['parents'][i]; P=(G[p]@np.linalg.inv(B[p])@B[i])[:3,:3]
        Rw=Rr.from_rotvec(np.array(ax_world)*th*side).as_matrix()
        L=Rr.from_quat(Q[i]).as_matrix(); Q[i]=Rr.from_matrix(P.T@Rw@P@L).as_quat()
    return Q
print('L side x sign of wrist', np.sign(G[b.index('wrist.L')][0,3]))
for ax in ():
  for th in np.radians([0,4,8,12,16]):
    Q2=withdelta(r1,Q,th,ax); V2,_,G2=skin(r1,Q2)
    print(np.degrees(th).round(), 'wristL x', G2[b.index('wrist.L')][:3,3].round(3), depth(V2,1))
th=np.radians(13)
for f in ('rig_v1','rig_v2'):
    path=f'{REPO}/data/{f}.json'; r=json.load(open(path)); q=np.array(r['poses']['hands_on_hips']['q'])
    q2=withdelta(r,q,th,[0,0,1]); r['poses']['hands_on_hips']['q']=[[round(float(c),6) for c in a] for a in q2]
    json.dump(r,open(path,'w'),separators=(',',':'))
    if f=='rig_v1':
        V2,_,G2=skin(r,q2); print('v1 depth L,R',depth(V2,1),depth(V2,-1))
        d=json.load(open(f'{W}/body/poses_v1.json')); Tm=np.array(d['T'])
        d['poses']['hands_on_hips']=(G2@np.linalg.inv(Tm)).reshape(-1).tolist() if np.array(d['poses']['hands_on_hips']).ndim==1 else (G2@np.linalg.inv(Tm)).tolist()
        json.dump(d,open(f'{W}/body/poses_v1.json','w'))
        print('check', np.abs(body_posed('hands_on_hips')-V2).max())
