"""satellites2 で列が半分以下になる中身: PYTHONPATH=<highspy> python3 satred.py <問題> [代入の非零の増えの上限] [supp.py の .json]。縮約を 1 種類ずつ手で当て、行・列・非零を COPT の公開ログと比べる (LP の値も)。
流れ = 0-1 だけの等式 Σ入 = Σ出。代入 = 片側が 1 本だけの流れの等式で、その列を反対側の和で消す (x ≤ 1 は、そのネットワークを流れる量が 1 なので自明。下で確かめる)。
平行 = 係数も費用も同じ 0-1 の列を 1 本に。支配 = 目的が同じか良く、行の入り方が全部の行で良い側の列があり、2 本が同時に 1 になれない時に片方を消す (ここでは平行だけ数える)。"""
import collections, sys, time, highspy, numpy as np
from pathlib import Path
W = Path(__file__).resolve().parents[3]; p = sys.argv[1]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(W / ".miplib_cache" / f"{p}.mps")); lp = h.getLp(); A = lp.a_matrix_; n, m = lp.num_col_, lp.num_row_
st, ix, va = A.start_, A.index_, A.value_; st, ix, va = list(st), list(ix), list(va); sg = -1 if lp.sense_ == highspy.ObjSense.kMaximize else 1
C = [{ix[k]: va[k] for k in range(st[j], st[j + 1])} for j in range(n)]; R = [dict() for _ in range(m)]
for j in range(n):
    for i, a in C[j].items(): R[i][j] = a
c = [sg * v for v in lp.col_cost_]; lo, up = list(lp.col_lower_), list(lp.col_upper_); rl, ru = list(lp.row_lower_), list(lp.row_upper_); I = [int(t) == 1 for t in lp.integrality_]; B = [I[j] and lo[j] == 0 and up[j] == 1 for j in range(n)]
al, ar = [True] * n, [True] * m; off = 0.0
def size(t): print(f"{t:<34} 行 {sum(ar)} 列 {sum(al)} (0-1 {sum(al[j] and B[j] for j in range(n))}) 非零 {sum(len(C[j]) for j in range(n) if al[j])}", flush=True)
def delc(j):
    for i in C[j]: del R[i][j]
    C[j] = {}; al[j] = False
def delr(i):
    for j in R[i]: del C[j][i]
    R[i] = {}; ar[i] = False
def fix0(j): delc(j)
flow = [i for i in range(m) if rl[i] == ru[i] == 0 and all(B[j] and abs(a) == 1 for j, a in R[i].items())]
src = [i for i in range(m) if rl[i] == ru[i] == 1 and all(B[j] and a == 1 for j, a in R[i].items())]
size("元"); print("流れの等式", len(flow), "Σ = 1 の等式", len(src))
def basic():
    k = collections.Counter(); ch = True
    while ch:
        ch = False
        for i in range(m):
            if not ar[i]: continue
            if not R[i]: ar[i] = False; k["空の行"] += 1; ch = True; continue
            L = sum(a * (lo[j] if a > 0 else up[j]) for j, a in R[i].items()); U = sum(a * (up[j] if a > 0 else lo[j]) for j, a in R[i].items())
            if L >= rl[i] - 1e-9 and U <= ru[i] + 1e-9: delr(i); k["余る行"] += 1; ch = True; continue
            if abs(U - rl[i]) < 1e-9 or abs(L - ru[i]) < 1e-9:
                f = abs(L - ru[i]) < 1e-9; J = list(R[i].items())
                if all((lo[j] if (a > 0) == f else up[j]) == 0 for j, a in J):
                    for j, _ in J: fix0(j)
                    delr(i); k["押し付けの行で 0"] += len(J); ch = True
        for j in range(n):
            if not al[j]: continue
            dn = all((a > 0 and rl[i] <= -1e29) or (a < 0 and ru[i] >= 1e29) for i, a in C[j].items())
            if dn and c[j] >= 0 and lo[j] == 0: fix0(j); k["双対の固定で 0"] += 1; ch = True
    return dict(k)
def lpval():
    J = [j for j in range(n) if al[j]]; id = {j: k for k, j in enumerate(J)}; Q = [i for i in range(m) if ar[i]]; g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("time_limit", 40.0)
    g.addVars(len(J), np.array([lo[j] for j in J], float), np.array([up[j] for j in J], float)); g.changeColsCost(len(J), np.arange(len(J), dtype=np.int32), np.array([c[j] for j in J], float))
    s = [0]; a, b = [], []
    for i in Q: a += [id[j] for j in R[i]]; b += list(R[i].values()); s.append(len(a))
    g.addRows(len(Q), np.array([rl[i] for i in Q], float), np.array([ru[i] for i in Q], float), len(a), np.array(s[:-1], dtype=np.int32), np.array(a, dtype=np.int32), np.array(b, float)); g.run()
    return g.getObjectiveValue() * sg if g.getModelStatus() == highspy.HighsModelStatus.kOptimal else None
print(basic()); size("固定・余る行")
if len(sys.argv) > 3:
    import json
    for j in json.load(open(sys.argv[3])):
        if al[j]: fix0(j)
    size("LP で必ず 0 の列を固定"); print(basic()); size("固定・余る行")
def par():
    k = 0; D = {}
    for j in range(n):
        if not al[j] or not B[j]: continue
        q = (c[j], tuple(sorted(C[j].items())))
        if q in D: delc(j); k += 1
        else: D[q] = j
    return k
def agg(lim):
    k = 0; F = [i for i in flow if ar[i]]
    for i in F:
        if not ar[i] or not R[i]: continue
        P = [j for j, a in R[i].items() if a > 0]; N = [j for j, a in R[i].items() if a < 0]
        s = P if len(P) == 1 else N if len(N) == 1 else None
        if s is None or not (P and N): continue
        x = s[0]; Y = N if s is P else P; others = [(q, a) for q, a in C[x].items() if q != i]
        if len(others) * len(Y) - len(others) - len(Y) - 1 > lim: continue
        for y in Y:
            c[y] += c[x]
            for q, a in others:
                v = R[q].get(y, 0) + a
                if abs(v) < 1e-12: R[q].pop(y, None); C[y].pop(q, None)
                else: R[q][y] = v; C[y][q] = v
        delr(i); delc(x); k += 1
    return k
for r in range(12):
    a = agg(int(sys.argv[2]) if len(sys.argv) > 2 else 3); q = par(); b = basic(); size(f"周 {r}: 代入 {a} 平行 {q}"); print("   ", b)
    if a + q + len(b) == 0: break
print("LP", lpval())
