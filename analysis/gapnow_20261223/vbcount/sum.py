"""vbcount の集計と机上の見積もり: python3 sum.py [res.jsonl] 。閉じ方 = (根の界 − LP) ÷ (最適 − LP)。
根が 120 秒で終わらない側がある問題は界の比べに入れない (別に数える)。最適が分からない・LP と同じ問題も外す。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parents[1]
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res.jsonl")]
solu = {}
for l in open(A / "coll2017_20261219/raw/miplib2017-v38.solu"):
    w = l.split()
    if len(w) > 2 and w[0] in ("=opt=", "=best="): solu[w[1]] = float(w[2])
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x)) if x else float("nan")
def closed(r, a):
    lp, b, o = r[a]["root_lp_value"], r[a]["root_bound"], solu.get(r["problem"])
    if None in (lp, b, o) or abs(o - lp) <= 1e-6 * max(1, abs(o)): return None
    return max(0., min(1., (b - lp) / (o - lp)))
G = [r for r in R if r["vb"]["added_all"]]
for r in G:
    r["ok"] = all(r[a]["status"] != "time_limit" for a in ("vb", "def")); cv, cd = closed(r, "vb"), closed(r, "def")
    r["d"] = None if not r["ok"] or cv is None or cd is None else cv - cd; r["cd"], r["cv"] = cd, cv
def tick(r, a): return r[a]["vbn"][-1][11] if r[a]["vbn"] else None
def show(name, S):
    g = [r for r in S if r["vb"]["added_all"]]; c = [r for r in g if r["d"] is not None]
    t = [r for r in g if r["ok"]]; q = [r for r in t if tick(r, "vb") and tick(r, "def")]
    up, dn = [r for r in c if r["d"] > .01], [r for r in c if r["d"] < -.01]
    print(f"{name}: 回した {len(S)} 増える {len(g)} (うち比べられる {len(c)}、時間切れあり {len(g)-len(t)}) | 閉じ方の差の平均 {sum(r['d'] for r in c)/len(c):+.4f} | +1pt 超 {len(up)} (和 {sum(r['d'] for r in up):+.2f}) −1pt 超 {len(dn)} (和 {sum(r['d'] for r in dn):+.2f}) | +5pt {sum(r['d']>.05 for r in c)} −5pt {sum(r['d']<-.05 for r in c)} | 根の秒 {gm([(r['vb']['time']+1)/(r['def']['time']+1) for r in t]):.3f} 手間 {gm([tick(r,'vb')/tick(r,'def') for r in q]):.3f}")
if __name__ == "__main__":
    show("全部", R)
    for s in ("p58", "m240", "coll"): show(s, [r for r in R if s in r["sets"]])
    c = sorted([r for r in G if r["d"] is not None], key=lambda r: -r["d"])
    print("大きい差"); 
    for r in c[:25] + c[-25:]: print(f"{r['problem']:28s} 本 {r['vb']['added_all']:7d} 閉じ {r['cd']:.3f}→{r['cv']:.3f} {r['d']:+.3f} 秒 {r['def']['time']:.1f}→{r['vb']['time']:.1f}")
    print("0 本で def も回した:", [(r["problem"], r["vb"]["root_bound"] == r["def"]["root_bound"]) for r in R if "def" in r and not r["vb"]["added_all"]])
