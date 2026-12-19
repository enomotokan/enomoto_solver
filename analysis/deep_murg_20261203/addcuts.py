"""仮説の確かめ: neos-3046615-murg に単一機械スケジューリングの妥当不等式を足して、手元の HiGHS 1.15.1 で解く。
python addcuts.py 秒 形 (形: none / pos / tri / pos,tri / q = 根の LP で Queyranne の不等式を分離して足す、組み合わせ可)
- pos: s_i ≥ r_min + Σ_j p_j z_{j→i} (z_{j→i} = 仕事 j が i より前、= 1 − 順序の行の 0-1 列)
- tri: 3 つ組の推移性 z_{i→j} + z_{j→k} + z_{k→i} ≤ 2
- q: Σ_{j∈S} p_j s_j ≥ r_min(S) p(S) + Σ_{i<j∈S} p_i p_j を、LP 解の開始時刻の昇順の先頭の集合で分離して足す (LP を解き直して繰り返す)"""
import sys, time, itertools
import highspy
TL, form = float(sys.argv[1]), set(sys.argv[2].split(","))
from pathlib import Path
M = str(Path(__file__).resolve().parents[2] / ".miplib_cache/neos-3046615-murg.mps")
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(M)
lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
a = lp.a_matrix_; st, ix, va = list(a.start_), list(a.index_), list(a.value_)
rows = [[] for _ in range(m)]
for j in range(n):
    for k in range(st[j], st[j + 1]):
        rows[ix[k]].append((j, va[k]))
rl = list(lp.row_lower_)
S = list(range(258, 274)); sid = {j: k for k, j in enumerate(S)}; N = len(S)
p = [0.0] * N; z = {}  # z[(j,i)] = (列, 符号): z = 1 − y
for i in range(240, 480):
    r = rows[i]; y = [j for j, v in r if v == 10000.0][0]
    si = [j for j, v in r if j in sid and v == 1.0][0]; sj = [j for j, v in r if j in sid and v == -1.0][0]
    # y = 0: s_i ≥ s_j + c (j が i の前、c = p_j)
    p[sid[sj]] = rl[i]; z[(sid[sj], sid[si])] = y
rel = [lp.col_lower_[j] for j in S]; rmin = min(rel)
def add(idx, vals, lo, up):
    h.addRow(lo, up, len(idx), idx, vals)
nadd = 0
if "pos" in form:
    for i in range(N):
        # s_i − Σ_j p_j (1 − y_ji) ≥ rmin  ⇔  s_i + Σ p_j y ≥ rmin + Σ p_j
        idx = [S[i]] + [z[(j, i)] for j in range(N) if j != i]; vals = [1.0] + [p[j] for j in range(N) if j != i]
        add(idx, vals, rmin + sum(p[j] for j in range(N) if j != i), highspy.kHighsInf); nadd += 1
if "tri" in form:
    for i, j, k in itertools.permutations(range(N), 3):
        if i < j and i < k:
            # z_ij + z_jk + z_ki ≤ 2  ⇔ (1−y)+(1−y)+(1−y) ≤ 2 ⇔ Σ y ≥ 1
            add([z[(i, j)], z[(j, k)], z[(k, i)]], [1.0, 1.0, 1.0], 1.0, highspy.kHighsInf); nadd += 1
if "q" in form:
    # 根の LP (整数性なし) で分離を繰り返す
    hl = highspy.Highs(); hl.setOptionValue("output_flag", False); hl.setOptionValue("threads", 1); hl.readModel(M)
    for c in range(n):
        hl.changeColIntegrality(c, highspy.HighsVarType.kContinuous)
    if "pos" in form or "tri" in form:
        print("q: 先に足した pos・tri は分離の LP に入れない (根の LP の値は q だけのもの)", flush=True)
    for it in range(200):
        hl.run(); x = list(hl.getSolution().col_value); obj = hl.getInfo().objective_function_value
        cand = []
        for r0 in sorted(set(rel)):
            J = sorted([q for q in range(N) if rel[q] >= r0], key=lambda q: x[S[q]] + p[q] / 2)
            tot, pp, pq = 0.0, 0.0, 0.0
            for t, q in enumerate(J):
                pq += p[q]; tot += p[q] * x[S[q]]
                rhs = r0 * pq + (pq * pq - sum(p[u] ** 2 for u in J[:t + 1])) / 2
                if tot < rhs - 1e-6:
                    cand.append(([S[u] for u in J[:t + 1]], [p[u] for u in J[:t + 1]], rhs))
        if not cand:
            break
        for idx, vals, rhs in cand:
            hl.addRow(rhs, highspy.kHighsInf, len(idx), idx, vals); h.addRow(rhs, highspy.kHighsInf, len(idx), idx, vals); nadd += 1
    print(f"q: {it} rounds, LP bound {obj:.3f}", flush=True)
import os
if os.environ.get("WRITE_MPS"):
    h.writeModel(os.environ["WRITE_MPS"]); print("wrote", os.environ["WRITE_MPS"]); sys.exit(0)
h.setOptionValue("time_limit", TL); h.setOptionValue("threads", 1); h.setOptionValue("output_flag", False)
t = time.time(); rs = h.run(); info = h.getInfo()
print(f"run {rs} form {sorted(form)} added {nadd}: status {h.modelStatusToString(h.getModelStatus())} obj {info.objective_function_value} bound {info.mip_dual_bound} nodes {info.mip_node_count} time {time.time()-t:.1f}")
