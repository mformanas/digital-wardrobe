import json, sys, numpy as np
from scipy.spatial.transform import Rotation as Rr
sys.path.insert(0,'/home/user/work/scripts'); from walk_pose import fk, REPO
def slerp(a,b,t):
    out=[]
    for x,y in zip(a,b):
        if np.dot(x,y)<0: y=-y
        out.append(Rr.from_quat([x,y]).mean(weights=[1-t,t]).as_quat())
    return np.array(out)
def rotw(r,Q,name,ax,deg):
    B,G=fk(r,Q); b=r['bones']; i=b.index(name); p=r['parents'][i]
    P=(G[p]@np.linalg.inv(B[p])@B[i])[:3,:3]; Rw=Rr.from_rotvec(np.array(ax)*np.radians(deg)).as_matrix()
    Q=Q.copy(); Q[i]=Rr.from_matrix(P.T@Rw@P@Rr.from_quat(Q[i]).as_matrix()).as_quat(); return Q
TH=float(sys.argv[1]) if len(sys.argv)>1 else 25; KN=float(sys.argv[2]) if len(sys.argv)>2 else 50
for f in ('rig_v1','rig_v2'):
    path=f'{REPO}/data/{f}.json'; r=json.load(open(path)); b=r['bones']
    A=np.array(r['poses']['walking']['q']); Bq=np.array(r['poses']['walking_b']['q'])
    M=slerp(A,Bq,0.5)
    out={}
    for side in ('R','L'):   # in A->B the R leg swings forward; in B->A the L leg
        Q=M.copy()
        for sgn in (1,-1):
            Qt=rotw(r,Q,f'upperleg01.{side}',[sgn,0,0],TH); _,G=fk(r,Qt)
            if G[b.index(f'foot.{side}')][2,3] > fk(r,Q)[1][b.index(f'foot.{side}')][2,3]: Q=Qt; break
        Q0=Q
        for sgn in (1,-1):
            Qt=rotw(r,Q0,f'lowerleg01.{side}',[sgn,0,0],KN); _,G=fk(r,Qt)
            if G[b.index(f'foot.{side}')][2,3] < fk(r,Q0)[1][b.index(f'foot.{side}')][2,3]: Q=Qt; break
        _,G=fk(r,Q); _,Gm=fk(r,M)
        print(f,side,'foot mid',Gm[b.index(f'foot.{side}')][:3,3].round(3),'pass',G[b.index(f'foot.{side}')][:3,3].round(3),'other',G[b.index('foot.'+('L' if side=='R' else 'R'))][:3,3].round(3))
        r['poses'][f'walk_pass_{side}']={'label':'pass','hidden':True,'q':[[round(float(c),6) for c in a] for a in Q]}
    json.dump(r,open(path,'w'),separators=(',',':'))
