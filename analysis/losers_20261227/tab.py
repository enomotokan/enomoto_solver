# res.jsonl の表: 問題と腕ごとに秒 (ノード)、種 1〜3、(秒+10) の幾何平均
import json,math,sys
R={}
for l in open('res.jsonl'):
    r=json.loads(l);R[r['problem'],r['tag'],r['seed']]=r['result']
def c(x):
    ok=x['status'].lower()=='optimal'
    return ('' if ok else 'TL ')+f"{x['time']:.1f} ({x['nodes']})"
def g(p,t): return math.exp(sum(math.log(R[p,t,s]['time']+10) for s in (1,2,3))/3)
print('| 問題 | 腕 | 種 1 | 種 2 | 種 3 | 幾何平均 |\n|---|---|---|---|---|---|')
for p in ['ex9','neos-911970','dano3_3','csched008','neos-4413714-turia']:
    for t in ['d23','def','highs']: print(f"| {p} | {t} | "+' | '.join(c(R[p,t,s]) for s in (1,2,3))+f" | {g(p,t):.1f} |")
    print(p,'def/d23 %.3f def/highs %.3f'%(g(p,'def')/g(p,'d23'),g(p,'def')/g(p,'highs')),{t:[(R[p,t,s]['objective'],R[p,t,s]['bound']) for s in (1,2,3)] for t in ('d23','def','highs')},[R[p,'def',s]['warn'] for s in (1,2,3)],file=sys.stderr)
