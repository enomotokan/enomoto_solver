"""前処理の後の LP 緩和の値を、当方・HiGHS・SCIP で比べる (analysis/lpstrong_20261218 の段 1 の 3)。
使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1>:<pyscipopt 6.3.0> python3 analysis/lpstrong_20261218/measure.py 問題 [...]
  → OUT (既定 res.jsonl) に 1 行ずつ (同じ問題は飛ばす)。前処理の後の MPS は pre/ に置く (大きいのでコミットしない)。
値はどれも元の問題の向き (最小化・最大化) の目的値:
- raw: 元の問題の LP (HiGHS、前処理なし)
- ours: 当方の前処理の後の問題 (`ENOMOTO_MIP_DEBUG_PRESOLVED_MPS`、最初の前処理の後・再スタートの前) の LP を HiGHS で (前処理なし) 解いた値
- highs: HiGHS の MIP の前処理 (`presolve()`、既定の規則) の後の LP
- scip: SCIP の根の LP (前処理の後、カット・発見的解法・再スタート・強分枝なし、ノード 1 の根の下界 `getDualboundRoot`)
1 スレッド。各段の時間の上限は TL 秒 (既定 600)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
import highspy  # noqa: E402
TL = float(os.environ.get("TL", "600"))
OUT = D / os.environ.get("OUT", "res.jsonl")
PRE = D / "pre"
PRE.mkdir(exist_ok=True)


def hlp(model_or_path, sense_max):
    """LP 緩和の値 (HiGHS、前処理なし)。`sense_max` なら元の向きの最大化として値を返す"""
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("presolve", "off")
    g.setOptionValue("time_limit", TL)
    if isinstance(model_or_path, (str, Path)):
        g.readModel(str(model_or_path))
    else:
        g.passModel(model_or_path)
    lp = g.getLp(); n = lp.num_col_
    if n:
        g.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    g.run()
    st = g.modelStatusToString(g.getModelStatus())
    v = g.getInfo().objective_function_value
    # 書き出した問題が最小化で、元が最大化なら向きをそろえる
    is_max = g.getLp().sense_ == highspy.ObjSense.kMaximize
    if sense_max and not is_max:
        v = -v
    return v, st


def ours(p, mps, sense_max):
    f = PRE / f"{p}.ours.mps"
    t0 = time.time()
    if not f.exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_DEBUG_PRESOLVED_MPS=str(f), ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
        cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"]
        pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while pr.poll() is None and not f.exists() and time.time() - t0 < TL + 60:
            time.sleep(0.5)
        if pr.poll() is None:
            pr.kill(); pr.wait()
    tpre = time.time() - t0
    if not f.exists():
        return {"ours": None, "ours_st": "no dump", "ours_s": round(tpre, 1)}
    v, st = hlp(f, sense_max)
    return {"ours": v, "ours_st": st, "ours_s": round(tpre, 1)}


def highs(mps, sense_max):
    t0 = time.time()
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", TL)
    h.readModel(str(mps)); h.presolve(); q = h.getPresolvedLp()
    tpre = time.time() - t0
    v, st = hlp(q, sense_max)
    return {"highs": v, "highs_st": st, "highs_s": round(tpre, 1), "highs_rc": [q.num_row_, q.num_col_]}


def scip(mps):
    try:
        import pyscipopt
    except ImportError:
        return {"scip": None, "scip_st": "no pyscipopt"}
    t0 = time.time()
    m = pyscipopt.Model(); m.hideOutput(); m.readProblem(str(mps))
    m.setParam("limits/time", TL); m.setParam("limits/nodes", 1); m.setParam("parallel/maxnthreads", 1)
    m.setSeparating(pyscipopt.SCIP_PARAMSETTING.OFF); m.setHeuristics(pyscipopt.SCIP_PARAMSETTING.OFF)
    # 強分枝は根の下界を動かす (子の結果で根の下界を上げる) ので、強分枝をしない leastinf を最も先にする。伝播は既定のまま
    m.setParam("presolving/maxrestarts", 0); m.setParam("branching/leastinf/priority", 10**8)
    m.optimize()
    st = m.getStatus()
    try:
        v = m.getDualboundRoot()
    except Exception:  # noqa: BLE001
        v = None
    return {"scip": v, "scip_st": st, "scip_s": round(time.time() - t0, 1), "scip_rc": [m.getNConss(transformed=True), m.getNVars(transformed=True)]}


done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
for p in sys.argv[1:]:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(str(mps))
    sense_max = g.getLp().sense_ == highspy.ObjSense.kMaximize
    row = {"problem": p, "max": sense_max}
    v, st = hlp(mps, sense_max); row.update(raw=v, raw_st=st)
    row.update(ours(p, mps, sense_max))
    row.update(highs(mps, sense_max))
    row.update(scip(mps))
    row["at"] = time.strftime("%m-%d %H:%M:%S")
    row["commit"] = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, {k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items() if k in ("raw", "ours", "highs", "scip")}, flush=True)
