"""組の直し + 文字 n の測り直しの表: python3 tab_n.py ログの置き場。res_n.jsonl の既定 (def)・e (1hce)・n (1hcen) を並べる。
P58 で働く 10 問は ×1・q1・q2 の (秒+10) の比の幾何平均とその平均、ほかの問題は種ごとの解・下界。検出の形と渡した回数・手間はログから。"""
import json,collections,gzip,math,re,sys
R=collections.defaultdict(dict)
for l in open('res_n.jsonl'):
    d=json.loads(l); p,_,k=d['problem'].partition('__'); R[p,k or 'x1',d['threads'],d['seed']][d['tag']]=d
def log(tag,p,k,t,s):
    x=gzip.open(f"{sys.argv[1]}/{tag}_{p}{'' if k=='x1' else '__'+k}_s{s}_t{t}.log.gz",'rt',errors='replace').read()
    m=re.findall(r'DWBOUND start: (no blocks|\d+ blocks in \d+ groups, \d+ linking rows)',x); w=re.findall(r'DWBOUND turn \d+: work (\S+) ',x)+re.findall(r'DWBOUND role stopped: work (\S+) ',x)
    return f"[{m[0] if m else '検出の前に終了'}; 手間 {sum(map(float,w)):.1f} 渡し {len(re.findall('DWBOUND: lower bound',x))}]"
S10=["noswot","neos-911970","rout","qnet1","dcmulti","neos-960392","binkar10_1","h80x6320d","neos-1456979","cvs16r128-89"]
g=lambda v:'-' if v is None else f'{v:.7g}'
f=lambda z:f"{z['time']:.1f}秒/{z['nodes']}" if z['status']!='time_limit' else f"切れ {g(z['objective'])}/{g(z['bound'])}"
G=lambda x:math.exp(sum(map(math.log,x))/len(x))
for t in (1,4):
    print(f'\n## {t}T (解けた: 秒/節点、切れ: 解/下界)'); A=collections.defaultdict(dict); sol=collections.Counter()
    for (p,k,tt,s),v in sorted(R.items(),key=lambda z:(z[0][0] not in S10,S10.index(z[0][0]) if z[0][0] in S10 else 0,z[0][0],z[0][3],z[0][1]!='x1',z[0][1])):
        if tt!=t or 'def' not in v or 'n' not in v: continue
        a=v['def']['result']; b=v['n']['result']; r=(b['time']+10)/(a['time']+10)
        ok=[z['result'] for z in v.values() if z['result']['status']=='optimal']
        if ok and max(z['objective'] for z in ok)-min(z['objective'] for z in ok)>1e-5*max(1,abs(ok[0]['objective'])): print('食い違い',p,k)
        if p in S10 and s==1: A[k][p]=r; sol[k,'def']+=a['status']!='time_limit'; sol[k,'n']+=b['status']!='time_limit'
        print(f"{p} {k} 種{s}: 既定 {f(a)}"+(f" e {f(v['e']['result'])}" if 'e' in v else '')+f" n {f(b)} 比 {r:.2f} {log('n',p,k,t,s)} MB {v['def']['rss_mb']}→{v['n']['rss_mb']}")
    for nm,ex in (('10 問',()),('noswot 抜き',('noswot',))):
        c={k:G([r for p,r in A[k].items() if p not in ex]) for k in A}; m=G(list(c.values()))
        print(nm,'(秒+10):',{k:round(x,3) for k,x in c.items()},'平均',round(m,3),'P58 の 58 問に薄めて',round(math.exp(math.log(m)*(10-len(ex))/58),4))
    print('解けた',dict(sol))
