"""前処理の段の時刻を出す: python3 run.py <作業木> <札> <問題> <スレッド> <ours|highs> [環境変数=値 ...]
各行に走り始めからの秒を付けて logs/<札>_<問題>_t<スレッド>.log に残し、結果を res.jsonl に足す。1 走ずつ直列に。300 秒・種 1。
計測中の印 (<git dir>/measuring) は置かないので、ほかの計測と同時に回さない。"""
import json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]
wt, tag, p, th, who, *ex = sys.argv[1:]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_MIP_THREADS=th)
env.update(dict(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1") if who == "ours" else dict(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT="random_seed=1"))
env.update(e.split("=", 1) for e in ex)
pr = subprocess.Popen([sys.executable, "-u", wt + "/scripts/run_miplib_benchmark.py", f"--worker-{who}", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", th],
                      env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
t0 = time.time(); L = []
def rd(f):
    for l in f: L.append((time.time() - t0, l.rstrip("\n")))
T = [threading.Thread(target=rd, args=(f,)) for f in (pr.stdout, pr.stderr)]
[t.start() for t in T]; [t.join() for t in T]; pr.wait()
L.sort(key=lambda x: x[0])
(D / "logs" / f"{tag}_{p}_t{th}.log").write_text("".join(f"{t:8.2f} {l}\n" for t, l in L))
r = next((json.loads(l) for _, l in reversed(L) if l.startswith("{") and '"status"' in l), {"status": "crash", "rc": pr.returncode})
with open(D / "res.jsonl", "a") as f: f.write(json.dumps(dict(tag=tag, problem=p, threads=int(th), who=who, env=ex, result=r)) + "\n")
print(tag, p, th, r.get("status"), r.get("objective"), r.get("time"), flush=True)
