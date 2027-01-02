"""小さい部分問題の最小費用の行 (問題名によらない形)。
部分: 0-1 でない列 (枢) の組 H を 1 つ決め、K = H と「触れる枢が全部 H に入る」列。行は K に収まる行だけ。min Σ_{K} c x を小さな MIP で解き、Σ_K c x >= 下界 を足す。
H の育て方: 費用のある列の触れる枢から始め、K に新しく収まる行が一番多い枢の束 (「ちょうど 1 つ」の行などで結ばれた枢) を足す。
python3 blk.py MPS 最適 [枢の束の数の上限] [出力 MPS]"""
import sys; sys.path.insert(0,'.')
from lib import *
import time
from multiprocessing import Pool
m=read(sys.argv[1]); A=m['A'].tocsr(); C=m['A']; M,n=A.shape; c=m['c'].copy(); I=m['I']; B=I&(m['lb']>=0)&(m['ub']<=1)
KM=int(sys.argv[3]) if len(sys.argv)>3 else 4; sg=1 if 'in' in str(m['sense']).lower() and 'max' not in str(m['sense']).lower() else -1
ro=lambda i:A.indices[A.indptr[i]:A.indptr[i+1]]; co=lambda j:C.indices[C.indptr[j]:C.indptr[j+1]]
hub=np.array([(not B[j]) and not (c[j] and not I[j]) for j in range(n)])   # 枢: 0-1 でなく、費用つきの連続列でもない列
at=[frozenset(int(k) for i in co(j) for k in ro(i) if hub[k]) for j in range(n)]
at=[a if not hub[j] else frozenset([j]) for j,a in enumerate(at)]
# 枢の束: 0-1 の列を通じて同じ行に出る枢の集合どうしを結ぶ。同じ触れ方 (軸の違うだけ) の枢を 1 つの束に: 費用の行 (同じ Σ=1 の行) に出る枢の和集合
uni=collections.Counter()
for i in range(M):
    if m['rl'][i]==m['ru'][i] and B[ro(i)].all():
        u=frozenset().union(*[at[j] for j in ro(i)]); uni[u]+=1
print('枢',int(hub.sum()),'選びの行の枢の和',collections.Counter(len(u) for u in uni).most_common(5))
# 束 = 和の集合 U どうしの共通部分の最小のもの
U=[u for u in uni if 2<=len(u)<=40]; at2=collections.defaultdict(list)
for k,u in enumerate(U):
    for h in u: at2[h].append(k)
sigs=collections.defaultdict(set)
for h,ks in at2.items(): sigs[tuple(ks)].add(h)
gp=[frozenset(s) for s in sigs.values()]; g=dict((h,k) for k,s in enumerate(gp) for h in s)
print('束',len(gp),'大きさ',collections.Counter(map(len,gp)).most_common(4))
need=[frozenset(g[h] for h in a if h in g) if a and all(h in g for h in a) else None for a in at]
adj=collections.defaultdict(collections.Counter)
for j in range(n):
    if need[j] and c[j] and len(need[j])==2: a,b=need[j]; adj[a][b]+=1; adj[b][a]+=1
def grow(k):
    S={frozenset(e) for a in adj for e in [(a,b) for b in adj[a]]}
    while k>2: S={s|{b} for s in S for a in s for b in adj[a] if b not in s}; k-=1
    return S
bycol=collections.defaultdict(list)
for j in range(n):
    if need[j]: bycol[need[j]].append(j)
import itertools
def solve(H):
    K=[j for r in range(1,min(len(H),4)+1) for s in itertools.combinations(sorted(H),r) for j in bycol.get(frozenset(s),[])]; Ks=set(K)
    rs=sorted({int(i) for j in K for i in co(j)}); rs=[i for i in rs if set(map(int,ro(i)))<=Ks]
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',5.)
    h.passModel(toh(dict(A=A[rs][:,K].tocsc(),c=np.array([c[j] if len(need[j])>=2 else 0. for j in K]),lb=m['lb'][K],ub=m['ub'][K],rl=m['rl'][rs],ru=m['ru'][rs],I=I[K]))); t=time.time(); h.run()
    return [j for j in K if c[j] and len(need[j])>=2],h.getInfo().mip_dual_bound,time.time()-t,len(K)
if __name__=='__main__':
    opt=float(sys.argv[2]); v=lp(m)[0]; rows=[];lo=[]
    with Pool(3) as P:
        for k in range(3,KM+1):
            S=[H for H in grow(k) if k==3 or sum(b in adj[a] for a,b in itertools.combinations(H,2))>=k]; t=time.time(); R=P.map(solve,S,chunksize=2)
            for K,b,_,_ in R:
                if abs(b)<1e20: rows.append({j:c[j] for j in K}); lo.append(b-1e-6*max(1,abs(b)))
            E=sp.lil_matrix((len(rows),n))
            for i,d in enumerate(rows):
                for a,b in d.items(): E[i,a]=b
            q=dict(m); q['A']=sp.vstack([A,E]).tocsc(); q['rl']=np.r_[m['rl'],lo]; q['ru']=np.r_[m['ru'],[INF]*len(lo)]; q['rn']=m['rn']+[f'N{i}' for i in range(len(lo))]; w=lp(q)[0]
            print(f'束 {k}: 部分 {len(S)} 列 {max(r[3] for r in R) if R else 0} 手間 {sum(r[2] for r in R):.1f} 秒 (壁 {time.time()-t:.1f}) LP {v:.1f} → {w:.1f} 閉じ {100*(w-v)/(opt-v):.1f}%',flush=True)
            if len(sys.argv)>4: write(q,sys.argv[4]+f'.k{k}.mps')
