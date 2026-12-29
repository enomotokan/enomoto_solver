# wscan.jsonl.gz の集計。実測 = 再スタートしなかった最初の判定から後の全部の手間 (1T は手間の通算 − 判定までの経過、4T は時計の差)。使い方: python3 wsum.py [-v]
import gzip, json, math, re, sys
from collections import defaultdict
from pathlib import Path
from statistics import median
D = Path(__file__).parent; R = [json.loads(l) for l in gzip.open(D / "wscan.jsonl.gz", "rt")]
N240 = set(json.load(open(D.parent / "rel240g_20261228/problems.json"))["all"])
P58 = set(re.findall(r'"([^"]+)"', "")) or {json.loads(l)["p"] for l in open(D / "p58rc.jsonl")}
q = lambda v: "%.2f / %.2f / %.2f" % tuple(sorted(v)[min(len(v) - 1, int(len(v) * f))] for f in (.25, .5, .75))
def rows(t):
    for r in R:
        if r["t"] != t or r["nl"] or r["lim"] is None or r["lim"] >= 1e9: continue
        end = r["tk"] if t == 1 else r["T"]
        if end is None: continue
        i = next((i for i, d in enumerate(r["dec"]) if not d[6]), None)
        if i is None: continue
        _, w, why, s, c, m, _, left, cut, v = r["dec"][i]; e = r["lim"] - left
        yield dict(p=r["p"], f=r["f"], i=i, w=w, why=why, s=s, c=c, m=m, e=e, a=end - e, done=r["st"] in ("Optimal", "Infeasible"), lim=r["lim"], later=len(r["dec"]) > i + 1 or r["k"] > i)
for t in (1, 4):
    L = list(rows(t)); bad = [x for x in L if x["a"] < -0.05]; L = [x for x in L if x["a"] >= -0.05 and x["w"] > 0]
    G = defaultdict(list)
    for x in L: x["a"] = max(x["a"], .01); G[x["p"]].append(x)
    print(f"\n#### {t}T: 見送った走 {len(L)}・{len(G)} 問 (P58 {len(set(G) & P58)}、240 問 {len(set(G) & N240)})、除いた走 (実測が負) {len(bad)}")
    done = {p: [x for x in v if x["done"]] for p, v in G.items()}; to = {p: [x for x in v if not x["done"]] for p, v in G.items()}
    M = {p: median(x["a"] / x["w"] for x in v) for p, v in done.items() if v}
    print(f"解けた {len(M)} 問の 実測 ÷ w (問題ごとの中央値の四分位): {q(M.values())}; w が 2 倍以上高い {sum(v < .5 for v in M.values())}・2 倍以上低い {sum(v > 2 for v in M.values())}")
    big = {p: r for p, r in M.items() if median(x["a"] for x in done[p]) > 2}
    if big: print(f"  うち実測が 2 秒超の {len(big)} 問: {q(big.values())}; 高い {sum(v < .5 for v in big.values())}・低い {sum(v > 2 for v in big.values())}")
    TO = {p: median(x["a"] / x["w"] for x in v) for p, v in to.items() if v and not done[p]}
    if TO: print(f"時間切れだけの {len(TO)} 問の 実測 (下限) ÷ w: {q(TO.values())}; 下限でも w の 2 倍以上 {sum(v > 2 for v in TO.values())} 問")
    for y in sorted({x["why"] for x in L}):
        a = {p: [x["a"] / x["w"] for x in v if x["why"] == y] for p, v in done.items()}; a = {p: median(v) for p, v in a.items() if v}
        b = {p for p, v in to.items() if any(x["why"] == y for x in v) and p not in a}
        if a: print(f"  見込みの出し方「{y}」: 解けた {len(a)} 問 {q(a.values())}、時間切れだけ {len(b)} 問")
    fl = {}
    for p, v in G.items():
        h = [x for x in v if x["s"] > 0]; g = [x for x in h if x["a"] * x["s"] >= x["c"]]
        if g and 2 * len(g) >= len(h): fl[p] = (len(g), len(h), median(x["w"] for x in g), median(x["a"] for x in g), median(x["s"] for x in g), median(x["c"] for x in g), any(not x["done"] for x in g), median(x["i"] for x in g))
    print(f"w を実測に置き換えると見送り → 再スタートに替わる問題 (半分以上の走で): {len(fl)}、うち P58 {len(set(fl) & P58)}")
    for p, z in sorted(fl.items(), key=lambda x: -x[1][3] * x[1][4] / x[1][5]):
        print(f"  {p[:28]:28} {z[0]}/{z[1]} 走  w {z[2]:6.2f}  実測 {z[3]:7.2f}{'≥' if z[6] else ' '}  縮み {z[4]:.4f}  費用 {z[5]:6.2f}  得の見込み÷費用 {z[2] * z[4] / z[5]:.2f} -> {z[3] * z[4] / z[5]:.2f}  根 {z[7]:.0f}")
