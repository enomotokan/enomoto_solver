import sys; sys.path.insert(0,'.')
from lib import *
import gzip,time
p='neos-4300652-rahue'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); n=len(m['c']); nr=A.shape[0]
d={nm:j for j,nm in enumerate(m['cn'])}; x=np.zeros(n)
for l in gzip.open(f'../sol/{p}.1.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
R=[(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]]) for i in range(nr)]
# 等しい 2 列 (x=y) をまとめる
par=list(range(n))
def f(a):
    while par[a]!=a: par[a]=par[par[a]]; a=par[a]
    return a
for i,(j,v) in enumerate(R):
    if len(j)==2 and m['rl'][i]==m['ru'][i]==0 and v[0]==-v[1]: a,b=sorted((f(j[0]),f(j[1]))); par[b]=a
rep=np.array([f(a) for a in range(n)])
# 3 項の行 w >= x+z-1 から積を拾い、w<=x, w<=z を確かめる
le=set()
for i,(j,v) in enumerate(R):
    if len(j)==2:
        if m['ru'][i]==0 and m['rl'][i]==-INF: a=j[v>0];b=j[v<0]
        elif m['rl'][i]==0 and m['ru'][i]==INF: a=j[v<0];b=j[v>0]
        else: continue
        if len(a)==1 and abs(v).tolist()==[1,1]: le.add((rep[a[0]],rep[b[0]]))
prod={}; drop=[]
for i,(j,v) in enumerate(R):
    if len(j)==3 and m['rl'][i]==-1 and m['ru'][i]==INF and sorted(v)==[-1,-1,1]:
        w=rep[j[v>0][0]]; a,b=rep[j[v<0]]
        if (w,a) in le and (w,b) in le: prod[w]=(a,b); drop.append(i)
gub=[tuple(rep[j]) for i,(j,v) in enumerate(R) if m['rl'][i]==m['ru'][i]==1 and (v==1).all() and m['I'][j].all()]
g=collections.defaultdict(set)
for S in gub:
    for z in S: g[z].add(S)
W={}
for w,(a,b) in prod.items(): W.setdefault((a,b),w); W.setdefault((b,a),w)
xs=sorted({a for (a,b) in W if b in g}); link=[]
for a in xs:
    for S in {S for (q,b) in [] for S in ()} or {S for z in [b for b in g if (a,b) in W] for S in g[z]}:
        if all((a,z) in W for z in S): link.append((a,S))
print('products',len(prod),'links',len(link),'gub',len(set(gub)))
# クリーク x の行 (Σ<=1) × z
clq=[tuple(sorted(set(rep[j]))) for i,(j,v) in enumerate(R) if m['ru'][i]==1 and m['rl'][i]==-INF and (v==1).all()]
print('cliques',len(clq),len(set(clq)))
rows=[];rl=[];ru=[]
def add(d,l,u): rows.append(d); rl.append(l); ru.append(u)
mode=sys.argv[1]  # a: 和だけ / c: 和+クリーク積 / 's' 行を外して置き換え。注意: 'as' は w<=z も外したまま足し直さないので正しい書き換えではない (README 1 節の訂正)。正しいのは 'cs' と prod.py の R
dropset=set()
if 's' in mode: dropset=set(drop)|{i for i,(j,v) in enumerate(R) if len(j)==2 and m['rl'][i]!=m['ru'][i] and any(rep[q] in prod for q in j)}
L=collections.defaultdict(list)
for a,S in link: add({a:-1.,**{W[a,z]:1. for z in S}},0.,0.); L[a].append(S)
k0=len(rows)
if 'c' in mode:
    seen=set()
    for Q in set(clq):
        for S in set(s for a in Q for s in L[a]):
            q=[a for a in Q if S in L[a]]
            for z in S: add({**{W[a,z]:1. for a in q},z:-1.},-INF,0.); seen|={(a,z) for a in q}
    for a,S in link:
        for z in S:
            if (a,z) not in seen: add({W[a,z]:1.,z:-1.},-INF,0.)
keep=[i for i in range(nr) if i not in dropset]
ri=[];ci=[];va=[]
for k,i in enumerate(keep):
    ri+= [k]*len(R[i][0]); ci+=list(R[i][0]); va+=list(R[i][1])
for k,dd in enumerate(rows):
    for a,b in dd.items(): ri.append(len(keep)+k); ci.append(a); va.append(b)
q=dict(m); q['A']=sp.csc_matrix((va,(ri,ci)),shape=(len(keep)+len(rows),n)); q['rl']=np.r_[m['rl'][keep],rl]; q['ru']=np.r_[m['ru'][keep],ru]; q['rn']=[f'R{i}' for i in range(len(keep)+len(rows))]
ax=q['A']@x; print(mode,stat(q),'最適解の違反',max((q['rl']-ax).max(),(ax-q['ru']).max()))
t=time.time(); print('LP',lp(q)[:2],round(time.time()-t,1)); h=hpre(q); print('HiGHS 前処理後',stat(h))
write(q,f'{p}.{mode}.mps')
