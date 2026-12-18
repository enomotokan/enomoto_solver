"""施設を全部開いた (y = 1 に固定した) 問題を HiGHS で解き、実行可能解がすぐ出るかを見る (暫定解のない問題での DROP の出発点の下調べ)。
python openall.py 問題名,... [秒]。施設の見つけ方は src/mip/faclns.rs の detect と同じ (元の MPS の行で)。結果は openall.jsonl に足す"""
import sys, json, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
for name in sys.argv[1].split(","):
    mps = rb.fetch(name, WT / ".miplib_cache")
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps))
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    lo, up = list(lp.col_lower_), list(lp.col_upper_)
    integ = [False] * n
    try:
        for j, t in enumerate(lp.integrality_): integ[j] = (t != highspy.HighsVarType.kContinuous)
    except Exception: pass
    A = lp.a_matrix_; st, idx, val = list(A.start_), list(A.index_), list(A.value_)
    rlo, rup = list(lp.row_lower_), list(lp.row_upper_)
    mov = [lo[j] < up[j] for j in range(n)]
    isb = [integ[j] and lo[j] >= 0 and up[j] <= 1 and mov[j] for j in range(n)]
    rows = [[] for _ in range(m)]
    for j in range(n):
        for k in range(st[j], st[j + 1]):
            if val[k] != 0 and mov[j]: rows[idx[k]].append((j, val[k]))
    part = {}
    for i in range(m):
        r = rows[i]
        if len(r) == 2 and rlo[i] != rup[i]:
            (j1, _), (j2, _) = r
            if isb[j1] != isb[j2]:
                y, x = (j1, j2) if isb[j1] else (j2, j1); part.setdefault(y, set()).add(x)
            continue
        if len(r) < 3: continue
        b = [(j, a) for j, a in r if isb[j]]
        if len(b) != 1 or any(integ[j] and not isb[j] for j, _ in r): continue
        y, cy = b[0]; rest = [a for j, a in r if j != y]
        pos = all(a > 0 for a in rest); neg = all(a < 0 for a in rest)
        if (rup[i] < highspy.kHighsInf and ((pos and cy < 0) or (neg and cy > 0))) or (rlo[i] > -highspy.kHighsInf and ((neg and cy < 0) or (pos and cy > 0))):
            part.setdefault(y, set()).update(j for j, _ in r if j != y)
    ys = [y for y, s in part.items() if len(s) >= 2]
    for y in ys: h.changeColBounds(y, 1.0, 1.0)
    h.setOptionValue("time_limit", TL); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 1e-4)
    t0 = time.time(); h.run(); dt = time.time() - t0
    info = h.getInfo()
    rec = {"problem": name, "facilities": len(ys), "status": h.modelStatusToString(h.getModelStatus()), "obj": info.objective_function_value if info.primal_solution_status == 2 else None,
           "time": round(dt, 1), "tl": TL}
    print(json.dumps(rec), flush=True)
    with open(D / "openall.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
