import gzip,re,math,os
L='analysis/removeC_20261224/logs/'
R={0:[],1:[]};T={0:[],1:[]}
def one(tag,q,s):
    f=f'{L}{tag}_30n20b8{q}_s{s}.log.gz'
    if not os.path.exists(f): return None
    t=gzip.open(f,'rt',errors='replace').read()
    g=lambda p:(re.findall(p,t) or [None])[-1]
    a,n,l,e=g(r'after root heuristics: incumbent \S+ \(([\d.]+)s'),g(r'node diag: nodes (\d+)'),g(r'node LPs (\d+)'),g(r'finish start \w+ \(([\d.]+)s')
    return None if None in(a,n,l,e) else (float(e)-float(a),int(n),int(l),t)
runs=[({1:('fd0','fd1u')}.get(s,('fd13_0','fd13_1')),q,s) for s in(1,2,3) for q in ['']+['__q%d'%i for i in range(1,9)]]
runs+=[(('f15_0','f15_1'),q,1) for q in ['']+['__q%d'%i for i in range(1,9)]]
for name,sel in(('fd13',runs[:27]),('fd15',runs[27:])):
  for v in(0,1):
    x=[r for r in(one(t[v],q,s) for t,q,s in sel) if r]
    b=[r for r in x if r[1]>=100]
    print(name,'切入'[v],len(x),'木の秒の和 %.0f ノード %d LP %d  → %.1f ノード/秒; 100 ノード以上だけの中央 %.1f'%(sum(r[0] for r in x),sum(r[1] for r in x),sum(r[2] for r in x),sum(r[1] for r in x)/sum(r[0] for r in x),sorted(r[1]/max(r[0],.01) for r in b)[len(b)//2]), '木の秒の中央 %.1f'%sorted(r[0] for r in x)[len(x)//2])
print()
def su(tag,q,s):
    r=one(tag,q,s)
    if not r: return None
    t=r[3]; m=re.search(r'node diag: nodes (\d+) node LPs (\d+) mean rows ([\d.]+) iters (\d+) \(\S+ LP secs ([\d.]+)',t)
    if not m: return None
    b=re.search(r'tree first LPs restored (\d+) iters (\d+) \S+ others (\d+) iters (\d+)',t)
    c=re.search(r'leaves infeasible (\d+) bound (\d+)',t)
    return [r[0]]+[float(x) for x in m.groups()]+[float(x) for x in b.groups()]+[float(x) for x in c.groups()]
for v in(0,1):
    x=[r for r in(su(t[v],q,s) for t,q,s in runs) if r]
    S=[sum(c) for c in zip(*x)]
    print('切入'[v],'組',len(x),'木 %.0f 秒 LP %.0f 秒 | ノード/LP %.2f 反復/LP %.0f LP の μs/反復 %.0f 平均行 %.0f | 復元の割合 %.3f 復元の反復 %.0f ほか %.0f | 葉 %.0f (ノードあたり %.3f)'%(S[0],S[5],S[1]/S[2],S[4]/S[2],S[5]/S[4]*1e6,sum(r[3]*r[2] for r in x)/S[2],S[6]/S[2],S[7]/S[6],S[9]/S[8],S[10]+S[11],(S[10]+S[11])/S[1]))
    for lo,hi in((0,500),(500,2000),(2000,1e9)):
        y=[r for r in x if lo<=r[1]<hi]
        if y:
            Z=[sum(c) for c in zip(*y)]; print('   ',lo,hi,len(y),'ノード/秒 %.0f 反復/LP %.0f μs/反復 %.0f LP 以外の秒/ノード %.4f'%(Z[1]/Z[0],Z[4]/Z[2],Z[5]/Z[4]*1e6,(Z[0]-Z[5])/Z[1]))
