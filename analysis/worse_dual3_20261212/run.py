"""worse_dual3 (analysis/worse_dual3_20261212、worse_dual_20261211/run.py の写し): 既定の下界・証明が HiGHS・SCIP より大きく悪い問題 (rel240d) を、今の先端の既定と HiGHS でログ付きで解き直す (HEAD5 の 2026-12-11 の依頼)。

使い方 (リポジトリの根から): python analysis/worse_dual_20261211/run.py <腕 ours|highs|v021> <スレッド数> <秒> <問題,...> [環境変数=値 ...]
結果は analysis/worse_dual_20261211/res.jsonl (RW_OUT で変える) に 1 行ずつ、ログは logs/<問題>_<腕>_t<スレッド>_<印>.log.gz。
印は RW_TAG (既定 def)。当方は種 1 (rel240d と同じ)。HiGHS は既定の設定で、ログを全部残す。
"""
import gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
arm, th, tl, probs = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4].split(",")
extra = dict(a.split("=", 1) for a in sys.argv[5:])
TAG = os.environ.get("RW_TAG", "def")
OUT = D / os.environ.get("RW_OUT", "res.jsonl")
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
HS = r'''
import highspy, json, sys, time
mps, th, tl, logf = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
h = highspy.Highs()
h.setOptionValue("log_file", logf); h.setOptionValue("log_to_console", False); h.setOptionValue("output_flag", True)
h.setOptionValue("threads", th); h.setOptionValue("time_limit", tl); h.setOptionValue("mip_rel_gap", 1e-4)
h.readModel(mps); t0 = time.time(); h.run(); t = time.time() - t0
info = h.getInfo(); st = h.modelStatusToString(h.getModelStatus())
print(json.dumps({"status": st, "objective": info.objective_function_value, "bound": info.mip_dual_bound, "nodes": info.mip_node_count, "time": t}))
'''
for p in probs:
    mps = WT / ".miplib_cache" / f"{p}.mps"
    log = D / "logs" / f"{p}_{arm}_t{th}_{TAG}.log"
    t0 = time.time()
    if arm == "highs":
        env = dict(os.environ); env["OMP_NUM_THREADS"] = th
        pr = subprocess.run([sys.executable, "-c", HS, str(mps), th, str(tl), str(log)], capture_output=True, text=True, env=env, timeout=tl + 900)
        out = pr.stdout; err = pr.stderr
        txt = log.read_text() if log.exists() else ""
        if log.exists(): log.unlink()
    else:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(extra); env["ENOMOTO_MIP_THREADS"] = th; env.setdefault("ENOMOTO_T_MIP_SEED", "1")  # 種は引数の ENOMOTO_T_MIP_SEED=… で変えられる (既定 1)
        env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_MIP_TRACE_INC"] = "1"; env["ENOMOTO_MIP_DEBUG_PRETIME"] = "1"
        with tempfile.TemporaryFile("w+") as ef:
            py = str(WT / ".v021env/bin/python") if arm == "v021" else sys.executable  # v021: PyPI の 0.2.1 (scripts/setup_pypi.sh で作る venv)
            pr = subprocess.run([py, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                                cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 900)
            ef.seek(0); txt = ef.read()
        out = pr.stdout
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    with gzip.open(str(log) + ".gz", "wt") as fo: fo.write(txt)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "arm": arm, "threads": th, "tl": tl, "tag": TAG, "env": extra, "src": SRC, "result": res, "wall": round(time.time() - t0, 1),
                            "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, arm, th, TAG, res.get("status"), res.get("objective"), res.get("bound"), res.get("time"), flush=True)
