"""physiciansched3-3: 目的の等式の項ごとに、LP の点と最適解の寄与の差を、係数の大きさの組で分け、大きい項の行を出す: python3 ph_gap.py 点.npy"""
from lib import *; import pickle,os,sys
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/physiciansched3-3.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); A.eliminate_zeros(); C=A.tocsc(); o=np.load(f'{W}/w/physiciansched3-3.opt.npy'); x=np.load(sys.argv[1])
def sh(i,k=12): s,e=A.indptr[i:i+2]; return f"{m['rn'][i]} n={e-s} "+' '.join(f"{v:+.4g}{N[j]}{'i' if m['I'][j] else ''}({x[j]:.3g}|{o[j]:.3g})" for j,v in list(zip(A.indices[s:e],A.data[s:e]))[:k])+f" [{m['rl'][i]:g},{m['ru'][i]:g}]"
b=np.where(m['c'])[0][0]; print('目的',x[b],o[b],'行の破れ LP点',max((m['rl']-A@x).max(),(A@x-m['ru']).max()))
i=C.indices[C.indptr[b]]; s,e=A.indptr[i:i+2]; f=-1/A[i,b]; J=A.indices[s:e]; V=A.data[s:e]*f; J,V=zip(*[(j,v) for j,v in zip(J,V) if j!=b]); J=np.array(J);V=np.array(V)
T=collections.defaultdict(list); [T[round(float(v),2)].append(j) for j,v in zip(J,V)]
R=sorted(((v*(o[j]-x[j]).sum() if False else sum(v*(o[q]-x[q]) for q in js),v,len(js)) for v,js in T.items() for j in js[:1]),reverse=True); print('係数ごとの 差・係数・本数',[(round(a),v,k) for a,v,k in R[:12]],'…',[(round(a),v,k) for a,v,k in R[-4:]])
k=np.argsort(-V*(o[J]-x[J]))[:4]
for t in k:
    j=J[t]; print('項',N[j],V[t],'LP',x[j],'最適',o[j],'整数' if m['I'][j] else '連続'); [print('    ',sh(r)) for r in C.indices[C.indptr[j]:C.indptr[j+1]][:6] if r!=i]
# 一番差の大きい和の中を、係数ごと・連続/整数ごとに分ける
def split(i,t):
    s,e=A.indptr[i:i+2]; f=-1/A[i,t]; T=collections.defaultdict(list)
    for j,v in zip(A.indices[s:e],A.data[s:e]*f):
        if j!=t: T[round(float(v),2),bool(m['I'][j]),m['ub'][j]].append((v*(o[j]-x[j]),j))
    for kk,L in sorted(T.items(),key=lambda kv:-abs(sum(a for a,_ in kv[1])))[:8]: print('  組',kk,len(L),'差',round(sum(a for a,_ in L)),'LP',round(sum(x[j] for _,j in L),2),'最適',round(sum(o[j] for _,j in L),2))
    return sorted((q for L in T.values() for q in L),key=lambda a:-a[0])
t=J[k[0]]; i2=[r for r in C.indices[C.indptr[t]:C.indptr[t+1]] if r!=i][0]; L=split(i2,t); print([(round(a),N[j],round(x[j],3),round(o[j],3)) for a,j in L[:10]],'…',[(round(a),N[j]) for a,j in L[-5:]])
for a,j in L[:3]:
    print('項',N[j],round(a),x[j],o[j],'行',C.indptr[j+1]-C.indptr[j]); [print('    ',sh(r,16)) for r in C.indices[C.indptr[j]:C.indptr[j+1]][:6] if r!=i2]
