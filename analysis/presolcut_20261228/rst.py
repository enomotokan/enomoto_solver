"""根の再スタートの確かめ: python rst.py <版> <作業場所> <問題> <種> <REORDER> [秒 60] [スレッド 1] → JSON 1 行。環境変数 EXTRA も効く
元の目的のまま解き、再スタートで渡す問題 (r_k、書き出し ENOMOTO_MIP_DEBUG_DUMP_RESTART) と、その前処理・対称性の行の後の問題 (q_k、_RESTART_PRE) のそれぞれに、
目的が最適値以下の点が残っているかを HiGHS で見る。再スタートの時に打ち切り (暫定値) が最適値に届いていれば、最適解を除くのは正しい絞り込みなので見ない (tight)。
それより悪かった再スタートの後で最適値の解が見つかった走は、渡した問題に最適解があった証拠なので HiGHS を使わず found とする。
最後の答え (下界が最適値を越えていないか、optimal の値) も見る"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
import highspy, numpy as np
sys.argv += ["60", "1"][len(sys.argv) - 6:] if len(sys.argv) < 8 else []
M = Path(__file__).resolve().parents[2]; ver, W, p, seed, reo, tl, th = sys.argv[1], Path(sys.argv[2]), *sys.argv[3:8]
BTL = float(os.environ.get("BTL", "30")); S = json.load(open(W / "sol" / f"{p}.json")); sg = S["sense"]; opt = sg * S["obj"]; tol = 1e-6 * max(1, abs(opt))
r = dict(p=p, seed=int(seed), reo=reo, th=int(th), extra=os.environ.get("EXTRA", ""), opt=S["obj"], k=[])


def holds(f, hint, prev=None):
    """(残っているか, 見つけた点)。hint は同じ列番号の点 (整数列を固定して先に試す)"""
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0)
    if h.readModel(str(f)) == highspy.HighsStatus.kError: return "readerr", None
    lp = h.getLp()
    if hint is not None and prev and lp.num_col_ != len(hint):  # 固定された列が抜かれて番号が詰まる (drop_fixed): 前の問題の自由な列だけに写す
        g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(str(prev)); k = np.array(g.getLp().col_lower_) < np.array(g.getLp().col_upper_)
        hint = hint[k] if len(k) == len(hint) and k.sum() == lp.num_col_ else None
    n = lp.num_col_; ig = np.array([int(v) for v in lp.integrality_]) == 1 if len(lp.integrality_) else np.zeros(n, bool)
    lo, up, c = (np.array(v) for v in (lp.col_lower_, lp.col_upper_, lp.col_cost_)); nz = np.nonzero(c)[0].astype(np.int32)
    good = lambda: h.getInfo().primal_solution_status == 2
    if len(nz): h.addRow(-highspy.kHighsInf, opt + tol - lp.offset_, len(nz), nz, c[nz])
    elif lp.offset_ > opt + tol: return "cut", None
    zero = np.zeros(n)
    if hint is not None and len(hint) == n:
        x = np.round(hint); k = np.nonzero(ig & (lo < up) & (lo <= x) & (x <= up))[0].astype(np.int32)
        h.changeColsBounds(len(k), k, x[k], x[k]); h.changeColsCost(n, np.arange(n, dtype=np.int32), zero); h.setOptionValue("time_limit", BTL); h.run()
        if good(): return "ok", np.array(h.getSolution().col_value)
        h.changeColsBounds(len(k), k, lo[k], up[k]); d = np.where(ig & (lo < up), np.where(x <= lo, 1.0, np.where(x >= up, -1.0, 0.0)), 0.0)
        h.changeColsCost(n, np.arange(n, dtype=np.int32), d); h.clearSolver()
    else: h.changeColsCost(n, np.arange(n, dtype=np.int32), zero)
    h.setOptionValue("mip_max_improving_sols", 1); h.setOptionValue("time_limit", BTL); h.run()
    if good(): return "ok_b", np.array(h.getSolution().col_value)
    return ("cut" if str(h.getModelStatus()).endswith("kInfeasible") else "unknown"), None


def start(f, src):
    """.sol の最適解を前処理の後の列番号に写す (並べ直し・畳み込みの対応は check.py と同じ)"""
    x = np.array([S["x"].get(k, 0.0) for k in ns["names"](src)])
    if os.path.exists(f + ".perm"): x = x[np.loadtxt(f + ".perm", dtype=int, ndmin=1)]
    if os.path.exists(f + ".fold"):
        z = np.loadtxt(f + ".fold", ndmin=2); q = z[:, 0].astype(np.int64)
        if len(z) == len(x): k = q < 4294967295; nq = int(q[k].max()) + 1; x = np.bincount(q[k], z[k, 1] * (x[k] - z[k, 2]) * z[k, 3], minlength=nq) / np.maximum(np.bincount(q[k], minlength=nq), 1)
    return x


ns = {"__file__": __file__}; exec(open(Path(__file__).with_name("check.py")).read().split("with tempfile.TemporaryDirectory")[0], ns)


def main(t):
    src = M / f".miplib_cache/{p}.mps"
    if int(seed): q = f"{t}/{p}.mps"; subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(src), q, seed], check=True); src = q
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS=th, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_DUMP_RESTART=f"{t}/a", ENOMOTO_MIP_DEBUG_DUMP_RESTART_PRE=f"{t}/a", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f"{t}/p.mps")
    if reo != "d": env["ENOMOTO_MIP_REORDER"] = reo
    env.update(x.split("=", 1) for x in r["extra"].split(",") if x)
    try: c = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", tl, "--threads", th], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=4 * float(tl) + 120)
    except subprocess.TimeoutExpired: return "timeout"
    js = [l for l in c.stdout.splitlines() if l.startswith("{")]
    if not js: r["tail"] = c.stderr[-300:]; r["rc"] = c.returncode; return "fail"
    d = json.loads(js[-1]); r.update({k: d.get(k) for k in ("status", "objective", "bound", "dual_bound", "best_bound", "gap", "nodes") if k in d})
    b = next((d[k] for k in ("dual_bound", "bound", "best_bound") if d.get(k) is not None), None); rough = 1e-5 * max(1, abs(opt)); bad = False
    if d.get("status") == "infeasible" or d.get("status") == "optimal" and sg * d["objective"] > opt + 1e-4 * max(1, abs(opt)): bad = True
    if b is not None and np.isfinite(b) and sg * b > opt + rough and d.get("status") != "infeasible": bad = True
    cut = {int(m[1]): (float(m[2]), m[3]) for m in re.finditer(r"restart: dumped the problem to \S+_r(\d+)\.mps \(offset \S+, cutoff (\S+), incumbent (.*?)\)\n", c.stderr)}
    found = d.get("objective") is not None and sg * d["objective"] <= opt + rough; x, res = None, []; f = f"{t}/p.mps"
    prev = f
    for k in sorted(cut):
        z = cut[k][0]; tight = z <= opt + 2 * tol; e = dict(k=k, cutoff=z, inc=cut[k][1], tight=tight); r["k"].append(e)
        if tight: continue
        if found: res.append("found"); continue
        if x is None: x = start(f, src)
        for w in "rq":
            g = f"{t}/a_{w}{k}.mps"
            if not os.path.exists(g): e[w] = "none"; continue
            e[w], y = holds(g, x, prev); prev, x = g, y; res.append(e[w])
    if os.environ.get("KEEP"):  # 書き出しと、列の番号を合わせた .sol の点を KEEP/<問題>_<種>/ に残す (rstout.py で読む)
        import shutil; o = Path(os.environ["KEEP"]) / f"{p}_{seed}"; shutil.rmtree(o, ignore_errors=True); o.mkdir(parents=True)
        for g in Path(t).glob("a_*.mps"): shutil.copy(g, o)
        shutil.copy(f, o); np.savetxt(o / "x.txt", start(f, src), fmt="%.17g"); (o / "log").write_text(c.stderr)
    if bad: return "bad"
    return "cut" if "cut" in res else "unknown" if "unknown" in res else "found" if set(res) == {"found"} else "ok" if res else "norst" if not cut else "tight"


with tempfile.TemporaryDirectory(dir=W) as t: r["res"] = main(t)
print(json.dumps(r, ensure_ascii=False))
