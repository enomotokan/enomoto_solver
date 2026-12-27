"""当方と HiGHS を同じ台で直列に並べる: python3 run.py <版の置き場> <問題> <スレッド> <種> <秒> <ours|highs> [札] [環境変数=値 ...]
各行に走り始めからの秒を付けて logs/<札>_<問題>_t<スレッド>_s<種>.log.gz に残し、結果を res.jsonl に足す。済みは飛ばす。losers3_20261226/run.py の写し"""
import gzip, json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; O = D / "res.jsonl"
V, p, th, sd, tl, who, *ex = sys.argv[1:]; tag = ex.pop(0) if ex and "=" not in ex[0] else who
if O.exists() and any((r["tag"], r["problem"], r["threads"], r["seed"]) == (tag, p, int(th), int(sd)) for r in map(json.loads, open(O))): sys.exit()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS=th)
env.update(dict(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=sd) if who == "ours" else dict(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT="random_seed=" + sd))
env.update(e.split("=", 1) for e in ex)
pr = subprocess.Popen([sys.executable, "-u", str(M / "scripts/run_miplib_benchmark.py"), f"--worker-{who}", str(M / f".miplib_cache/{p}.mps"), "--time-limit", tl, "--threads", th],
                      env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
t0 = time.time(); L = []
def rd(f):
    for l in f: L.append((time.time() - t0, l.rstrip("\n")))
T = [threading.Thread(target=rd, args=(f,)) for f in (pr.stdout, pr.stderr)]
[t.start() for t in T]; [t.join() for t in T]; pr.wait(); L.sort(key=lambda x: x[0])
gzip.open(D / "logs" / f"{tag}_{p}_t{th}_s{sd}.log.gz", "wt").write("".join(f"{t:8.2f} {l}\n" for t, l in L))
r = next((json.loads(l) for _, l in reversed(L) if l.startswith("{") and '"status"' in l), {"status": "crash", "rc": pr.returncode})
with open(O, "a") as f: f.write(json.dumps(dict(tag=tag, problem=p, threads=int(th), seed=int(sd), tl=float(tl), who=who, env=ex, result=r)) + "\n")
print(tag, p, th, sd, r.get("status"), r.get("objective"), round(r.get("time") or -1, 1), r.get("nodes"), flush=True)
