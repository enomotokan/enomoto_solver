"""束 B5 の 1 つずつのふるいの集計: python3 removable_b5_screen.py res_b5_screen.jsonl。値は (秒 + 10) の比 (文字 / 既定)、問題ごとの欄は種ごと"""
import json,glob,math,sys
R={}
for f in sys.argv[1:]:
    for l in open(f):
        r=json.loads(l); R[r['problem'],r['seed'],r['tag'][3:]]=r
t=lambda r:(min(r['result']['time'],r['tl']) if r['result']['status']=='optimal' else r['tl'])+10
P=sorted({k[0] for k in R}); S=sorted({k[1] for k in R}); A=sorted({k[2] for k in R}-{'def'})
print('| 文字 | 比 |',' | '.join(P),'| 同じ道筋 | 時間切れ |')
for a in A:
    c=[];al=[];sm=0;tl=0;bad=[]
    for p in P:
        v=[]
        for s in S:
            if (p,s,a) not in R or (p,s,'def') not in R: continue
            x,y=R[p,s,a],R[p,s,'def']; v.append(math.log(t(x)/t(y)))
            sm+=x['result'].get('nodes')==y['result'].get('nodes') and x['result'].get('objective')==y['result'].get('objective'); tl+=x['result']['status']!='optimal'
            if x['result']['status']=='optimal'==y['result']['status'] and abs(x['result']['objective']-y['result']['objective'])>1e-4*max(1,abs(y['result']['objective'])): bad.append((p,s))
        al+=v; c.append('/'.join(f'{math.exp(q):.2f}' for q in v))
    if al: print(f'| {a} | {math.exp(sum(al)/len(al)):.3f} |',' | '.join(c),f'| {sm}/{len(al)} | {tl} |',bad or '')
