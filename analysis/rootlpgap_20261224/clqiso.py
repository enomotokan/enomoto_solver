"""HiGHS の前処理の後の行のうちクリークの行 (0-1 列だけ、文字の和 <= 1 の形) だけを当方の LP に足して値を見る。
さらに、その行の組が当方の LP の行 (クリークの形) の辺だけで説明できるか (known) を数える。python3 clqiso.py 問題"""
import json, os, sys, highspy
T = "/tmp/claude-0/s/626640800549/scratchpad"; p = sys.argv[1]; F = f"{T}/i3_{p}.mps" if os.path.exists(f"{T}/i3_{p}.mps") and os.path.getsize(f"{T}/i3_{p}.mps") else f"{T}/i2_{p}.mps"
INT = highspy.HighsVarType.kInteger
def new():
    h = highspy.Highs(); [h.setOptionValue(k, v) for k, v in (("output_flag", False), ("threads", 1), ("time_limit", 150.0))]; assert h.readModel(F) != highspy.HighsStatus.kError; return h
def cliques(lp):
    """行ごとの (名前, 文字の集合)。文字は (列名, 1 か 0)"""
    A = lp.a_matrix_; cw = A.format_ == highspy.MatrixFormat.kColwise; R = [[] for _ in range(lp.num_row_)]; s, ix, v = list(A.start_), list(A.index_), list(A.value_); N = list(lp.col_names_)
    for a in range(len(s) - 1):
        for k in range(s[a], s[a + 1]): R[ix[k] if cw else a].append((a if cw else ix[k], v[k]))
    lo, up = list(lp.col_lower_), list(lp.col_upper_); B = [t == INT and lo[j] >= 0 and up[j] <= 1 for j, t in enumerate(lp.integrality_)]; out = []
    for nm, r, a, b in zip(lp.row_names_, R, lp.row_lower_, lp.row_upper_):
        if len(r) < 2 or not all(B[j] for j, _ in r): continue
        for sg, rhs in ((1, b), (-1, -a)):
            if abs(rhs) > 1e20: continue
            m = abs(r[0][1])
            if any(abs(abs(c) - m) > 1e-9 * m for _, c in r): continue
            neg = sum(1 for _, c in r if sg * c < 0)
            if abs(rhs / m - (1 - neg)) < 1e-9: out.append((nm, frozenset((N[j], sg * c > 0) for j, c in r)))
    return out
h = new(); l0 = h.getLp(); C = {c: j for j, c in enumerate(l0.col_names_)}; Q0 = cliques(l0); at = {}
for i, (_, s) in enumerate(Q0):
    for t in s: at.setdefault(t, set()).add(i)
g = new(); g.presolve(); Q1 = cliques(g.getPresolvedLp())
add = [s for _, s in Q1 if all(t[0] in C for t in s) and not set.intersection(*[at.get(t, set()) for t in s])]
kn = ed = miss = 0; full = []
for s in add:
    L = list(s); bad = 0
    for i in range(len(L)):
        nb = set().union(*[Q0[q][1] for q in at.get(L[i], ())]) if L[i] in at else set()
        for u in L[i + 1:]: ed += 1; bad += u not in nb
    miss += bad
    if not bad: kn += 1; full.append(s)
def solve(S):
    h = new(); n = h.getNumCol(); h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    for s in S: L = list(s); h.addRow(-highspy.kHighsInf, 1.0 - sum(1 for t in L if not t[1]), len(L), [C[t[0]] for t in L], [1.0 if t[1] else -1.0 for t in L])
    h.run(); return round(h.getInfo().objective_function_value, 6) if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else h.modelStatusToString(h.getModelStatus())
print(json.dumps({"problem": p, "clq_ours": len(Q0), "clq_highs": len(Q1), "新しいクリーク": len(add), "辺が全部当方の行にある": kn, "辺": ed, "当方の行にない辺": miss, "base": solve([]), "新しいクリークを足す": solve(add), "辺が全部あるものだけ": solve(full)}, ensure_ascii=False), flush=True)
