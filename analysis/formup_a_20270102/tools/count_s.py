"""形の数え (HiGHS の前処理の後): (ア) 上限なしの生産計画の線 (ロットサイズの道の形) (イ) 連続列の支配点の式: python3 count_s.py 全体の秒 → $W/w/count_s.jsonl
(ア): 等式の行 (連続列だけ) を、2 行に逆の符号・同じ大きさで出る連続列でつなぐ。隣が 2 つ以下で輪のない成分 (長さ 3 以上) で、外から入る列 (1 行だけの列) がどれも「x <= M y、M >= 成分の総需要」の可変上限を持ち、ほかの行に出ないもの。
(イ): x_v <= Σ x_u (係数そろい) の行だけに出る連続列 [0,1]。1 列を 0 にすると行だけから 0 になる列 v (連続) の対。LP は破れた分だけ足して 5 周"""
from lib import *; import os,sys,json,time,subprocess
W=os.environ['W']; out=f'{W}/w/count_s.jsonl'
def lots(m):
    A=m['A'].tocsr(); C=m['A'].tocsc(); I=m['I']; rl,ru=m['rl'],m['ru']; R=[i for i in range(A.shape[0]) if rl[i]==ru[i] and A.indptr[i+1]>A.indptr[i] and not I[A.indices[A.indptr[i]:A.indptr[i+1]]].any()]; S=set(R); adj=collections.defaultdict(set); ext=collections.defaultdict(list)
    for j in {int(j) for i in R for j in A.indices[A.indptr[i]:A.indptr[i+1]]}:
        r=C.indices[C.indptr[j]:C.indptr[j+1]]; v=C.data[C.indptr[j]:C.indptr[j+1]]; e=[(int(i),a) for i,a in zip(r,v) if i in S]; o=[int(i) for i in r if i not in S]
        if len(e)==2 and abs(e[0][1]+e[1][1])<1e-9: adj[e[0][0]].add(e[1][0]); adj[e[1][0]].add(e[0][0])
        elif len(e)==1: ext[e[0][0]].append((j,e[0][1],o))
        else: 
            for i,_ in e: ext[i].append((j,0.,o))
    seen=set(); good=[];line=0
    for i in R:
        if i in seen: continue
        st=[i];c=set()
        while st:
            u=st.pop()
            if u not in c: c.add(u); st+=adj[u]
        seen|=c
        if len(c)<3 or max(len(adj[u]) for u in c)>2 or sum(len(adj[u]) for u in c)!=2*(len(c)-1): continue
        line+=1; D=sum(abs(rl[u]) for u in c); ok=True
        for u in c:
            for j,a,o in ext[u]:
                if len(o)!=1 or a==0: ok=False;break
                k=o[0]; J=A.indices[A.indptr[k]:A.indptr[k+1]]; V=A.data[A.indptr[k]:A.indptr[k+1]]
                if len(J)!=2: ok=False;break
                y=[(q,v) for q,v in zip(J,V) if q!=j][0]; x=[v for q,v in zip(J,V) if q==j][0]
                if not I[y[0]] or abs(y[1]/x)*m['ub'][y[0]]<D*(1-1e-6): ok=False;break
            if not ok: break
        if ok: good.append(len(c))
    return line,good
def dom(m,T):
    A=m['A'].tocsr(); n=A.shape[1]; I=m['I']; cont=(~I)&(m['lb']==0)&(m['ub']<=1); 
    if not cont.any(): return None
    rows=[]; bad=set(); t0=time.time()
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]; c=J[cont[J]]
        if not len(c): continue
        if m['rl'][i]==0 and m['ru'][i]==INF: V=-V
        elif not(m['ru'][i]==0 and m['rl'][i]==-INF): bad.update(map(int,c)); continue
        p=J[V>0]
        if len(p)!=1 or abs(abs(V)-abs(V[0])).max()>1e-9 or (m['ub'][J]>1).any() or (m['lb'][J]<0).any(): bad.update(map(int,c)); continue
        rows.append((int(p[0]),tuple(map(int,J[V<0]))))
    good={j for j in np.where(cont)[0] if j not in bad}
    if not any(len(q)>1 and v in good for v,q in rows): return None
    occ=collections.defaultdict(list)
    for r,(v,q) in enumerate(rows): [occ[u].append(r) for u in q]
    by=collections.defaultdict(list); np_=0
    for a in list(occ):
        dead={a};st=[a];cnt={}
        while st:
            u=st.pop()
            for r in occ[u]:
                v,q=rows[r]; cnt[r]=cnt.get(r,0)+1
                if cnt[r]==len(q) and v not in dead: dead.add(v);st.append(v)
        for v in dead-{a}:
            if v in good: by[v].append(a); np_+=1
        if time.time()-t0>T: break
    return len(good),np_
if len(sys.argv)>2:
    p=sys.argv[2]; m=hpre(read(f'{W}/all/{p}.mps.gz'),time_limit=60.); r=dict(p=p)
    if len(m['c']): a,b=lots(m); r.update(line=a,lot=b,dom=dom(m,20))
    open(out,'a').write(json.dumps(r)+'\n')
else:
    done={json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set(); T0=time.time()
    for p in sorted(open(f'{W}/all.txt').read().split(),key=lambda p:os.path.getsize(f'{W}/all/{p}.mps.gz')):
        if p in done: continue
        if time.time()-T0>float(sys.argv[1]): break
        try: q=subprocess.run([sys.executable,__file__,'0',p],capture_output=True,text=True,timeout=200); e=q.stderr[-200:] if q.returncode else None
        except subprocess.TimeoutExpired: e='timeout'
        if e: open(out,'a').write(json.dumps(dict(p=p,err=e))+'\n')
