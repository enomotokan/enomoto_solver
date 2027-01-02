import json
R=[json.loads(l) for l in open('count3.jsonl')]; print('失敗',[(r['p'],r['err'][:80]) for r in R if 'err' in r]); R=[r for r in R if 'err' not in r]; print('誤り',[r['p'] for r in R if r['bad']])
# 最適と合わない終わり
for r in R:
    for a in ('orig','rb'):
        q=r[a]
        if q.get('status')=='optimal' and abs(q['objective']-r['opt'])>2e-4*max(1,abs(r['opt'])): print('最適と違う',r['p'],a,q['objective'],r['opt'])
        if q.get('bound') is not None and (q['bound']-r['opt'])*(1 if r['opt']>=r['lp0'] else -1)>1e-4*max(1,abs(r['opt'])): print('下界が最適を越す',r['p'],a,q['bound'],r['opt'])
T=sorted((r for r in R if None not in r['g']),key=lambda r:r['g'][0]-r['g'][1]); w=[r for r in T if r['g'][1]-r['g'][0]>=5]; l=[r for r in T if r['g'][0]-r['g'][1]>=5]
print('数',len(T),'5 点以上良い',len(w),'5 点以上悪い',len(l))
for r in w+l: print(r['p'],'LP だけ',round(100*(r['lp1']-r['lp0'])/(r['opt']-r['lp0']),1),'根の終わり 元/足す',r['g'],'手間',r['work'],'秒',round(r['orig']['time'],1),round(r['rb']['time'],1))
