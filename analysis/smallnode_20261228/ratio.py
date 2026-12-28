"""解き終わる秒とノードの、既定に対する比 (幾何平均、種ごとの対)。( ) は対ごとの log の比の平均 ± 2 標準誤差。python3 ratio.py <結果.jsonl>"""
import json,math,sys
D={}
for l in open(sys.argv[1]):
    d=json.loads(l);D[d['p'],d['arm'],d['seed']]=d
P=list(dict.fromkeys(k[0] for k in D));A=[a for a in dict.fromkeys(k[1] for k in D) if a!='def'];S=sorted({k[2] for k in D})
def g(v):
    m=sum(v)/len(v);s=(sum((x-m)**2 for x in v)/(len(v)-1)/len(v))**.5 if len(v)>1 else 0
    return f'{math.exp(m):.3f} ({math.exp(m-2*s):.2f}〜{math.exp(m+2*s):.2f})'
for p in P:
    print(p,'def',[(round(D[p,'def',s]['time'],1),D[p,'def',s]['nodes'],D[p,'def',s]['status'][:3]) for s in S])
    for a in A:
        r=[(D[p,a,s],D[p,'def',s]) for s in S if (p,a,s) in D]
        if not r: continue
        print(' ',a,[(round(x['time'],1),x['nodes'],x['status'][:3]) for x,_ in r],'秒',g([math.log(x['time']/y['time']) for x,y in r]),'ノード',g([math.log(x['nodes']/y['nodes']) for x,y in r]),'勝ち',sum(x['time']<y['time'] for x,y in r))
