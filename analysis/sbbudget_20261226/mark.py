"""途中で測れる印 (def の腕の sbq_*) と sbh/def の損得の順位相関。p は並べ替え検定。python3 mark.py"""
import io, contextlib, random, math
with contextlib.redirect_stdout(io.StringIO()): from ana import *
OPT = {"csched008": 173, "supportcase33": -345, "tr12-30": 130596, "unitcal_7": 19635558.2, "neos-1456979": 176, "swath3": 397.7613}  # MIPLIB の最適値 (この計測で解けたものは同じ値)
def y(p, s):  # 損得: 解けた組は ln((sbh+10)/(def+10))、両方時間切れなら ln(残りの下界の差の比)
    a, b = R[p, s, "def"], R[p, s, "sbh"]
    if a["status"] == b["status"] == "time_limit": return math.log((OPT[p] - b["bound"]) / (OPT[p] - a["bound"])), 0
    return math.log((b["time"] + 10) / (a["time"] + 10)), 1
M = {
 "始めから切れの割合": lambda d: d["sbq_start"] / d["sbq_sel"],
 "強分枝した選びの割合": lambda d: d["sbq_node"] / d["sbq_sel"],
 "強分枝÷ノードの反復": lambda d: d["sbq_iter"] / d["sbq_nodeiter"],
 "しきい値の平均": lambda d: d["sbq_thr_e3"] / d["sbq_sel"],
 "1 位と違う割合": lambda d: d["sbq_chg"] / d["sbq_node"],
 "ln 点数の伸び÷反復": lambda d: d["sbq_ln_e6"] / d["sbq_iter"],
 "ln 点数の伸びの平均": lambda d: d["sbq_ln_e6"] / max(1, d["sbq_top"]),
 "節約の割合÷反復": lambda d: d["sbq_frac_e6"] / d["sbq_iter"],
 "切れた子÷反復": lambda d: d["sbq_cut"] / d["sbq_iter"],
 "切れた子÷強分枝した選び": lambda d: d["sbq_cut"] / d["sbq_node"],
}
def rk(v): return [sum(b < a for b in v) + (sum(b == a for b in v) - 1) / 2 for a in v]
def cor(a, b):
    a, b = rk(a), rk(b); m = lambda v: sum(v) / len(v); x, z = m(a), m(b)
    q = math.sqrt(sum((i - x) ** 2 for i in a) * sum((i - z) ** 2 for i in b)); return sum((i - x) * (j - z) for i, j in zip(a, b)) / q if q else 0
def pv(a, b, n=20000):
    r = random.Random(1); c = abs(cor(a, b)); b = b[:]; k = 0
    for _ in range(n): r.shuffle(b); k += abs(cor(a, b)) >= c - 1e-12
    return k / n
DD = {p: [dyn("def", p, s) for s in (1, 2, 3)] for p in P}; Y = {p: [y(p, s) for s in (1, 2, 3)] for p in P}
print("損得 (負が sbh の得、* は両方時間切れで下界の比):"); 
for p in P: print(" ", p, " ".join(f"{v:+.2f}{'' if o else '*'}" for v, o in Y[p]), f"平均 {sum(v for v,_ in Y[p])/3:+.3f}", f"符号がそろう: {len({(v > .03) - (v < -.03) for v, _ in Y[p]}) == 1}")
print("| 印 | 全 13 問の相関 (p) | 種 1/2/3 | 解けた組だけの問題 (p) |\n|---|---|---|---|")
SV = [p for p in P if all(o for _, o in Y[p])]
for k, f in M.items():
    x = {p: sum(f(d) for d in DD[p]) / 3 for p in P}; Yb = {p: sum(v for v, _ in Y[p]) / 3 for p in P}
    a = [x[p] for p in P]; b = [Yb[p] for p in P]; c = [x[p] for p in SV]; e = [Yb[p] for p in SV]
    print(f"| {k} | {cor(a,b):+.2f} ({pv(a,b):.2f}) | {'/'.join(f'{cor([f(DD[p][s]) for p in P],[Y[p][s][0] for p in P]):+.2f}' for s in range(3))} | {cor(c,e):+.2f} ({pv(c,e):.2f}) |")
print("\n| 問題 | " + " | ".join(M) + " |\n|" + "---|" * (len(M) + 1))
for p in P: print(f"| {p} | " + " | ".join(f"{sum(f(d) for d in DD[p])/3:.3g}" for f in M.values()) + " |")
