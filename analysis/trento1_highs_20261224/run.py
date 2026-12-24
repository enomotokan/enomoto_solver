"""HiGHS (highspy) でログ全文を残して解く: python3 run.py 問題:種 問題:種 ... [TL=300] → res_highs.jsonl・logs/highs_<問題>_s<種>.log
trento1 の負けの原因分け用 (当方の側は別セッション FMjE の analysis/trento1_20261224/)。1T、mip_rel_gap 0、random_seed = 種。
並べた順に 2 本ずつ同時に回す。設定は scripts/run_miplib_benchmark.py の --worker-highs と同じ。"""
import atexit, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); ARGS = sys.argv[1:]; sys.argv[1:] = []
import vbcount as V
CODE = """
import json, sys, time, highspy
h = highspy.Highs()
for k, v in (("log_to_console", False), ("log_file", sys.argv[2]), ("threads", 1), ("time_limit", float(sys.argv[4])), ("random_seed", int(sys.argv[3])), ("mip_rel_gap", 0.0)): h.setOptionValue(k, v)
h.readModel(sys.argv[1]); t = time.perf_counter(); h.run(); t = time.perf_counter() - t; i = h.getInfo()
print("RES " + json.dumps({"status": h.modelStatusToString(h.getModelStatus()), "objective": i.objective_function_value, "bound": i.mip_dual_bound, "nodes": i.mip_node_count, "time": t, "version": h.version()}))
"""
if V.MARK.exists(): sys.exit("ほかの計測中")
V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow trento1 highs\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
TL = os.environ.get("TL", "300"); jobs = [a.split(":") for a in ARGS]
env = dict(os.environ, OPENBLAS_NUM_THREADS="1")
for i in range(0, len(jobs), 2):
    pr = []
    for p, s in jobs[i:i + 2]:
        mps, _ = V.fetch(p); lf = D / "logs" / f"highs_{p}_s{s}.log"; lf.unlink(missing_ok=True)
        pr.append((p, s, subprocess.Popen([sys.executable, "-c", CODE, str(mps), str(lf), s, TL], env=env, stdout=subprocess.PIPE, text=True, cwd="/")))
    for p, s, q in pr:
        so, _ = q.communicate(); r = next((json.loads(l[4:]) for l in so.splitlines() if l.startswith("RES ")), {"status": "crash"})
        row = dict(problem=p, who="highs", seed=int(s), threads=1, tl=float(TL), rc=q.returncode, **r)
        with open(D / "res_highs.jsonl", "a") as f: f.write(json.dumps(row) + "\n")
        print(time.strftime("%H:%M:%S"), row, flush=True)
