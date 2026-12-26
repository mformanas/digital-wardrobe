import json, sys, numpy as np
from scipy.spatial.transform import Rotation as Rr
sys.path.insert(0,'/home/user/work/scripts')
REPO='/home/claude/digital-wardrobe'
def fk(rig, Q):
    n=len(rig['bones']); B=[]; G=[None]*n
    for i in range(n):
        M=np.eye(4); M[:3,:3]=Rr.from_quat(rig['rot'][i]).as_matrix(); M[:3,3]=rig['head'][i]; B.append(M)
    for i in range(n):
        L=np.eye(4); L[:3,:3]=Rr.from_quat(Q[i]).as_matrix(); p=rig['parents'][i]
        G[i]=B[i]@L if p<0 else G[p]@np.linalg.inv(B[p])@B[i]@L
    return np.array(B),np.array(G)
def mirror_name(n): return n[:-2]+'.R' if n.endswith('.L') else n[:-2]+'.L' if n.endswith('.R') else n
S=np.diag([-1.,1,1])
for f in (sys.argv[1:] if __name__ == '__main__' else []):
    path=f'{REPO}/data/{f}.json'; r=json.load(open(path)); b=r['bones']; n=len(b)
    QA=np.array(r['poses']['walking']['q']); B,G=fk(r,QA)
    # world rotation of each bone relative to its rest, mirrored across the body's midplane
    D=[G[i][:3,:3]@B[i][:3,:3].T for i in range(n)]
    Dm=[None]*n
    for i in range(n): Dm[b.index(mirror_name(b[i]))]=S@D[i]@S
    # back to local rotations: G_i = P_i L_i, P_i = G_p Bp^-1 B_i ; want G_i rot = Dm_i B_i rot
    Q=np.zeros((n,4)); Gm=[None]*n
    for i in range(n):
        p=r['parents'][i]; want=Dm[i]@B[i][:3,:3]
        P=B[i][:3,:3] if p<0 else Gm[p]@B[p][:3,:3].T@B[i][:3,:3]
        L=P.T@want; Q[i]=Rr.from_matrix(L).as_quat(); Gm[i]=want
    # check: positions mirror
    _,G2=fk(r,Q)
    for nm in ('foot.L','foot.R','wrist.L','wrist.R','lowerleg01.L'):
        print(f,nm,'A',G[b.index(nm)][:3,3].round(3),'B',G2[b.index(nm)][:3,3].round(3))
    r['poses']['walking_b']={'label':'Walking (other foot)','hidden':True,'q':[[round(float(c),6) for c in a] for a in Q]}
    json.dump(r,open(path,'w'),separators=(',',':'))
