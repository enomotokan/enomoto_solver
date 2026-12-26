"""切 ÷ 入 を 22 問 (省いた 1T の問題は比 1) と、FVQq が測った swath3 を足した 23 問に直す: python3 all23.py
swath3 は種 1〜4・600 秒で、版が違う (57caf0、4035ff2f7f + 差分)。57caf0 の 1T の秒は HEAD5 の知らせの値、ほかは analysis/losers_20261225/swath3/res*.jsonl"""
import json,math,os,random
D=os.path.dirname(os.path.abspath(__file__)); S=D+'/../../losers_20261225/swath3/'; sec=lambda x:x['time'] if x['status']=='optimal' else 600
lr=lambda a,b:math.log((a+10)/(b+10)); J=lambda f:list(map(json.loads,open(f)))
C={(r['cfg'],r['seed']):sec(r['result']) for r in J(S+'res.jsonl')}; E={(r['tag'],r['seed']):sec(r['result']) for r in J(S+'res_ecn.jsonl')}
SW={'4':{'57caf0':[lr(C['pr0_t4',s],C['def_t4',s]) for s in(1,2,3,4)]},'1':{'57caf0':[lr(a,b) for a,b in zip((258,290,182,114),(555,403,551,600))],'4035ff2f7f':[lr(E['off',s],E['in',s]) for s in(1,2,3,4)]}}
def show(n,v):
    g=lambda v:math.exp(sum(v)/len(v)); rg=random.Random(0); b=sorted(g(rg.choices(v,k=len(v))) for _ in range(10000)); print(f'{n}: {len(v)} 問 {g(v):.3f} [{b[250]:.3f}, {b[9750]:.3f}]')
for t in '41':
    R={(r['problem'],r['seed'],r['tag'][:-1]):r['result'] for r in J(f'{D}/../res_onoff_t{t}.jsonl')}; q={}
    for p,s,a in R:
        if a=='in': q.setdefault(p,[]).append(lr(sec(R[p,s,'off']),sec(R[p,s,'in'])))
    v=[sum(z)/len(z) for z in q.values()]; v+=[0.0]*(22-len(v)); show(f'{t}T swath3 抜き',v)
    for n,e in SW[t].items(): print(f'  swath3 だけ ({n}): {math.exp(sum(e)/4):.3f} 種ごと',*(f'{math.exp(z):.2f}' for z in e)); show(f'{t}T swath3 ({n}) も',v+[sum(e)/4])
