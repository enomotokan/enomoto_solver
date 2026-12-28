"""「1 つだけ選ぶ」組で切り替わる写し (x_j = Σ_k v_{k,j}、z_k = 0 なら v_{k,j} = 0) の構造を、行の形だけで数える (名前・並びは見ない): python3 copies.py <mps>... → 1 問 1 行の JSON
- 組: 係数が全部同じ・右辺が 1 つ分の等式で列が全部 0-1 (`eq`)、同じく ≤ (`le`、どれも 0 の場合が 1 つ増える)、0-1 列 1 本 (z と 1−z、`one`)
- 消える写し: 行 (v, z) の 2 列だけ (か 1−z の形) と列の境界から、z_k = 0 で v = 0 に決まる連続列。0-1 列 1 本では反対側 (z = 1 で v = 0) も見る
- 写しの束: 等式の行で、組のどの列にもちょうど 1 本ずつ写しがあり、係数が同じで、残りに連続列がある (残りが式 x_j)。残りが定数だけの行は数えない
- 斜めの向きに意味があるのは束が 2 つ以上の組だけ (1 つなら列の境界で足りる): `multi`"""
import json, sys, highspy
from collections import defaultdict
INF = 1e19
def scan(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("large_matrix_value", 1e25); assert h.readModel(f) != highspy.HighsStatus.kError, "読めない"; lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; A = lp.a_matrix_; cl, cu, rl, ru = map(list, (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_)); it = [t != highspy.HighsVarType.kContinuous for t in lp.integrality_] or [False] * n
    R = [[] for _ in range(m)]; st, ix, va = map(list, (A.start_, A.index_, A.value_)); cw = A.format_ == highspy.MatrixFormat.kColwise
    for i in range(n if cw else m):
        for p in range(st[i], st[i + 1]): (R[ix[p]].append((i, va[p])) if cw else R[i].append((ix[p], va[p])))
    B = [it[j] and cl[j] == 0 and cu[j] == 1 for j in range(n)]; lo, up = {}, {}  # (v, z, z の値) → v の下限・上限
    for i, r in enumerate(R):
        if len(r) != 2: continue
        for (v, a), (z, b) in (r, r[::-1]):
            if it[v] or not B[z]: continue
            for zv in (0, 1):
                l, u = (rl[i] - b * zv) / a if rl[i] > -INF else None, (ru[i] - b * zv) / a if ru[i] < INF else None
                if a < 0: l, u = u, l
                k = (v, z, zv)
                if l is not None: lo[k] = max(lo.get(k, -INF), l)
                if u is not None: up[k] = min(up.get(k, INF), u)
    off = defaultdict(set)  # v → {(z, 値)}: z がその値なら v = 0
    for v, z, zv in set(lo) | set(up):
        if abs(max(lo.get((v, z, zv), -INF), cl[v])) <= 1e-9 and abs(min(up.get((v, z, zv), INF), cu[v])) <= 1e-9: off[v].add((z, zv))
    G = []; has = defaultdict(list)
    for i, r in enumerate(R):
        if 2 <= len(r) <= 1000 and all(B[j] for j, _ in r) and len({a for _, a in r}) == 1 and r[0][1] > 0 and ru[i] == r[0][1] and (rl[i] == ru[i] or rl[i] <= 0): G.append(("eq" if rl[i] == ru[i] else "le", [j for j, _ in r])); [has[j].append(len(G) - 1) for j, _ in r]
    bun = defaultdict(int); one = defaultdict(int)
    for i, r in enumerate(R):
        if rl[i] != ru[i]: continue
        c = [(v, a) for v, a in r if not it[v] and v in off]
        if len(c) < 2: continue
        by = defaultdict(lambda: defaultdict(list)); o = defaultdict(lambda: defaultdict(list))
        for v, a in c:
            for z, zv in off[v]:
                o[z, a][zv].append(v)
                if zv == 0: [by[g, a][z].append(v) for g in has[z]]
        rest = lambda used: any(not it[v] and v not in used for v, _ in r)
        for (g, a), d in by.items():
            if len(d) == len(G[g][1]) and all(len(x) == 1 for x in d.values()) and rest({x[0] for x in d.values()}): bun[g] += 1
        for (z, a), d in o.items():
            if len(d) == 2 and all(len(x) == 1 for x in d.values()) and rest({x[0] for x in d.values()}): one[z] += 1
    q = {"p": f.split("/")[-1].split(".")[0], "n": n, "m": m, "cont": n - sum(it), "off_cols": len(off), "groups": len(G)}
    for t in ("eq", "le"): b = [c for g, c in bun.items() if G[g][0] == t]; q[t] = len(b); q[t + "_multi"] = sum(c > 1 for c in b); q[t + "_max"] = max(b, default=0)
    q["one"] = len(one); q["one_multi"] = sum(c > 1 for c in one.values()); q["one_max"] = max(one.values(), default=0); return q
if __name__ == "__main__":
    for f in sys.argv[1:]: print(json.dumps(scan(f)), flush=True)
