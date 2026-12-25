"""ecn ÷ in の比を 23 問全体に直す: python3 ecn23/all23.py <1|4>。前処理が同じ問題 (precount.jsonl) は比 1 と数える。
比は (秒 + 10)、種の幾何平均 → 問題の幾何平均、区間は問題で引き直す bootstrap (1 万回) の 95%。時間切れは 300 秒"""
import json,math,os,random,sys
D=os.path.dirname(os.path.abspath(__file__)); th=sys.argv[1]
R={(r['tag'],r['problem'],r['seed']):r for r in map(json.loads,open(f'{D}/../res_ecn_t{th}.jsonl'))}
ok=lambda r:r['result'].get('status') in('optimal','infeasible')
sec=lambda r:min(r['result']['time'],r['tl']) if ok(r) else r['tl']
d={}; n=[0,0]
for (t,p,s),a in R.items():
    b=R.get(('ecn'+th,p,s))
    if t=='in'+th and b: d.setdefault(p,[]).append(math.log((sec(b)+10)/(sec(a)+10))); n[0]+=ok(a); n[1]+=ok(b)
q={p:sum(v)/len(v) for p,v in d.items()}
def line(n_,v):
    g=lambda x:math.exp(sum(x)/len(x)); rg=random.Random(0); b=sorted(g(rg.choices(v,k=len(v))) for _ in range(10000))
    print(f'{n_}: {len(v)} 問 {g(v):.3f} [{b[250]:.3f}, {b[9750]:.3f}]')
for p in sorted(q): print(p,len(d[p]),'種',f'{math.exp(q[p]):.3f}','種ごと',' '.join(f'{math.exp(x):.2f}' for x in d[p]))
print('解けた走り in/ecn',n)
line('違う問題だけ',list(q.values())); line('23 問全体 (同じ問題 = 1)',list(q.values())+[0.0]*(23-len(q)))
