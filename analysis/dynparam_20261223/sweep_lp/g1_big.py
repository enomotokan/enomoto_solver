"""大きい LP を双対単体法で解く秒と反復 (直列)。python3 g1_big.py 出力.jsonl 問題,... base,new 回数 前の版の作業木"""
import json, os, subprocess, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[3]
A = {"new": W, "base": Path(sys.argv[5])}  # 後の版と前の版の作業木 (python/ の .so を使う)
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
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS="1", PYTHONPATH=str(A[a] / "python"))
            try: q = subprocess.run([sys.executable, "-c", C, str(W / f".mittelmann_cache/mps/{p}.mps"), str(W), 'simplex'], env=e, capture_output=True, text=True, cwd="/", timeout=900); o = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"status": "crash", "err": q.stderr[-300:]}
            except subprocess.TimeoutExpired: o = {"status": "timeout"}
            with open(OUT, "a") as f: f.write(json.dumps({"p": p, "a": a, "i": i, **o}) + "\n")
            print(p, a, i, o, flush=True)
