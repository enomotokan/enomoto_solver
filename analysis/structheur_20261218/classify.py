"""MPS を読み (highspy)、固定列を外した後の行を MIPLIB 2017 の行の型に分け、構造の目安を JSON 1 行で出す。
python classify.py 問題名 MPS [元|前処理後]"""
import sys, json, math
from collections import Counter, defaultdict
import highspy
name, path, kind = sys.argv[1], sys.argv[2], sys.argv[3]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(path)
lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
INF = highspy.kHighsInf
lo, up, cost = list(lp.col_lower_), list(lp.col_upper_), list(lp.col_cost_)
integ = [False] * n
try:
    for j, t in enumerate(lp.integrality_): integ[j] = (t != highspy.HighsVarType.kContinuous)
except Exception: pass
A = lp.a_matrix_; start, idx, val = list(A.start_), list(A.index_), list(A.value_)
rlo, rup = list(lp.row_lower_), list(lp.row_upper_)
fixed = [lo[j] == up[j] for j in range(n)]
binv = [integ[j] and not fixed[j] and lo[j] >= 0 and up[j] <= 1 for j in range(n)]
rows = [[] for _ in range(m)]; cols = [[] for _ in range(n)]
shift = [0.0] * m
for j in range(n):
    for k in range(start[j], start[j + 1]):
        i, a = idx[k], val[k]
        if a == 0: continue
        if fixed[j]: shift[i] += a * lo[j]; continue
        rows[i].append((j, a)); cols[j].append((i, a))
free_cols = [j for j in range(n) if not fixed[j]]
def isint(x): return abs(x - round(x)) < 1e-9
def rclass(i):
    """MIPLIB 2017 の順 (最初に当たった型)。2 値列は補変数に置き換えてよい (負の係数の 2 値列を 1 − x にして右辺を直す)"""
    r = rows[i]; L = rlo[i] - shift[i] if rlo[i] > -INF else -math.inf; U = rup[i] - shift[i] if rup[i] < INF else math.inf
    if not r: return "empty"
    if L == -math.inf and U == math.inf: return "free"
    if len(r) == 1: return "singleton"
    if len(r) == 2:
        (j1, a1), (j2, a2) = r
        if L == U: return "aggregation"
        if integ[j1] == integ[j2] and binv[j1] == binv[j2] and abs(a1 + a2) < 1e-12: return "precedence"
        if binv[j1] or binv[j2]:
            if not (binv[j1] and binv[j2]): return "variable bound"
    allbin = all(binv[j] for j, _ in r); allint = all(integ[j] for j, _ in r)
    if allbin:
        # ≤ と ≥ の両側を、補変数で係数を全部正にしてから調べる (等式は両側が同じ型のときその型)
        def side(sgn, rhs):
            # sgn * Σ a x ≤ rhs の形
            c = [sgn * a for _, a in r]; b = rhs
            for a in c:
                if a < 0: b -= a  # x を 1 − x̄ に: a x = a − a x̄
            c = [abs(a) for a in c]
            if all(abs(a - 1) < 1e-12 for a in c):
                if abs(b - 1) < 1e-9: return "pack1"
                if b >= 2 - 1e-9 and isint(b): return "invk"
                return "other1"
            if isint(b) and all(isint(a) for a in c):
                mx = max(c)
                if abs(mx - b) < 1e-9 and sum(1 for a in c if a == mx) == 1 and b >= 2: return "binpack"
                return "knap"
            return "other"
        if L == U:
            up_, lo_ = side(1, U), side(-1, -L)
            c = [abs(a) for _, a in r]
            if all(abs(a - 1) < 1e-12 for a in c):
                # 補変数込みで Σ = k
                b = U - sum(a for _, a in r if a < 0)
                return "set partitioning" if abs(b - 1) < 1e-9 else "cardinality"
            return "equation knapsack"
        # 片側 ≥ の行で、補変数込みで Σ y ≥ 1 なら被覆 (≤ の向きに直すと invariant knapsack に見えるので先に見る。
        # 2026-12-18 に直した。直す前の表は被覆を invariant knapsack に数えていたが、どちらも「被覆・分割・詰め」の集まりなので表の数は変わらない)
        if U == math.inf and all(abs(abs(a) - 1) < 1e-12 for _, a in r) and abs(L - sum(a for _, a in r if a < 0) - 1) < 1e-9:
            return "set covering"
        sides = []
        if U < math.inf: sides.append(side(1, U))
        if L > -math.inf: sides.append(side(-1, -L))
        if len(sides) == 1:
            t = sides[0]
            if t == "pack1":
                # ≥ 1 の向き (補変数なし・全部正) なら被覆
                if U == math.inf and all(a > 0 for _, a in r) and abs(L - 1) < 1e-9: return "set covering"
                return "set packing"
            if t == "invk": return "invariant knapsack"
            if t == "binpack": return "bin packing"
            if t == "knap": return "knapsack"
        return "mixed binary"
    if allint:
        return "integer knapsack" if all(a > 0 for _, a in r) or all(a < 0 for _, a in r) else "general linear"
    if any(binv[j] for j, _ in r): return "mixed binary"
    return "general linear"
cls = [rclass(i) for i in range(m)]
live = [i for i in range(m) if cls[i] not in ("empty", "free")]
mm = max(1, len(live)); nn = max(1, len(free_cols))
C = Counter(cls[i] for i in live)
share = {k: round(v / mm, 4) for k, v in C.most_common()}
nb = sum(binv); ni = sum(1 for j in free_cols if integ[j] and not binv[j]); nc = sum(1 for j in free_cols if not integ[j])
# 割り当て: 2 値列のうち、ちょうど 1 本の分割 (=1) 行に入る列の割合。そのうち容量 (knapsack 系) の行にも 1 本だけ入る列の割合 (一般化割り当て)
part = [i for i in live if cls[i] == "set partitioning"]
inpart = Counter(); 
for i in part:
    for j, _ in rows[i]: inpart[j] += 1
assigned = [j for j in range(n) if binv[j] and inpart[j] == 1]
cap_cls = ("knapsack", "invariant knapsack", "bin packing", "mixed binary", "binary general")
incap = Counter()
for i in live:
    if cls[i] in cap_cls:
        for j, _ in rows[i]: incap[j] += 1
gap_cols = [j for j in assigned if incap[j] >= 1]
# 施設配置型: x ≤ y (y は 2 値) の変数の上下限の行で、y 1 本が 2 本以上の x を縛る列
vb_partner = defaultdict(set)
for i in live:
    if cls[i] == "variable bound":
        (j1, a1), (j2, a2) = rows[i]
        y, x = (j1, j2) if binv[j1] and not binv[j2] else ((j2, j1) if binv[j2] and not binv[j1] else (j1, j2))
        vb_partner[y].add(x)
fl_y = [y for y, s in vb_partner.items() if len(s) >= 2]
fl_x = set().union(*[vb_partner[y] for y in fl_y]) if fl_y else set()
# 流れの保存: 等式行の中で、ちょうど 2 本の等式行に +a / -a で入る連続列 (ネットワークの弧)、と 1 本だけ入る列
eqrows = set(i for i in live if (rlo[i] == rup[i]))
arc = 0
for j in free_cols:
    e = [(i, a) for i, a in cols[j] if i in eqrows]
    if len(e) == 2 and e[0][1] * e[1][1] < 0 and abs(abs(e[0][1]) - abs(e[1][1])) < 1e-9: arc += 1
# min-max: 目的の非零の列の数と、その列を含む行の割合
objc = [j for j in free_cols if cost[j] != 0]
objrows = set(i for j in objc for i, _ in cols[j])
# 大 M の離接 (スケジューリング): 連続 (か整数) 2 本と 2 値 1 本の 3 本の行
bigm = 0
for i in live:
    r = rows[i]
    if len(r) == 3:
        b = [x for x in r if binv[x[0]]]; o = [x for x in r if not binv[x[0]]]
        if len(b) == 1 and len(o) == 2 and abs(o[0][1] + o[1][1]) < 1e-9: bigm += 1
# 辺の行 (x_u + x_v ≤ 1): グラフ・クリーク型
edge = sum(1 for i in live if cls[i] == "set packing" and len(rows[i]) == 2)
# 塊: 行と列の 2 部グラフのつながった成分 (全部の行で)
par = list(range(n))
def f(a):
    while par[a] != a: par[a] = par[par[a]]; a = par[a]
    return a
for i in live:
    r = rows[i]
    for k in range(1, len(r)):
        a, b = f(r[0][0]), f(r[k][0])
        if a != b: par[a] = b
comp = Counter(f(j) for j in free_cols if cols[j])
def comps_without(drop):
    par2 = list(range(n))
    def g(a):
        while par2[a] != a: par2[a] = par2[par2[a]]; a = par2[a]
        return a
    for i in live:
        if cls[i] in drop: continue
        r = rows[i]
        for k in range(1, len(r)):
            x, y = g(r[0][0]), g(r[k][0])
            if x != y: par2[x] = y
    c = Counter(g(j) for j in free_cols if cols[j])
    return c
GR = {"setppc": ("set partitioning", "set packing", "set covering", "cardinality", "invariant knapsack"),
      "knap": ("knapsack", "equation knapsack", "bin packing", "integer knapsack"),
      "vb": ("variable bound", "precedence", "aggregation"), "gen": ("mixed binary", "general linear")}
best = None
for gname, gcls in GR.items():
    if not any(cls[i] in gcls for i in live): continue
    c = comps_without(set(gcls))
    sizes = sorted(c.values(), reverse=True)
    # 成分の大きさの均し: 最大の成分の外にある列の割合 (塊が均等なほど大きい)
    outside = 1 - sizes[0] / nn if sizes else 0
    if best is None or outside > best[1]: best = (gname, outside, len(sizes), sizes[:3])
blk = best or ("-", 0.0, 0, [])
big = [s for s in comp.values()]
big.sort(reverse=True)
out = dict(problem=name, kind=kind, n=len(free_cols), m=len(live), nbin=nb, nint=ni, ncont=nc, share=share,
           assign_share=round(len(assigned) / max(1, nb), 4), gap_share=round(len(gap_cols) / max(1, nb), 4),
           fl_y=len(fl_y), fl_x_share=round(len(fl_x) / nn, 4), arc_share=round(arc / nn, 4),
           obj_nnz=len(objc), obj_rows_share=round(len(objrows) / mm, 4), bigm_rows_share=round(bigm / mm, 4),
           edge_rows_share=round(edge / mm, 4), comps=len(comp), comp_sizes=big[:5],
           blk_link=blk[0], blk_out=round(blk[1], 4), blk_n=blk[2], blk_sizes=blk[3])
print(json.dumps(out, ensure_ascii=False))
