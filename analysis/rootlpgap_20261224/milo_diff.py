"""milo の HiGHS の前処理の後の行の形の数を、規則 9 (doubleton equation) の有無で比べる。規則ごとの数も出す。"""
import collections, sys, highspy
from pathlib import Path
P = str(Path(__file__).resolve().parents[2] / ".miplib_cache" / (sys.argv[1] + ".mps"))
def run(off):
    h = highspy.Highs(); log = f"/tmp/claude-0/s/626640800549/scratchpad/h{off}.log"
    for k, v in (("log_to_console", False), ("log_file", log), ("presolve_rule_logging", True), ("log_dev_level", 1), ("presolve_rule_off", off), ("threads", 1)): h.setOptionValue(k, v)
    assert h.readModel(P) == highspy.HighsStatus.kOk; h.presolve(); lp = h.getPresolvedLp(); M = lp.a_matrix_
    col = highspy.MatrixFormat.kColwise == M.format_; R = [[] for _ in range(lp.num_row_)]
    for a in range(lp.num_col_ if col else lp.num_row_):
        for k in range(M.start_[a], M.start_[a + 1]):
            i, j = (M.index_[k], a) if col else (a, M.index_[k]); R[i].append((j, M.value_[k]))
    T = lambda j: "I" if lp.integrality_[j] == highspy.HighsVarType.kInteger else "C" if lp.integrality_[j] == highspy.HighsVarType.kContinuous else "M"
    c = collections.Counter(); ex = {}
    for i, r in enumerate(R):
        l, u = lp.row_lower_[i], lp.row_upper_[i]
        k = ("eq" if l == u else "rng" if l > -1e29 and u < 1e29 else "ineq", len(r), "C%dI%dM%d" % tuple(sum(T(j) == t for j, _ in r) for t in "CIM")); c[k] += 1; ex.setdefault(k, (lp.row_names_[i] if lp.row_names_ else i, l, u, [(lp.col_names_[j] if lp.col_names_ else j, round(a, 6), lp.col_lower_[j], lp.col_upper_[j]) for j, a in r[:7]]))
    return c, ex, log, lp
a, b = run(0), run(512)
for k in sorted(set(a[0]) | set(b[0]), key=lambda k: -abs(a[0][k] - b[0][k]))[:14]: print(k, a[0][k], b[0][k], a[1].get(k) or b[1].get(k))
for q in (a, b): print(q[2]); print("".join(l for l in open(q[2]) if any(s in l for s in ("oubleton", "ominated", "nforcing", "ubstitution", "ggregat", "robing", "numeration", "ingleton", "mplied", "ightened", "orcing")))[:2500])
