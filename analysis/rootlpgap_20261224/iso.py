"""当方の前処理の後の LP (d3、なければ d2) に、その問題を HiGHS で前処理した結果の一部だけを足して値を見る (どの種の締めが差を作るか)。
vub = 元が 2 項 (0-1 列と 0-1 でない列) の行で、0-1 列の項が増えたもの、lift = そのほかの項が増えた行、coef = 項は同じで係数・右辺が変わった行、
new = 当方にない名前の行、bnd = 列の境界。足す行の列が全部当方にある行だけ使う。python3 iso.py 問題"""
import json, os, subprocess, sys, highspy
from pathlib import Path
M = Path(__file__).resolve().parents[2]; WT = "/home/user/es_g5b"; T = Path("/tmp/claude-0/s/626640800549/scratchpad"); p = sys.argv[1]
f3, f2 = T / f"i3_{p}.mps", T / f"i2_{p}.mps"
if not (f2.exists() or f3.exists()):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{WT}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(f2), ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(f3), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
    try: subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", "150", "--threads", "1"], env=e, capture_output=True, timeout=200, cwd="/")
    except subprocess.TimeoutExpired: pass
F = f3 if f3.exists() and f3.stat().st_size else f2
E = highspy.HighsStatus.kError
def new(log=None):
    h = highspy.Highs(); h.setOptionValue("log_to_console", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 150.0)
    if log: Path(log).unlink(missing_ok=True); [h.setOptionValue(k, v) for k, v in (("log_file", log), ("log_dev_level", 1), ("presolve_rule_logging", True))]
    assert h.readModel(str(F)) != E; return h
def rows(lp):
    A = lp.a_matrix_; cw = A.format_ == highspy.MatrixFormat.kColwise; R = [{} for _ in range(lp.num_row_)]; s, ix, v = list(A.start_), list(A.index_), list(A.value_)
    for a in range(len(s) - 1):
        for k in range(s[a], s[a + 1]): R[ix[k] if cw else a][a if cw else ix[k]] = v[k]
    return R
h0 = new(); l0 = h0.getLp(); C0 = {c: j for j, c in enumerate(l0.col_names_)}; R0 = dict(zip(l0.row_names_, rows(l0))); I0 = [x == highspy.HighsVarType.kInteger for x in l0.integrality_]
bin0 = [I0[j] and l0.col_lower_[j] >= 0 and l0.col_upper_[j] <= 1 for j in range(l0.num_col_)]
log = str(T / f"iso_{p}.log"); h1 = new(log); assert h1.presolve() != E; l1 = h1.getPresolvedLp(); N1 = list(l1.col_names_); G = {k: [] for k in ("vub", "lift", "coef", "new")}; lost = 0
lo1, up1, rl, ru = list(l1.col_lower_), list(l1.col_upper_), list(l1.row_lower_), list(l1.row_upper_)
for i, (nm, r) in enumerate(zip(l1.row_names_, rows(l1))):
    if any(N1[j] not in C0 for j in r): lost += 1; continue
    q = {C0[N1[j]]: a for j, a in r.items()}; o = R0.get(nm)
    if o is None: k = "new"
    elif set(q) - set(o): k = "vub" if len(o) == 2 and sum(bin0[j] for j in o) == 1 and all(bin0[j] for j in set(q) - set(o)) else "lift"
    elif q != o: k = "coef"
    else: continue
    G[k].append((q, rl[i], ru[i]))
bd = [(C0[c], lo1[j], up1[j]) for j, c in enumerate(N1) if c in C0 and (lo1[j] > l0.col_lower_[C0[c]] + 1e-9 or up1[j] < l0.col_upper_[C0[c]] - 1e-9)]
def solve(ks):
    h = new(); n = h.getNumCol(); h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    for k in ks:
        if k == "bnd":
            for j, a, b in bd: h.changeColBounds(j, max(a, l0.col_lower_[j]), min(b, l0.col_upper_[j]))
        else:
            for q, a, b in G[k]: h.addRow(a, b, len(q), list(q), list(q.values()))
    h.run(); return round(h.getInfo().objective_function_value, 6) if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else h.modelStatusToString(h.getModelStatus())
def lp1():
    l1.integrality_ = []; g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("time_limit", 150.0); g.passModel(l1); g.run(); return round(g.getInfo().objective_function_value, 6)
r = {"problem": p, "from": F.name[:2], "n": {**{k: len(v) for k, v in G.items()}, "bnd": len(bd), "lost": lost}, "base": solve([]), "highs_on_ours": lp1()}
for k in [k for k in (*G, "bnd") if (G.get(k) if k != "bnd" else bd)]: r[k] = solve([k])
r["all"] = solve([*G, "bnd"]); r["log"] = [l.strip() for l in open(log) if "bound aggregation" in l or "probing eval" in l][:6]
print(json.dumps(r, ensure_ascii=False), flush=True)
