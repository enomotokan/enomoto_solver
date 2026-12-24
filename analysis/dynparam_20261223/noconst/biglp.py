"""大きい純粋な LP での b1: python3 biglp.py 出力.jsonl 問題,... 回数 [腕,腕]
1T の双対単体法 (lp_solver='simplex')。腕の順は 1 回ごとに入れ替える。def は NOCONST=0 (束なしの形)。続きから回る。"""
import json, os, subprocess, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(W / "scripts"))
C = """import sys,time,json
from pathlib import Path
sys.path.insert(0,sys.argv[2]+'/scripts')
from run_mittelmann_benchmark import _read_our_model_compat as rd
from enomoto_solver import benchmark_highs as bh
m=rd(bh,Path(sys.argv[1]))[0]; t=time.perf_counter(); o=m.solve(lp_solver='simplex', threads=1); print(json.dumps({'t':time.perf_counter()-t,'status':o['status'],'obj':o.get('objective')}))"""
OUT, P, N = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3]); B = sys.argv[4].split(",") if len(sys.argv) > 4 else ["def", "b1"]
done = {(r["p"], r["a"], r["i"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for i in range(N):
    for k, p in enumerate(P):
        for a in (B if (i + k) % 2 == 0 else B[::-1]):
            if (p, a, i) in done: continue
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_NOCONST="0" if a == "def" else a)
            try:
                q = subprocess.run([sys.executable, "-c", C, str(W / f".mittelmann_cache/mps/{p}.mps"), str(W)], env=e, capture_output=True, text=True, cwd="/", timeout=900)
                o = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"status": "crash", "err": q.stderr[-300:]}
            except subprocess.TimeoutExpired: o = {"status": "timeout", "t": 900}
            with open(OUT, "a") as f: f.write(json.dumps({"p": p, "a": a, "i": i, "at": time.strftime("%m-%d %H:%M:%S"), **o}) + "\n")
            print(p, a, i, o, flush=True)
