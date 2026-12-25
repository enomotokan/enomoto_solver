"""neos5 4T の `t` あり (B) と抜き (B_rmb5-t) のログを比べる (analysis/vsold_20261225 の切り分けの 種 3・7・8・9 × 2 回)。
python3 neos5_log.py <ログのディレクトリ> 。主スレッド (tid 0) の 1 行ずつの統計を抜き、腕ごとの平均と、(種, 回) の組の比 (幾何平均、組で引き直す 95%) を出す。"""
import gzip, math, random, re, sys
P = {  # 名前: (正規表現, 組み立て)
 "ノード数": (r"node diag: nodes (\d+)", None), "LP の行 (平均)": (r"node LPs \d+ mean rows ([\d.]+)", None), "反復/LP": (r"iters \d+ \(([\d.]+)/LP\)  ?LP secs|mean rows [\d.]+ iters \d+ \(([\d.]+)/LP", None),
 "根の選んだカット": (r"root chosen cuts (\d+)", None), "カットの回 (木)": (r"NODESEP stages: calls (\d+)", None), "足したカット (木)": (r"none chosen \d+, added (\d+)", None),
 "カットの置き場の本数": (r"pool (\d+) cuts", None), "葉の割合 bound": (r"leaves infeasible \d+ bound \d+ \(share ([\d.]+)", None),
 "潜りの底の深さ": (r"mean depth of dive bottoms ([\d.]+)", None), "消した行のうち戻った数/消した数": (r"\| removed (\d+) .*?\| returned (\d+)", lambda g: float(g[1]) / float(g[0])),
 "衝突の長さ": (r"conflicts \d+, added \d+, mean length ([\d.]+)", None), "平均の退化 r": (r"mean dual degeneracy ([\d.]+)", None), "重み w": (r"mean dual degeneracy [\d.]+, weight ([\d.e+-]+)", None),
 "ノードあたり利得 0 の観測": (r"positive gains (\d+) of (\d+) observations", lambda g: 1 - float(g[0]) / float(g[1])), "強分枝の LP": (r"sb LPs (\d+) iters", None)}
def rd(f):
    t = gzip.open(f, "rt").read(); o = {}
    for k, (rx, fn) in P.items():
        m = re.findall(rx, t)
        if not m: o[k] = None; continue
        g = m[-1]; g = g if isinstance(g, tuple) else (g,); o[k] = fn(g) if fn else float(next(x for x in g if x))
    return o
ks = [(s, k) for s in (3, 7, 8, 9) for k in (1, 2)]
R = {a: [rd(f"{sys.argv[1]}/{a}_r{k}_neos5_s{s}_t4_ours.log.gz") for s, k in ks] for a in ("A", "B", "B_rmb5-t")}
def rat(x, y):
    v = [math.log(a / b) for a, b in zip(x, y) if a and b]
    if len(v) < 8: return "-"
    r = random.Random(1); b = sorted(sum(r.choices(v, k=8)) / 8 for _ in range(10000)); return f"{math.exp(sum(v)/8):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9749]):.3f}]"
print("| 統計 | t あり | t 抜き | 抜き / あり |\n|---|---|---|---|")
for k in P:
    c = {a: [x[k] for x in R[a]] for a in R}; av = lambda v: f"{sum(x for x in v if x is not None)/max(1,sum(x is not None for x in v)):.4g}"
    print(f"| {k} | {av(c['B'])} | {av(c['B_rmb5-t'])} | {rat(c['B_rmb5-t'], c['B'])} |")
