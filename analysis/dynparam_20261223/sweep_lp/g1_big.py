"""大きい LP を双対単体法で解く秒と反復 (直列)。python3 g1_big.py 出力.jsonl 問題,... 腕,... 回数"""
import json, os, subprocess, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[3]
A = {"def": {}, "deta0": {"ENOMOTO_T_DENSE_ETA_FRACTION": "1"}, "uhg0": {"ENOMOTO_FTRAN_U_HYPER": "0", "ENOMOTO_FTRAN_U_HYPER_TAU": "0"},
     "pli1": {"ENOMOTO_T_PRICE_LIST_DENSITY": "1"}, "pde0": {"ENOMOTO_T_PRICE_DENSE_RESULT": "0"}, "m01": {"ENOMOTO_T_U_HYPER_ABORT": "0.1"}, "xb35": {"ENOMOTO_T_XB_LIST_DENSITY": "0.35"}}
C = """import sys,time,json
from pathlib import Path
sys.path.insert(0,sys.argv[2]+'/scripts')
from run_mittelmann_benchmark import _read_our_model_compat as rd
from enomoto_solver import benchmark_highs as bh
m=rd(bh,Path(sys.argv[1]))[0]; t=time.perf_counter(); o=m.solve(lp_solver=sys.argv[3], threads=1); print(json.dumps({'t':time.perf_counter()-t,'status':o['status'],'obj':o.get('objective'),'keys':{k:v for k,v in o.items() if 'iter' in k}}))"""
OUT, P, B, N = Path(sys.argv[1]), sys.argv[2].split(","), sys.argv[3].split(","), int(sys.argv[4])
done = {(r["p"], r["a"], r["i"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for p in P:
    for i in range(N):
        for a in (B if i % 2 == 0 else B[::-1]):
            if (p, a, i) in done: continue
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS="1", PYTHONPATH=str(W / "python"), **A[a])
            try: q = subprocess.run([sys.executable, "-c", C, str(W / f".mittelmann_cache/mps/{p}.mps"), str(W), 'simplex'], env=e, capture_output=True, text=True, cwd="/", timeout=900); o = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"status": "crash", "err": q.stderr[-300:]}
            except subprocess.TimeoutExpired: o = {"status": "timeout"}
            with open(OUT, "a") as f: f.write(json.dumps({"p": p, "a": a, "i": i, **o}) + "\n")
            print(p, a, i, o, flush=True)
