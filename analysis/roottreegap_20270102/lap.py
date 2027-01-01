"""B (4): 1 列の選言 (x_j ≦ f または ≧ f+1) の lift-and-project の閉包の近似。python3 lap.py <問題> <接頭辞> <出力.jsonl> [秒=300]
pool.mps の LP + 打ち切り値の行 に、選言 j ごとの 2 枚の写し (x = y0 + y1、A y_k と境界は λ_k 倍) を並べた拡張の LP を解く。これは選んだ列 J の閉包の共通部分の値そのもの (1 巡)。
J は今の解で分数の列から、中ほどのものを順に足していく。足しても上がらない・分数の列が全部入った・時間切れ で止める。打ち切り値の行があるので、実行不能 = 最適値に届いた。"""
import json, sys, time
import highspy, numpy as np, scipy.sparse as sp
p, pre, out = sys.argv[1:4]; TL = float(sys.argv[4]) if len(sys.argv) > 4 else 300.0; CUT = json.load(open(pre + "_info.json"))["cutoff"]; t0 = time.time(); INF = 1e30
h = highspy.Highs(); h.silent(); h.readModel(pre + "_pool.mps"); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; M = lp.a_matrix_; h.ensureColwise() if hasattr(h, "ensureColwise") else None
M = h.getLp().a_matrix_; A = sp.csc_matrix((np.array(M.value_), np.array(M.index_), np.array(M.start_)), shape=(m, n)) if "olwise" in str(M.format_) else sp.csr_matrix((np.array(M.value_), np.array(M.index_), np.array(M.start_)), shape=(m, n)).tocsc()
c = np.array(lp.col_cost_); off = lp.offset_; l, u = np.array(lp.col_lower_), np.array(lp.col_upper_); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_); I = np.array([str(t).endswith("kInteger") for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
A = sp.vstack([A, sp.csr_matrix(c)]).tocsr(); rl = np.append(rl, -INF); ru = np.append(ru, CUT - off); m += 1
# G x ≦ g の形 (写し用)。境界も行にする (λ 倍のため)。等式の行は両側
e = sp.identity(n, format="csr"); fu, fl, bu, bl = ru < 1e20, rl > -1e20, u < 1e20, l > -1e20
zero_lb = l == 0; bl2 = bl & ~zero_lb # 下の境界 0 は y ≧ 0 のまま列の境界で
G = sp.vstack([A[fu], -A[fl], e[bu], -e[bl2]]).tocsr(); g = np.concatenate([ru[fu], -rl[fl], u[bu], -l[bl2]])
def solve(J):
    k = len(J); N = n + 2 * k * (n + 1); nn = n + 1; bl_ = [[A if False else None]] # 列: x, (y, λ) × 2k
    Y = sp.hstack([G, sp.csr_matrix(-g).T]).tocsr(); rows = []; lo = []; up = []
    top = sp.hstack([A, sp.csr_matrix((m, N - n))]).tocsr(); rows.append(top); lo.append(rl); up.append(ru)
    rows.append(sp.hstack([sp.csr_matrix((2 * k * Y.shape[0], n)), sp.block_diag([Y] * (2 * k), format="csr")]) if k else None); lo.append(np.full(2 * k * Y.shape[0], -INF)); up.append(np.zeros(2 * k * Y.shape[0]))
    if k:
        pair = sp.hstack([e, sp.csr_matrix((n, 1)), e, sp.csr_matrix((n, 1))]); lk = sp.csr_matrix(([1.0, 1.0], ([0, 0], [n, 2 * n + 1])), shape=(1, 2 * nn))
        rows.append(sp.hstack([sp.vstack([-e] * k), sp.block_diag([pair] * k)])); lo.append(np.zeros(k * n)); up.append(np.zeros(k * n))
        rows.append(sp.hstack([sp.csr_matrix((k, n)), sp.block_diag([lk] * k)])); lo.append(np.ones(k)); up.append(np.ones(k))
        r, q, v = [], [], []
        for a, (j, f) in enumerate(J): b = n + 2 * a * nn; r += [2 * a, 2 * a, 2 * a + 1, 2 * a + 1]; q += [b + j, b + n, b + nn + j, b + nn + n]; v += [1.0, -f, -1.0, f + 1.0]
        rows.append(sp.csr_matrix((v, (r, q)), shape=(2 * k, N))); lo.append(np.full(2 * k, -INF)); up.append(np.zeros(2 * k))
    Q = sp.vstack([x for x in rows if x is not None]).tocsc(); yl = np.where(zero_lb, 0.0, -INF); s = highspy.Highs(); s.silent(); L = highspy.HighsLp(); L.num_col_, L.num_row_ = N, Q.shape[0]; L.col_cost_ = np.concatenate([c, np.zeros(N - n)]); L.offset_ = off
    L.col_lower_ = np.concatenate([l] + [np.append(yl, 0.0)] * (2 * k)); L.col_upper_ = np.concatenate([u] + [np.append(np.full(n, INF), 1.0)] * (2 * k)); L.row_lower_, L.row_upper_ = np.concatenate(lo), np.concatenate(up)
    L.a_matrix_.format_ = highspy.MatrixFormat.kColwise; L.a_matrix_.start_, L.a_matrix_.index_, L.a_matrix_.value_ = Q.indptr, Q.indices, Q.data; s.passModel(L); s.setOptionValue("solver", "ipm" if k else "choose"); s.setOptionValue("run_crossover", "off" if k else "on"); s.setOptionValue("threads", 1); s.setOptionValue("time_limit", max(1.0, TL - (time.time() - t0))); s.run()
    return s.modelStatusToString(s.getModelStatus()), s.getInfo().objective_function_value, np.array(s.getSolution().col_value[:n])
J = []; TR = []; st, z, x = solve([]); TR.append([0, z, round(time.time() - t0, 1)]); K = max(2, int(3e4 / (n + m))); stop = st
while st == "Optimal" and time.time() - t0 < TL:
    has = {j for j, _ in J}; fr = np.abs(x - np.round(x)); cand = [j for j in np.argsort(-fr) if I[j] and fr[j] > 1e-5 and j not in has][:K]
    if not cand: stop = "分数の列がもうない"; break
    J += [(j, float(np.floor(x[j]))) for j in cand]; st, z2, x = solve(J); stop = st; TR.append([len(J), z2 if st == "Optimal" else None, round(time.time() - t0, 1)]); print(len(J), st, z2, round(time.time() - t0, 1), flush=True)
    if st == "Optimal": z = z2
    K = int(K * 1.5)
r = dict(problem=p, arm="lap", lb=CUT if st == "Infeasible" else z, stop=stop, nJ=len(J), nfrac0=None, t=round(time.time() - t0, 1), tr=TR); open(out, "a").write(json.dumps(r) + "\n"); print(p, r["lb"], stop, len(J), r["t"])
