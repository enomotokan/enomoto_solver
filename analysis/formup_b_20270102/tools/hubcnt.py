"""graphdraw の枢の束 (blk.py) の当たりを数える。読むだけ、部分問題は解かない: python3 hubcnt.py 並列。
当たり: 0-1 でない整数・連続の枢の束が 3 つ以上あり、ちょうど 2 つの束に触れる費用つきの列が、3 つの束の輪 (3 点の部分) を作る。"""
import sys; sys.path.insert(0,'.')
from lib import *
import json,os,subprocess,itertools
from concurrent.futures import ThreadPoolExecutor
def one(p):
    m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); C=m['A'].tocsc(); M,n=A.shape; c=m['c']; I=m['I']; B=I&(m['lb']>=0)&(m['ub']<=1); hub=~B&~((c!=0)&~I); r=dict(p=p,hub=int(hub.sum()))
    if r['hub']<3: return r
    H=A[:,np.flatnonzero(hub)]; H=(H!=0).astype(np.int32).tocsr(); T=(abs(C).sign().T.tocsr().astype(np.int32)@H).tocsr()   # 列 × 枢: 同じ行に出る枢
    ids=np.flatnonzero(hub); at={}
    cap=np.diff(T.indptr)
    eq=[i for i in np.flatnonzero((m['rl']==m['ru'])&(np.diff(A.indptr)>=2)) if B[A.indices[A.indptr[i]:A.indptr[i+1]]].all()]; U=set()
    for i in eq:
        J=A.indices[A.indptr[i]:A.indptr[i+1]]
        if cap[J].sum()>2000: continue
        u=frozenset(int(q) for j in J for q in T.indices[T.indptr[j]:T.indptr[j+1]])
        if 2<=len(u)<=40: U.add(u)
    sig=collections.defaultdict(list)
    for k,u in enumerate(U):
        for h in u: sig[h].append(k)
    g={};
    for h,ks in sig.items(): g[h]=tuple(ks)
    adj=collections.defaultdict(set)
    for j in np.flatnonzero((c!=0)&~hub):
        a=T.indices[T.indptr[j]:T.indptr[j+1]]
        if len(a) and len(a)<=200:
            s={g.get(int(h)) for h in a}
            if None not in s and len(s)==2: x,y=s; adj[x].add(y); adj[y].add(x)
    r.update(sel=len(U),grp=len(set(g.values())),edge=sum(map(len,adj.values()))//2,tri=sum(len(adj[a]&adj[b]) for a in adj for b in adj[a])//6); return r
if sys.argv[1].isdigit():
    P=open('../probs.txt').read().split(); out=open('hubcnt.jsonl','w')
    def f(p):
        try: q=subprocess.run([sys.executable,'hubcnt.py',p],capture_output=True,text=True,timeout=60); return q.stdout.splitlines()[-1] if q.stdout.strip() else json.dumps(dict(p=p,err=q.stderr[-150:]))
        except subprocess.TimeoutExpired: return json.dumps(dict(p=p,err='timeout'))
    with ThreadPoolExecutor(int(sys.argv[1])) as E:
        for l in E.map(f,sorted(P,key=lambda p:os.path.getsize(f'../mps/{p}.mps.gz'))): out.write(l+'\n'); out.flush()
else: print(json.dumps(one(sys.argv[1])))
