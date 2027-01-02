exec(open('ro1.py').read().split("# 地点: 行 i")[0])
from multiprocessing import Pool
v,x,pi=rb.lpx(m); kx,xs=rb.best(p,m)
L0=list(K.values()); ta={};he={}
def ends(L):
    t={};h={}
    for i in L:
        sg=None
        for j,w in zip(*row(i)):
            (t if w>0 else h).setdefault(arc[int(j)],set()).add(i)
    return t,h
# 需要 0 の行を地点の名前にし、他の需要の行は弧の端の一致で名前を付ける
t0,h0=ends(L0[0]); lab={i:a for a,i in enumerate(L0[0])}; AT={}
for a in range(len(cap)):
    s=t0.get(a,set())|h0.get(a,set()); AT[a]=frozenset(lab[i] for i in s)
TH={}   # 弧 → (出る地点, 入る地点)
def sign(L,lab):
    for i in L:
        if m['rl'][i]!=0: continue
        for j,w in zip(*row(i)): TH.setdefault(arc[int(j)],[None,None])[0 if w>0 else 1]=lab[i]
print('弧の端の数',collections.Counter(len(s) for s in AT.values()))
for L in L0[1:]:
    for i in L:
        c=collections.Counter(q for j in row(i)[0] for q in AT[arc[int(j)]]); lab[i]=c.most_common(1)[0][0]
for L in L0: sign(L,lab)
print('向きの読めた弧',sum(None not in t for t in TH.values()),'/',len(cap))
print('地点ごとの行',collections.Counter(collections.Counter(lab.values()).values()))
D=[]
for L in L0:
    e=[lab[i] for i in L if m['rl'][i]!=0]; u=next(i for i in L if m['rl'][i]!=0); e=e if all(TH[arc[int(j)]][0]==lab[u] for j in row(u)[0]) else e[::-1]; w=[dem[int(j)] for i in L for j in row(i)[0]][0]; D.append((tuple(e),w,[float(m['rl'][i]) for i in L if m['rl'][i]!=0]))
print('需要の例',D[:3])
# 辺: 容量の列 2 本 (両方向) = 同じ段の列
mod={}
for a,c in enumerate(capv):
    i=[int(i) for i in C.indices[C.indptr[c]:C.indptr[c+1]] if int(i)!=cap[a]][0]; mod[a]={int(j):-w for j,w in zip(*row(i)) if j!=c}
edge=collections.defaultdict(list)
for a in mod: edge[tuple(sorted(mod[a]))].append(a)
cs={}
for i in C.indices[C.indptr[cost[0]] if 0 else C.indptr[np.flatnonzero(m['c'])[0]]:C.indptr[np.flatnonzero(m['c'])[0]+1]]:
    for z in row(i)[0]:
        if z!=np.flatnonzero(m['c'])[0]:
            for r in C.indices[C.indptr[z]:C.indptr[z+1]]:
                if r!=i: d={int(j):-w for j,w in zip(*row(r)) if j!=z}; cs[tuple(sorted(d))]=(int(z),d)
print('辺',len(edge),'費用つき',len(set(edge)&set(cs)))
fixed1={int(row(i)[0][0]) for i in range(A.shape[0]) if ln[i]==1 and m['rl'][i]==1}
def cut(S):
    S=set(S); ed=[e for e,a in edge.items() if len(set(TH[a[0]])&S)==1]; cross=[w for e,w,_ in D if len(set(e))==2 and len(set(e)&S)==1]; need=sum(cross)
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',2.); tot=0;ob=0
    for e in ed:
        z,c=cs[e]; cp=mod[edge[e][0]]; o=sorted(e); y=[h.addBinary() for _ in o]
        for k in range(len(o)-1): h.addConstr(y[k]>=y[k+1])
        for k,q in enumerate(o):
            if q in fixed1: h.addConstr(1.*y[k]>=1)
        tot+=sum(float(cp[q])*y[k] for k,q in enumerate(o)); ob+=sum(float(c[q])*y[k] for k,q in enumerate(o))
    need_1=max(sum(w for e,w,_ in D if e[0] in S and e[1] not in S),sum(w for e,w,_ in D if e[1] in S and e[0] not in S))
    h.addConstr(tot>=float(NEED(need,need_1))); h.minimize(ob); return [cs[e][0] for e in ed],h.getInfo().mip_dual_bound
