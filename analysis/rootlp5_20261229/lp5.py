"""根の LP が重い 5 問の LP を、解き方ごとに 1T・1 本ずつ直列で解く: python3 lp5.py <当方の版> <LP の置き場> <highspy_extras の置き場> <秒> [問題,…] [腕,…]
追加の部品があると solver=ipm は HiPO を選ぶので、IPX は solver=ipx で頼む。
腕: oa = oi を拡大系だけで (ENOMOTO_IPM_AUGMENTED=1)、os = 当方の二段解法 (単体)、oi = 当方の内点法 + クロスオーバー、hs = HiGHS 1.16.1 双対単体、hi = 同 IPX、hp = 同 HiPO (highspy-extras 1.16.1)。HiGHS は前処理つき・クロスオーバーつき。
LP は MIP の前処理の後のもの (../rootheavy_20261228/run.py の dump と同じ札で書き出し)、整数の印は ../rootheavy_20261228/relax.py で先に外す (印があると当方は MIP として解くので、残っていれば止まる)。結果 res.jsonl、出力 logs/。済んだ組は飛ばす。計測中の印を置く"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; V, L, X, TL = sys.argv[1:5]; OUT = D / "res.jsonl"; LG = D / "logs"; LG.mkdir(exist_ok=True)
P = sys.argv[5].split(",") if len(sys.argv) > 5 else ["ns1760995", "ns1644855", "savsched1", "neos-2075418-temuka", "supportcase19"]; A = sys.argv[6].split(",") if len(sys.argv) > 6 else ["hi", "hp", "oi", "hs", "os"]
for p in P:
    if any("INTORG" in l for l in open(f"{L}/{p}.mps")): sys.exit(f"{p}: 整数の印が残っている (relax.py で外す)")
M = R / ".git/measuring"
if M.exists(): sys.exit("ほかの計測中")
M.write_text(f"pid {os.getpid()}\nwhat rootlp5\n"); atexit.register(lambda: M.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
OURS = '''
import json, resource, sys, time
sys.path.insert(0, sys.argv[4] + "/scripts")
from pathlib import Path
import run_miplib_benchmark as rb
from enomoto_solver import benchmark_highs as bh, _core
m = rb._read_our_model_compat(bh, Path(sys.argv[1]))[0]; t = time.time(); r = m.solve(sys.argv[3], False, float(sys.argv[2]), None, None, 1); t = time.time() - t
print("RES " + json.dumps(dict(status=r["status"], obj=r["objective"], secs=round(t, 2), rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, ev=[(k, round(v, 2)) for k, v in _core.last_solve_events()])))
'''
HI = '''
import json, resource, sys, time, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a)
h.setOptionValue("output_flag", True); h.setOptionValue("solver", sys.argv[3]); h.setOptionValue("run_crossover", "on"); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(sys.argv[2]))
t = time.time(); h.run(); t = time.time() - t; i = h.getInfo()
print("RES " + json.dumps(dict(status=h.modelStatusToString(h.getModelStatus()), obj=i.objective_function_value, secs=round(t, 2), rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, it=[i.simplex_iteration_count, i.ipm_iteration_count, i.crossover_iteration_count])), flush=True)
'''
done = {(r["p"], r["arm"], r["tl"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1")
for p in P:
    for a in A:
        if (p, a, TL) in done: continue
        f = f"{L}/{p}.mps"
        if a[0] == "o": c = [sys.executable, "-c", OURS, f, TL, {"os": "simplex", "oi": "ipm_crossover", "oa": "ipm_crossover"}[a], V]; e = base | dict(PYTHONPATH=V + "/python", ENOMOTO_DEBUG_IPM="1", ENOMOTO_DEBUG_CROSSOVER="1", ENOMOTO_IPM_PROF="1") | (dict(ENOMOTO_IPM_AUGMENTED="1") if a == "oa" else {})
        else: c = [sys.executable, "-c", HI, f, TL, {"hs": "simplex", "hi": "ipx", "hp": "hipo"}[a]]; e = base | dict(PYTHONPATH=X)
        with gzip.open(LG / f"{p}_{a}.log.gz", "wt") as g:
            q = subprocess.Popen(c, env=e, cwd="/", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"); t0 = time.time(); r = {}
            signal.signal(signal.SIGALRM, lambda *_: q.kill()); signal.alarm(int(float(TL)) + 300)
            for l in q.stdout:
                g.write(f"{time.time() - t0:8.2f} {l}")
                if l.startswith("RES "): r = json.loads(l[4:])
            q.wait(); signal.alarm(0)
        r = dict(p=p, arm=a, tl=TL, wall=round(time.time() - t0, 1), rc=q.returncode, **r); open(OUT, "a").write(json.dumps(r) + "\n"); print(json.dumps(r)[:300], flush=True)
