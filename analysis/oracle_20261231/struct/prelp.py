"""前処理だけの後の根の LP: PYTHONPATH=<highspy> python3 prelp.py <問題> → prelp.jsonl。元の MPS を HiGHS 1.16.1 の前処理 (MIP) に通し、その LP の値と大きさ、(同じ問題を) 当方の前処理に通した LP の値と大きさ。
当方は ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3 + STOP_PRESOLVED (../../../../es_oracle のビルド)。LP はどちらも HiGHS で解く (90 秒まで)。定数項は MPS の目的の定数で合う。"""
import json, os, subprocess, sys, tempfile, time, highspy, numpy as np
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; WT = W.parent / "es_oracle"; p = sys.argv[1]; f = str(W / ".miplib_cache" / f"{p}.mps")
def H(**k):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    for a, b in k.items(): h.setOptionValue(a, b)
    return h
def val(h):
    n = h.getNumCol(); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.zeros(n, dtype=np.uint8)); h.setOptionValue("time_limit", 90.0); h.run(); return h.getObjectiveValue() if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else None
r = dict(p=p); h = H(); h.readModel(f); r["orig"] = [h.getNumRow(), h.getNumCol(), None]; g = H(time_limit=60.0); g.passModel(h.getModel()); r["orig"][2] = val(h)
t = time.time(); g.presolve(); q = g.getPresolvedLp(); k = H(); k.passModel(q); r["highs"] = [k.getNumRow(), k.getNumCol(), val(k)]; r["ht"] = round(time.time() - t, 1)
with tempfile.TemporaryDirectory() as T:
    o = f"{T}/p.mps"; env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=o, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
    c = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", f, "--time-limit", "100", "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    if os.path.exists(o): k = H(); k.readModel(o); r["ours"] = [k.getNumRow(), k.getNumCol(), val(k)]; r["off"] = next((l[-120:] for l in c.stderr.splitlines() if "stopped after the presolve" in l), None)
    else: r["ours"] = None; r["err"] = c.stderr[-200:]
open(D / "prelp.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(json.dumps(r, ensure_ascii=False), flush=True)
