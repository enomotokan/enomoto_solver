"""kakapo: 機械ごとの順位の 0-1 z_jk を足し、S_j >= Σ_k e_jk z_jk、T_j >= Σ_k z_jk (e_jk + 後の工程 - 納期)+、Σ_i o_ij = Σ_k (k-1) z_jk。e_jk = 先頭の最早 + 短い方から k-1 本の長さ の和"""
import sys,io,contextlib
with contextlib.redirect_stdout(io.StringIO()): exec(open('kak_pos.py').read())
C=m['A'].tocsc(); succ=collections.defaultdict(list)
for a,b,v in prec: succ[a].append((b,v))
def tail(a):   # a の開始から各連続列までの最長
    d={a:0.}; st=[a]
    for _ in range(60):
        ch=0
        for u in list(d):
            for b,v in succ[u]:
                if d[u]+v>d.get(b,-INF)+1e-9: d[b]=d[u]+v; ch=1
        if not ch: break
    return d
due={}   # 終わりの列 -> (T の列, E の列, 納期)
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e];V=A.data[s:e]
    if len(J)==3 and not I[J].any() and m['rl'][i]==m['ru'][i]: k=[j for j in J if m['c'][j]==0][0]; t=[j for j,v in zip(J,V) if m['c'][j] and v<0][0]; due[k]=(t,[j for j in J if j not in(k,t)][0],m['rl'][i])
n0=len(N); new=0; rows=list(eq+fw); names=[]; 
for mi,c_ in enumerate(cs):
    K=len(c_); z={}; p={a:min(sep[a,b] for b in c_ if b!=a) for a in c_}; hmin=min(E0[a] for a in c_)
    for a in c_:
        for k in range(K): z[a,k]=n0+new; new+=1; names.append(f'z_{N[a]}_{k}')
    for a in c_: rows.append(({z[a,k]:1. for k in range(K)},1.,1.))
    for k in range(K): rows.append(({z[a,k]:1. for a in c_},1.,1.))
    for a in c_:
        r={z[a,k]:-float(k) for k in range(1,K)}; q=0.
        for b in c_:
            if b!=a: q+=o(r,b,a,1.)
        rows.append((r,-q,-q)); ps=sorted((p[b] for b in c_ if b!=a)); e_=[max(E0[a],hmin+sum(ps[:k])) for k in range(K)]
        rows.append(({a:1.,**{z[a,k]:-e_[k] for k in range(K)}},0.,INF)); d=tail(a)
        for f,(T_,E_,D_) in due.items():
            if f in d:
                w={z[a,k]:-(e_[k]+d[f]-D_) for k in range(K) if e_[k]+d[f]>D_}
                if w: rows.append(({T_:1.,**w},0.,INF))
n=n0+new; M=sp.lil_matrix((len(rows),n)); lo=[];hi=[]
for i,(r,l,h_) in enumerate(rows):
    for j,v in r.items(): M[i,j]+=v
    lo.append(l);hi.append(h_)
q=dict(m,A=sp.vstack([sp.hstack([m['A'],sp.csc_matrix((m['A'].shape[0],new))]),M.tocsc()]).tocsc(),rl=np.r_[m['rl'],lo],ru=np.r_[m['ru'],hi],rn=m['rn']+[f'p{i}' for i in range(len(rows))],c=np.r_[m['c'],np.zeros(new)],lb=np.r_[m['lb'],np.zeros(new)],ub=np.r_[m['ub'],np.ones(new)],I=np.r_[I,np.ones(new,bool)],cn=N+names)
# 最適解を延ばす
y=np.zeros(n); y[:n0]=x; 
for c_ in cs:
    for k,a in enumerate(sorted(c_,key=lambda a:x[a])): y[q['cn'].index(f'z_{N[a]}_{k}')]=1
a_=q['A']@y; print('足した列',new,'行',len(rows),'最適解の破れ',max((q['rl']-a_).max(),(a_-q['ru']).max())); r=lp(q); print('LP',r[:2],'最適 3645'); write(q,f'{W}/w/kak_rank.mps')
print('長さの和',[round(sum(min(sep[a,b] for b in c_ if b!=a) for a in c_)) for c_ in cs],'納期',sorted(v[2] for v in due.values()))
