"""kakapo: 順序の対から機械 (どの 2 仕事も間が要る組) を作り、位置の行 S_j >= Σ_i p_i o_ij + 先頭、後ろ向きの行を足した LP。o_ij は「i が j の前」の 0-1。p は 2 つの機械の選び方があるときは小さい方"""
from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/neos-5107597-kakapo.pkl','rb')); A=m['A'].tocsr(); N=m['cn']; I=m['I']; x=np.load(f'{W}/w/neos-5107597-kakapo.opt.npy')
need=collections.defaultdict(list)   # (i,j): [(間, 列, 列がこの値のとき効く)]
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e];V=A.data[s:e]; b=I[J]
    if b.sum()!=1: continue
    k=J[b][0]; B=V[b][0]; to=[j for j,v in zip(J,V) if j!=k and v>0][0]; fr=[j for j,v in zip(J,V) if j!=k and v<0][0]; r=m['rl'][i]
    need[fr,to].append((r,k,0) if B>0 else (r-B,k,1))
print('対ごとの行の数',collections.Counter((len(v),tuple(sorted((a,c) for a,_,c in v))) if max(a for a,_,_ in v)>1 else (len(v),'1') for v in need.values()).most_common(12))
for p in (('C0001','C0006'),('C0006','C0001'),('C0001','C0020'),('C0020','C0001'),('C0001','C0002')):
    print(p,[(a,N[k],c,x[k]) for a,k,c in need[N.index(p[0]),N.index(p[1])]])
C=m['A'].tocsc(); nb=[j for j in range(len(N)) if I[j] and C.indptr[j+1]-C.indptr[j]>2]; print('機械の選びの列',len(nb),[N[j] for j in nb][:10])
j=nb[0]; 
for i in C.indices[C.indptr[j]:C.indptr[j+1]][:10]: s,e=A.indptr[i:i+2]; print('  ',' '.join(f"{v:+g}{N[q]}" for q,v in zip(A.indices[s:e],A.data[s:e])),m['rl'][i],m['ru'][i])
# 間が 1 より長い対のグラフの成分
adj=collections.defaultdict(set)
for (a,b),L in need.items():
    if max(r for r,_,_ in L)>1: adj[a].add(b)
seen=set(); cs=[]
for a in adj:
    if a in seen: continue
    st=[a];c=set()
    while st:
        u=st.pop()
        if u in c: continue
        c.add(u); st+=adj[u]
    seen|=c; cs.append(sorted(c))
for c in cs: print('機械の組',len(c),'辺',sum(len(adj[a]) for a in c),[N[a] for a in c],'小さい間',[min(r for b in adj[a] for r,_,_ in need[a,b]) for a in c],'大きい間',[max(r for b in adj[a] for r,_,_ in need[a,b]) for a in c])
# ---- 位置の行 ----
print('=====')
pos={}   # (i,j) -> (列, 値) : その列がその値なら i が j の前。裏返しの 2 本は 1 本にまとめる
sep={}; comp={}
for (a,b),L in need.items():
    R=need[b,a]; assert len(L)==2 and len(R)==2
    # L の (列 k, c) と R の (列 k, 1-c) は同じ列
    (r1,k1,c1),(r2,k2,c2)=L; assert {k for _,k,_ in R}=={k1,k2} and all((1-c)==dict([(k1,c1),(k2,c2)])[k] for _,k,c in R)
    comp[min(k1,k2),max(k1,k2)]=(c1==c2); pos[a,b]=(k1,c1); sep[a,b]=max(r1,r2)
print('列の対',len(comp),collections.Counter(comp.values()))
p2=[sorted({sep[a,b] for b in c if b!=a}) for c in cs for a in c]; print('先の仕事 a の間は相手によらないか',collections.Counter(len(v) for v in p2))
def run(rows,nm,show=0):
    n=len(N); M=sp.lil_matrix((len(rows),n)); lo=[];hi=[]
    for i,(r,l,h) in enumerate(rows):
        for j,v in r.items(): M[i,j]+=v
        lo.append(l);hi.append(h)
    q=dict(m,A=sp.vstack([m['A'],M.tocsc()]).tocsc(),rl=np.r_[m['rl'],lo],ru=np.r_[m['ru'],hi],rn=m['rn']+[f'p{i}' for i in range(len(rows))]); a=q['A']@x; print(nm,'行 +',len(rows),'LP',lp(q)[:2],'最適解の破れ',max((q['rl']-a).max(),(a-q['ru']).max()),flush=True); return q
def o(r,a,b,v):    # v * [a が b の前] を足す。戻り値は定数
    k,c=pos[a,b]
    if c: r[k]=r.get(k,0)+v; return 0.
    r[k]=r.get(k,0)-v; return v
eq=[({k1:1.,k2:(1. if not s else -1.)},1. if not s else 0.,1. if not s else 0.) for (k1,k2),s in comp.items()]
q0=run(eq,'裏返しの等式')
# 最早開始 = 仕事の中の先行だけの最長路
c=[j for j in range(len(N)) if not I[j]]; ea=lp(dict(m,c=np.zeros(len(N))))  # 使わない
prec=[]; 
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e];V=A.data[s:e]
    if len(J)==2 and not I[J].any(): fr=J[V<0][0];to=J[V>0][0]; prec.append((fr,to,m['rl'][i])); 
    if len(J)==2 and not I[J].any() and m['rl'][i]==m['ru'][i]: prec.append((to,fr,-m['rl'][i]))
E0={j:0. for j in c}
for _ in range(200):
    ch=0
    for a,b,v in prec:
        if E0[a]+v>E0[b]+1e-9: E0[b]=E0[a]+v; ch=1
    if not ch: break
fw=[]
for c_ in cs:
    for b in c_:
        r={b:1.}; k=min(E0[a] for a in c_)
        for a in c_:
            if a!=b: k+=o(r,a,b,-min(sep[a,z] for z in c_ if z!=a))*-1 if 0 else 0
        k=min(E0[a] for a in c_); cst=0.
        for a in c_:
            if a!=b: cst+=o(r,a,b,-min(sep[a,z] for z in c_ if z!=a))
        fw.append((r,k-cst,INF))
q1=run(eq+fw,'+ 前の仕事の和')
# 前の仕事 a の機械の後の工程と合わせ、仕事の先行も使った形: 先頭 r をその順序の中の最小にする持ち上げは後で
al=sorted({a for a,_ in need}); tri=[]
for c_ in cs:
    for i in c_:
        for j in c_:
            for l in c_:
                if i<j and i<l and j!=l: r={}; k=0.; k+=o(r,i,j,1.);k+=o(r,j,l,1.);k+=o(r,l,i,1.); tri.append((r,-INF,2.-k))
q2=run(eq+fw+tri,'+ 推移性'); write(q1,f'{W}/w/kak_fw.mps'); pickle.dump((cs,pos,sep,E0,comp),open(f'{W}/w/kak.pkl','wb'))
