"""未決着の組を詰める: python near.py <版> <作業場所> <問題> <種> <REORDER> [秒]。前処理の後の問題で、最適解から外れた整数列と行でつながる列を 1 段ずつ広げて自由にし、
残りの整数列を最適解に固定して、目的が最適値以下の点を探す。元の問題でも、外れた列を前処理の値に固定して最適値以下の点があるかを見る (あれば別の最適解への置き換え)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
import highspy, numpy as np
sys.argv += ["120"] if len(sys.argv) < 7 else []
M = Path(__file__).resolve().parents[2]; ver, W, p, seed, reo, tl = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], float(sys.argv[6])
import importlib.util
src0 = open(Path(__file__).with_name("check.py")).read().split("with tempfile.TemporaryDirectory")[0]; ns = {"__file__": __file__}
exec(src0.replace("def main(t):", "def main(t, dry=False):"), ns)
S = ns["S"]; opt = S["sense"] * S["obj"]; tol = 1e-6 * max(1, abs(opt))


def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", tl); h.setOptionValue("mip_rel_gap", 0.0); h.readModel(str(f))
    return h


def rows_cols(lp):
    import scipy.sparse as sp
    a = lp.a_matrix_; return sp.csc_matrix((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(lp.num_row_, lp.num_col_))


with tempfile.TemporaryDirectory(dir=W) as t:
    src = M / f".miplib_cache/{p}.mps"
    if int(seed): q = f"{t}/{p}.mps"; subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(src), q, seed], check=True); src = q
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; f = f"{t}/pre.mps"
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="2")
    if reo != "d": env["ENOMOTO_MIP_REORDER"] = reo
    env.update(x.split("=", 1) for x in os.environ.get("EXTRA", "").split(",") if x)
    subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", "120", "--threads", "1"], env=env, capture_output=True, cwd="/")
    nm = ns["names"](src); x = np.array([S["x"].get(k, 0.0) for k in nm]); idx = np.arange(len(x))
    if os.path.exists(f + ".perm"): idx = np.loadtxt(f + ".perm", dtype=int); x = x[idx]
    if os.path.exists(f + ".fold"): sys.exit("畳んだ問題は未対応")
    h = load(f); lp = h.getLp(); n = lp.num_col_; ig = np.array([int(v) for v in lp.integrality_]) == 1
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); A = rows_cols(lp); B = (A != 0).astype(np.int32)
    xi = np.round(x); out = ig & ((xi < lo) | (xi > up)); print("外れた整数列", [(nm[idx[j]], x[j], lo[j], up[j]) for j in np.nonzero(out)[0][:10]], out.sum())
    # 元の問題の行のつながりで広げる (前処理の後では、固定された列が行から消えている)
    h0 = load(src); l0 = h0.getLp(); A0 = rows_cols(l0)[:, idx]; B0 = (A0 != 0).astype(np.int32)
    free = out.copy()
    for hop in (1, 2, 3):
        rc = np.asarray(B0 @ free.astype(np.int32)).ravel() > 0
        # 長い行は広がりすぎるので、短い方から
        L = np.diff(B0.tocsr().indptr); rc &= L <= [200, 2000, 10**9][hop - 1]
        free = free | (np.asarray(B0.T @ rc.astype(np.int32)).ravel() > 0)
        k = np.nonzero(ig & ~free & (lo < up))[0].astype(np.int32)
        h.changeColsBounds(len(k), k, xi[k], xi[k]); h.clearSolver(); h.run(); i = h.getInfo()
        print(f"前処理の後: 広げ {hop} 自由な整数列 {(ig & free & (lo < up)).sum()} {str(h.getModelStatus())} 目的 {i.objective_function_value!r} 下界 {i.mip_dual_bound!r} 最適 {opt}", flush=True)
        ok = i.primal_solution_status == 2 and i.objective_function_value <= opt + tol
        # 元の問題で外れた列を前処理の値に固定
        o = np.nonzero(out)[0]; h0 = load(src); k0 = idx[np.nonzero(ig & ~free)[0]].astype(np.int32); v0 = xi[ig & ~free]
        h0.changeColsBounds(len(k0), k0, v0, v0); oo = idx[o].astype(np.int32); h0.changeColsBounds(len(oo), oo, lo[o], up[o]); h0.run(); j = h0.getInfo()
        print(f"  元の問題で外れた列だけ前処理の範囲に: {str(h0.getModelStatus())} 目的 {j.objective_function_value!r} 下界 {j.mip_dual_bound!r}", flush=True)
        if ok: print("残っている"); break
        h.changeColsBounds(len(k), k, lo[k], up[k])
