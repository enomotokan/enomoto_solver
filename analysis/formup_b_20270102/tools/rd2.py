"""rd-rplusc-21: x1 の接線 (3 つの選びの大 M) を組ごとに箱の中で最小化し、選び 1 つ・2 つごとの最小を見る"""
from lib import *; import fam,time,itertools
p='rd-rplusc-21'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; cn=m['cn']; T=collections.defaultdict(list); x1=cn.index('x1')
for i in np.flatnonzero(np.diff(ip)>=5):
    j=ix[ip[i]:ip[i+1]]; v=va[ip[i]:ip[i+1]]; b=abs(v)>=9e6
    if b.sum()==3 and x1 in j: T[tuple(sorted(j[b].tolist()))].append((dict(zip(j[~b].tolist(),v[~b].tolist())),m['rl'][i]+1e7*3))
Y=sorted({c for t in T.values() for d,_ in t for c in d}-{x1}); print('連続',[cn[c] for c in Y],m['lb'][Y],m['ub'][Y]); G,B=fam.groups(m); u={z for t in T for z in t}; print('0-1',len(u),'選びの行',len(G),[ (len(g),e,len([1 for z,s in g if z in u])) for g,e in G if any(z in u for z,s in g)][:12])
cog=collections.defaultdict(set)
for t in T:
    for z in t: cog[z]|=set(t)
parts=[]; left=set(u)
while left:
    z=min(left); g={w for w in u if w not in cog[z] or w==z}; parts.append(sorted(g)); left-=g
print('一緒に出ない組',[len(g) for g in parts])
t0=time.time(); lo,hi=m['lb'][Y],m['ub'][Y]; val={}
# 頂点の列挙の代わりに、箱の上の x1 の最小 (凸) を小さな LP で
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1)
for c in range(3): h.addVar(float(lo[c]),float(hi[c]))
h.addVar(-INF,INF); h.changeColCost(3,1.); K=max(map(len,T.values()))
for r in range(K): h.addRow(-INF,INF,4,np.arange(4),np.ones(4))
for t,R in T.items():
    for r in range(K):
        d,b=R[min(r,len(R)-1)]
        for c in range(3): h.changeCoeff(r,c,float(d.get(Y[c],0.)))
        h.changeCoeff(r,3,float(d[x1])); h.changeRowBounds(r,float(b),INF)
    h.run(); val[t]=h.getInfo().objective_function_value
print('秒',round(time.time()-t0,1)); v=np.array(list(val.values())); print('組の最小値',np.percentile(v,[0,5,25,50,75,100]).round(1))
import pickle; pickle.dump((dict(val),parts),open('rd2.pkl','wb'))
for g in parts:
    mm={z:min(val[t] for t in T if z in t) for z in g}; print([(cn[z],round(x)) for z,x in mm.items()][:30])
