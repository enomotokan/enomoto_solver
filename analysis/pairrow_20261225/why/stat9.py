"""種 9〜16 (見ていない種) のまとめ: 片方だけ解けた組の数と符号検定、(秒+10) の幾何平均の比と、種の取り直し (bootstrap) の 95% 区間"""
import json,math,random,sys
from collections import defaultdict
R=defaultdict(dict)
for r in map(json.loads,open('res9.jsonl')):
    R[r['problem'],r['seed']][r['arm']]=r
ok=lambda r:r['status']=='optimal'
key=next(k for k in ('time','seconds','secs','wall','elapsed') if k in r)
sec=lambda r:min(r[key],300) if ok(r) else 300
def p2(a,b):
    n=a+b; k=min(a,b)
    return min(1,2*sum(math.comb(n,i) for i in range(k+1))/2**n) if n else 1
random.seed(1)
def show(name,ps,a,b):
    ks=[k for k in R if k[0] in ps and a in R[k] and b in R[k]]
    x=sum(ok(R[k][b]) and not ok(R[k][a]) for k in ks); y=sum(ok(R[k][a]) and not ok(R[k][b]) for k in ks)
    d=[math.log((sec(R[k][b])+10)/(sec(R[k][a])+10)) for k in ks]
    bs=sorted(sum(random.choices(d,k=len(d)))/len(d) for _ in range(10000))
    print(f'| {name} | {b}/{a} | {len(ks)} | {x} | {y} | {p2(x,y):.2f} | {math.exp(sum(d)/len(d)):.3f} [{math.exp(bs[250]):.3f}, {math.exp(bs[9750]):.3f}] |')
H=['neos-1456979','swath3'];G=['swath2','neos-1396125']
print('| 問題 | 比べ | 組 | 前だけ解けた | 後だけ解けた | p | 比 |\n|---|---|---|---|---|---|---|')
for a,b in (('0','1'),('0','ecn'),('1','ecn')):
    for q in H: show(q,[q],a,b)
    show('害の 2 問',H,a,b)
for q in G: show(q,[q],'0','1')
show('得の 2 問',G,'0','1'); show('4 問',H+G,'0','1')
