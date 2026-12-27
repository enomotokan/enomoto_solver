"""並べ替え (q1・q2) の表: python3 tab_q.py ログの置き場(q) ログの置き場(×1)。種 1 の ×1 (res_e5・e6) と並べ、秒の比・3 通りの幾何平均・検出の形・渡した回数を出す。
両方時間切れの問題は 3 通りの平均に比 1 として入れず、秒に 10 を足した比 (P58 の標準の数え) では上限の秒のまま入れる。"""
import json,collections,gzip,math,re,sys
R=collections.defaultdict(dict)
for f,q in (('res_e5.jsonl','x1'),('res_e6.jsonl','x1'),('res_q.jsonl',None)):
    for l in open(f):
        d=json.loads(l)
        if d['seed']!=1: continue
        p,_,k=d['problem'].partition('__'); R[p,k or 'x1',d['threads']][d['tag']]=d
def log(p,k,t):
    n=p+('' if k=='x1' else '__'+k); x=gzip.open(f"{sys.argv[2] if k=='x1' else sys.argv[1]}/e_{n}_s1_t{t}.log.gz",'rt',errors='replace').read()
    s=re.findall(r'DWBOUND start: (no blocks|\d+ blocks in \d+ groups, \d+ linking rows, \d+ master)',x); w=re.findall(r'DWBOUND turn \d+: work (\S+) ',x)
    return (s[0] if s else '検出の前に終了'),len(re.findall('DWBOUND: lower bound',x)),sum(map(float,w))
S10=["noswot","neos-911970","rout","qnet1","dcmulti","neos-960392","binkar10_1","h80x6320d","neos-1456979","cvs16r128-89"]
g=lambda v:'-' if v is None else f'{v:.7g}'
for t in (1,4):
    print(f'\n## {t}T'); A=collections.defaultdict(dict); sol=collections.Counter()
    for p in S10+['brazil3','nursesched-medium-hint03']:
        for k in ('x1','q1','q2'):
            v=R.get((p,k,t),{})
            if len(v)<2: continue
            a,b=v['def']['result'],v['e']['result']; sh,n,w=log(p,k,t); r=(b['time']+10)/(a['time']+10); o=[z['status']!='time_limit' for z in (a,b)]
            if a['status']==b['status']=='optimal' and abs(a['objective']-b['objective'])>1e-5*max(1,abs(a['objective'])): print('食い違い',p,k)
            if p in S10: A[k][p]=(r,b['time']/a['time'] if all(o) else None); sol[k,'def']+=o[0]; sol[k,'e']+=o[1]
            f=lambda z,y:f"{z['time']:.1f}秒" if y else f"切れ {g(z['objective'])}/{g(z['bound'])}"
            print(f"{p} {k}: {f(a,o[0])} → {f(b,o[1])} 比 {b['time']/a['time']:.2f} 節点 {a['nodes']}→{b['nodes']} [{sh}; 渡し {n} 手間 {w:.1f}] MB {v['def']['rss_mb']}→{v['e']['rss_mb']}")
    G=lambda x:math.exp(sum(map(math.log,x))/len(x))
    for nm,ex in (('10 問',()),('noswot 抜き',('noswot',)),('noswot・911970 抜き',('noswot','neos-911970'))):
        c={k:G([r for p,(r,_) in A[k].items() if p not in ex]) for k in A}
        print(nm,'(秒+10):',{k:round(x,3) for k,x in c.items()},'3 通り',round(G(list(c.values())),3),'P58 58 問に薄めて',round(math.exp(math.log(G(list(c.values())))*(10-len(ex))/58),4))
    print('解けた',dict(sol))
