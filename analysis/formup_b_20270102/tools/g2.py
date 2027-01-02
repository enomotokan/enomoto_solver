exec(open('g1.py').read().split("print('組の行'")[0].replace("mode=='o'","False"))
import time
def build(rows,l):
    E=sp.lil_matrix((len(rows),n))
    for k,dd in enumerate(rows):
        for a,b in dd.items(): E[k,a]=b
    q=dict(m); q['A']=sp.vstack([A,E]).tocsc(); q['rl']=np.r_[m['rl'],l]; q['ru']=np.r_[m['ru'],[INF]*len(l)]; q['rn']=m['rn']+[f'N{k}' for k in range(len(l))]; return q
# x_P - x_i <= q - b の行 (連続 1 列 + 整数 2 列)
diff=collections.defaultdict(list)
for a,b in ge:
    q=[j for j in a if not I[j]]; o=[j for j in a if I[j] and not Bn[j]]
    if len(a)==3 and len(q)==1 and len(o)==2 and a[q[0]]==1 and sorted(a[j] for j in o)==[-1,1]:
        P=[j for j in o if a[j]==-1][0]; N=[j for j in o if a[j]==1][0]; diff[P,N].append((q[0],b))   # q + N - P >= b → P-N <= q-b
print('差の行',sum(map(len,diff.values())))
X=sorted({j for k in diff for j in k}); T=collections.defaultdict(dict)
for P,N,z,s in big:
    for i in X:
        if i in(P,N): continue
        for q,b in diff.get((P,i),[]):
            for r,e in diff.get((i,N),[]): T[min(q,r),max(q,r)][z]=max(T[min(q,r),max(q,r)].get(z,-9),s+b+e)
    for q,b in diff.get((P,N),[]): T[q,q][z]=max(T[q,q].get(z,-9),s+b)
r2=[]
for (q,r),Z in T.items():
    for G in gub:
        zz={z:-s for z,s in Z.items() if z in G and s>0}
        if zz: r2.append({q:1.,r:1.,**zz} if q!=r else {q:1.,**zz})
print('2 辺の行',len(r2))
for tag,rr in (('pair',rows),('tri',rows+r2)):
    q=build(rr,[0.]*len(rr)); ax=q['A']@x; v2=lp(q)[0]; print(tag,'違反 %.1e'%(q['rl']-ax).max(),'LP',v2,'閉じ %.1f%%'%(100*(v2-v)/(c@x-v))); write(q,f'{p}.{tag}.mps')
# 伸びの上限: 点 i とその隣だけの部分問題を整数で解いた値と、その LP
nm=[s[2:].rstrip(']').split(',')[1] if 0 else s for s in cn]; node=sorted({s[4:-1] for s in cn if s.startswith('x[r,')}); E=[tuple(s[7:-1].split(',')) for s in cn if s.startswith('dist[r,')]
def sub(V,tl=12):
    K=[j for j,s in enumerate(cn) if (s.startswith('x[') and s[4:-1] in V) or (s.startswith('dist[') and set(s[7:-1].split(','))<=V) or (s.startswith('zV[') and set(s[8:-1].split(','))<=V)]
    Ks=set(K); ro=[i for i,(j,w) in enumerate(R) if set(map(int,j))<=Ks]; B=A[ro][:,K].tocsc()
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('time_limit',float(tl)); h.setOptionValue('threads',1)
    h.passModel(toh(dict(A=B,c=c[K],lb=m['lb'][K],ub=m['ub'][K],rl=m['rl'][ro],ru=m['ru'][ro],I=I[K]))); h.run(); return h.getInfo().mip_dual_bound/86,h.modelStatusToString(h.getModelStatus())
for u in node:
    V={u}|{b for a,b in E if a==u}|{a for a,b in E if b==u}; k=sum(u in e for e in E)
    if k>=3:
        t=time.time(); r=sub(V,5); inn=sum(set(e)<=V for e in E); print(u,'次数',k,'中の辺',inn,'下界',round(r[0],2),r[1],'LP の同じ辺の和',round(sum(y[j] for j,s in enumerate(cn) if s.startswith('dist[') and set(s[7:-1].split(','))<=V),2),'最適解で',round(sum(x[j] for j,s in enumerate(cn) if s.startswith('dist[') and set(s[7:-1].split(','))<=V),2),round(time.time()-t,1))
