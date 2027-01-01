"""深い木の集計。python3 ana_deep.py。手間 = Σ (節の反復 (試しも込み) × 行の重さ)"""
import json, math, sys, statistics as st, collections
sys.argv = ["x", "none"]
def need(c, t): return next((i for i, v in enumerate(c) if v >= t - 1e-9), None)
def eff(r):
    s = 0; o = []
    for v in r["deep"]: s += (v[3] + v[4]) * v[5]; o.append(s)
    return o
g = lambda v: math.exp(st.mean(map(math.log, v)))
R = collections.defaultdict(dict)
for r in map(json.loads, open("gub_tree_deep.jsonl")): R[r["problem"]][r["arm"]] = r
A = ["C", "MIX:d0", "MIX:d3", "MIX:d6", "MIX:d10", "MIX"]; N = ["1 列", "深さ 0", "0〜3", "0〜6", "0〜10", "全深さ"]
print("節の数 (閉じた %)\n| 問題 | " + " | ".join(N) + " |\n" + "|---" * 7 + "|")
for p, d in R.items(): print(f"| {p} | " + " | ".join(f"{d[a]['done']} ({100 * d[a]['curve'][-1]:.1f})" for a in A) + " |")
for k, nm in ((0, "節"), (1, "手間")):
    print(f"\n同じ下界まで (問題ごとに 6 つの形の最後の下界の一番低いもの) の{nm}の比、1 列 = 1\n| 問題 | 下界 % | " + " | ".join(N[1:]) + " |\n" + "|---" * 7 + "|"); G = collections.defaultdict(list)
    for p, d in R.items():
        t = min(d[a]["curve"][-1] for a in A); x = {a: need(d[a]["curve"], t) for a in A}; w = {a: x[a] + 1 if k == 0 else eff(d[a])[x[a]] for a in A}
        for a in A[1:]: G[a].append(w[a] / w["C"])
        print(f"| {p} | {100 * t:.1f} | " + " | ".join(f"{w[a] / w['C']:.2f}" for a in A[1:]) + " |")
    print("| 幾何平均 | | " + " | ".join(f"{g(G[a]):.2f}" for a in A[1:]) + " |"); print("| supportcase42 を除く | | " + " | ".join(f"{g(G[a][1:]):.2f}" for a in A[1:]) + " |")
print("\n同じ全手間 (6 つの形の最後の手間の一番小さいもの) で閉じた %\n| 問題 | " + " | ".join(N) + " |\n" + "|---" * 7 + "|")
for p, d in R.items():
    T = min(eff(d[a])[-1] for a in A); f = lambda r: max([c for c, e in zip(r["curve"], eff(r)) if e <= T] or [0]); print(f"| {p} | " + " | ".join(f"{100 * f(d[a]):.1f}" for a in A) + " |")
print("\n全深さの木の行の重さ\n| 問題 | 深さの最大・中央 | 道の行 中央・最大 | 効いている割合 | 行の重さ 中央・最大 | 節の LP の反復/節 1 列→全種類 | 反復 全部÷外した | 秒 全部÷外した | 伸び 全部÷外した |\n" + "|---" * 9 + "|")
for p, d in R.items():
    r = d["MIX"]; v = r["deep"]; h = [x[2] for x in r["heavy"] if x[2].get("all") and x[2].get("cut")]; s = lambda i: sum(x["all"][i] for x in h) / max(1e-9, sum(x["cut"][i] for x in h)); it = lambda r: st.mean(x[4] for x in r["deep"])
    print(f"| {p} | {max(x[0] for x in v)}・{st.median(x[0] for x in v):.0f} | {st.median(x[1] for x in v):.0f}・{max(x[1] for x in v)} | {100 * sum(x[2] for x in v) / max(1, sum(x[1] for x in v)):.0f}% | {st.median(x[5] for x in v):.2f}・{max(x[5] for x in v):.2f} | {it(d['C']):.1f}→{it(r):.1f} | " + (" | ".join(f"{s(i):.2f}" for i in range(3)) if h else "— | — | —") + f" | ({len(h)})")
print("\n選ばれた種類 (全深さ):"); [print(p, d["MIX"]["use"]) for p, d in R.items()]
print("\n1 節あたり: 解いた LP の数と試しの反復 (1 列 / 全種類)"); [print(p, *(f"{d[a]['lps'] / d[a]['done']:.0f}本・{d[a]['iters'] / d[a]['done']:.0f}回" for a in ("C", "MIX"))) for p, d in R.items()]
print("\n各形の最後の下界に着くまで、全深さの木が要る節・手間の比 (その形 = 1。小さいほど、その形で止めるのが損)\n| 問題 | " + " | ".join(N[:5]) + " |\n" + "|---" * 6 + "|"); G = collections.defaultdict(list)
for p, d in R.items():
    row = []
    for a in A[:5]:
        t = min(d[a]["curve"][-1], d["MIX"]["curve"][-1]); i, j = need(d[a]["curve"], t), need(d["MIX"]["curve"], t); e = ((j + 1) / (i + 1), eff(d["MIX"])[j] / eff(d[a])[i]); row.append(f"{e[0]:.2f} / {e[1]:.2f}"); G[a].append(e)
    print(f"| {p} | " + " | ".join(row) + " |")
print("| 幾何平均 | " + " | ".join(f"{g([e[0] for e in G[a]]):.2f} / {g([e[1] for e in G[a]]):.2f}" for a in A[:5]) + " |")
