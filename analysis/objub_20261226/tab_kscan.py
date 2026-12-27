"""kcno の下調べ (k1sc_1t) の集計。192 問 (240 問から P58 と調整に使った 7 問を除く) とほかを分ける。"""
import json,gzip,re,sys
from pathlib import Path
D=Path(__file__).resolve().parent
LOG=D.parent/'removeC_20261224'/'logs'
A=json.load(open(D.parent/'rel240e_20261218'/'problems.json'))['all']
tune={'csched008','neos-4413714-turia','neos-4532248-waihi','neos-631710','30n20b8','comp07-2idx','physiciansched3-3'}
src=(D/'mkjobs_wide_GGo5.py').read_text()
m=re.search(r'P58\s*=\s*(.*?)(?:\n\n|\n(?=[A-Za-z#]))',src,re.S)
P58=set(re.findall(r"[A-Za-z0-9][\w.+-]*",m[1]))
I192={p for p in A if p not in P58 and p not in tune}
print('192 問の数',len(I192))
G={}
for l in open(D/sys.argv[1]):
    r=json.loads(l); p=r['problem']; tag=r['tag']; s=r['result'].get('status')
    f=LOG/f'{tag}_{p}_s1.log.gz'
    t=gzip.open(f,'rt',errors='replace').read()
    k=dict(sole='OBJUB: column' in t,k='presolving again' in t,o='solving again from the original problem (' in t,
           c=bool(re.search(r'OBJUB c: new solution.*; restart$',t,re.M)))
    unk=not any(k.values()) and s not in('optimal','infeasible') and 'solving the root LP' not in t
    G[p]=(k,s,unk,round(r['wall'],1),(r.get('rss_kb')or 0)//1024)
for name,sel in(('192 問',lambda p:p in I192),('調整に使った',lambda p:p in tune),('ほか',lambda p:p not in I192 and p not in tune)):
    g={p:v for p,v in G.items() if sel(p)}
    print(f'== {name}: 測った {len(g)}')
    for p,v in sorted(g.items()):
        if any(v[0].values()): print('  働きうる',p,''.join(x if v[0][y] else '-' for x,y in(('列','sole'),('k','k'),('c','c'),('o','o'))),*v[1:2],*v[3:])
    print('  不明',[p for p,v in sorted(g.items()) if v[2]])
    print('  落ちた',[(p,v[1]) for p,v in sorted(g.items()) if v[1] not in('optimal','infeasible','time_limit')])
