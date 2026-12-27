# ordours.jsonl の表: 前処理の最後の行 × 列、最初の P の 調べた/候補・固定・同値、全部の P の固定・秒の計
import json,re
R={}
for l in open('ordours.jsonl'): r=json.loads(l);R.setdefault(r['p'],{})[r['a']]=r
def f(r):
    q=[re.search(r'engine: (\d+) of (\d+) .*?, (\d+) fixed.*?(\d+) equiv.*\(([\d.]+)s',l) for l in r['L']];q=[x for x in q if x]
    m=[re.search(r'rows \d+ -> (\d+), free columns \d+ -> (\d+)',l) for l in r['L']];m=[x for x in m if x]
    return (f"{m[-1][1]}×{m[-1][2]}" if m else '—')+(f" {q[0][1]}/{q[0][2]} f{sum(int(x[3]) for x in q)} e{sum(int(x[4]) for x in q)} {sum(float(x[5]) for x in q):.1f}s" if q else '')+f" 計{r['sec']:.0f}"
for p in R: print(p,*(f"\n   {a}: {f(R[p][a])}" for a in R[p]))
