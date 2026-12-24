"""天井の比べの後付けの確かめ (判定の規則には使わない)。引数は sweep_branch_ceil_ana.py と同じ。
- 1 問抜きの比の幅、ノード数の比 (両方解けた組だけ)、2 倍 / 半分 の比。
- 問題ごとに選ぶ形の天井: ほかの 2 種で一番速い腕を、残りの 1 種で測った def 比 (持ち出しの検証)。
  同じ種で選んで同じ種で測った比も並べる (揺れだけでも必ず 1 を下回る値)。"""
import json, math, sys
from pathlib import Path
name, H, D = sys.argv[1:4]
P = json.load(open(Path(__file__).with_name("sweep_branch_ceil_probs.json")))[name]
R = {}
for f in sys.argv[4:]:
    for l in open(f):
        r = json.loads(l)
        if r["tag"].startswith("ceil_"): R[r["problem"], r["seed"], r["tag"][5:]] = r
S = (1, 2, 3); arms = [H, "def", D]
ok = lambda r: r["result"]["status"] in ("optimal", "infeasible")
def t(p, s, a):
    r = R[p, s, a]; return math.log((min(r["result"]["time"], r["tl"]) if ok(r) else r["tl"]) + 10)
gm = lambda v: math.exp(sum(v) / len(v))
for a in (H, D):
    d = {p: [t(p, s, a) - t(p, s, "def") for s in S] for p in P}
    loo = sorted((gm([x for q in P if q != p for x in d[q]]), p) for p in P)
    n = [math.log((R[p, s, a]["result"]["nodes"] + 100) / (R[p, s, "def"]["result"]["nodes"] + 100)) for p in P for s in S if ok(R[p, s, a]) and ok(R[p, s, "def"])]
    print(f"{a}: 1 問抜き {loo[0][0]:.3f} (抜いた {loo[0][1]}) 〜 {loo[-1][0]:.3f} (抜いた {loo[-1][1]})、ノード数 (+100) の比 {gm(n):.3f} ({len(n)} 組)")
print(f"{D}/{H}: {gm([t(p, s, D) - t(p, s, H) for p in P for s in S]):.3f}")
o, i = [], []
for p in P:
    for s in S:
        b = min(arms, key=lambda a: sum(t(p, q, a) for q in S if q != s))
        o.append(t(p, s, b) - t(p, s, "def"))
        i.append(min(t(p, s, a) for a in arms) - t(p, s, "def"))
print(f"問題ごとに選ぶ: ほかの 2 種で選ぶ {gm(o):.3f}、同じ種で選ぶ {gm(i):.3f}")
