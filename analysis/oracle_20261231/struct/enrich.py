"""構造の偏り: python3 enrich.py → enrich.txt。止まり = 最適値を渡しても解けず下界が動かない問題 (README 3・4 節の表)、枝多 = 同じくノードが多い問題、解足 = 最適解があれば解けた問題、P58 = ふだんから解ける問題。
特徴は ../../structheur_20261218/class.jsonl (元・前処理の後)。割合の特徴は「中央値」と「0.1 以上の問題の数」、偏りは止まりと P58 の 2x2 の Fisher の正確検定 (片側)。特徴を多く見るので p < 0.01 でも偶然がありうる。"""
import json, math, statistics
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parents[1]
U = "app1-2 map10 neos-2746589-doon neos-3216931-puriri neos-3555904-turama neos-4300652-rahue neos-5107597-kakapo nexp-150-20-8-5 rd-rplusc-21 satellites2-60-fs neos-5195221-niemur satellites2-40 traininstance2 lotsize neos-3024952-loue neos-1354092 sing44".split()
N = "graphdraw-domain n3div36 50v-10 blp-ic98 leo1 milo-v12-6-r2-40-1 supportcase42 uct-subprob".split()
S = "academictimetablesmall brazil3 ns1644855 peg-solitaire-a3 triptim1 ns1952667 s250r10 gmu-35-50 neos-1171737 radiationm18-12-05 csched007 sp98ar tbfp-network trento1".split()
P = json.load(open(A / "lcggain_20261208" / "p58.json")); P = P if isinstance(P, list) else P.get("p58") or list(P); P = [x if isinstance(x, str) else x["problem"] for x in P]
C = {(r["problem"], r["kind"]): r for r in map(json.loads, open(A / "structheur_20261218" / "class.jsonl"))}
AL = sorted({k[0] for k in C})
def fisher(a, n, b, m):
    K = a + b; T = n + m; return sum(math.comb(n, k) * math.comb(m, K - k) for k in range(a, min(n, K) + 1)) / math.comb(T, K)
F = {}
for c in ("variable bound", "precedence", "aggregation", "set partitioning", "set packing", "set covering", "cardinality", "invariant knapsack", "knapsack", "equation knapsack", "bin packing", "integer knapsack", "mixed binary", "general linear"): F["行: " + c] = (lambda r, c=c: r["share"].get(c, 0) >= 0.1)
F |= {"割り当て列 >= 0.5": lambda r: r["assign_share"] >= .5, "GAP 列 >= 0.5": lambda r: r["gap_share"] >= .5, "施設配置の x >= 0.1": lambda r: r["fl_x_share"] >= .1, "弧の列 >= 0.1": lambda r: r["arc_share"] >= .1, "大 M の離接の行 >= 0.1": lambda r: r["bigm_rows_share"] >= .1,
      "2 列の詰めの行 >= 0.1": lambda r: r["edge_rows_share"] >= .1, "目的が 1 列だけ": lambda r: r["obj_nnz"] == 1, "目的の列が 5% 以下": lambda r: r["obj_nnz"] <= .05 * r["n"], "連続列 >= 20%": lambda r: r["ncont"] >= .2 * r["n"], "一般整数列あり": lambda r: r["nint"] > 0, "成分 2 つ以上": lambda r: r["comps"] > 1,
      "VB か大 M (vb+mixed) >= 0.5": lambda r: sum(r["share"].get(k, 0) for k in ("variable bound", "mixed binary", "precedence")) >= .5}
F |= {"0-1 だけ (連続・一般整数なし)": lambda r: r["ncont"] == 0 and r["nint"] == 0, "目的の列が 5% 以下かつ連続 >= 20%": lambda r: r["obj_nnz"] <= .05 * r["n"] and r["ncont"] >= .2 * r["n"]}
for kind in ("orig", "pre"):
    print(f"\n### {'元の問題' if kind == 'orig' else '前処理の後 (12-18 の版)'}\n| 特徴 | 止まり | 枝多 | 解足 | P58 | 全問 | p (止まり対 P58) |\n|---|---|---|---|---|---|---|")
    G = [[p for p in g if "m" in C.get((p, kind), {})] for g in (U, N, S, P, AL)]; rows = []
    for f, fn in F.items():
        c = [sum(fn(C[p, kind]) for p in g) for g in G]; rows.append((fisher(c[0], len(G[0]), c[3], len(G[3])), f, c))
    for p, f, c in sorted(rows): print(f"| {f} | " + " | ".join(f"{a}/{len(g)}" for a, g in zip(c, G)) + f" | {p:.3f} |")
