"""Netlib の小さい LP での nxs (b1 から xb・short を抜いた 7 個): python3 netlib_nc.py → res_netlib.jsonl
1T の双対単体法。1 プロセスで全問を 5 回ずつ解いて最小の秒を採り、腕の順を入れ替えて 4 組。目的値も残す。先に scripts/setup_netlib_data.py。"""
import json, math, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; OUT = D / "res_netlib.jsonl"
C = """import sys,time,json
from pathlib import Path
sys.path.insert(0,sys.argv[1]+'/scripts')
from run_mittelmann_benchmark import _read_our_model_compat as rd
from enomoto_solver import benchmark_highs as bh
for p in sorted(Path(sys.argv[1],'.netlib_cache').rglob('*.mps')):
    b=9e9; o={}
    try:
        for _ in range(5):
            m=rd(bh,p)[0]; t=time.perf_counter(); o=m.solve(lp_solver='simplex',threads=1); b=min(b,time.perf_counter()-t)
            if b>5: break
    except Exception as e: o={'status':'err '+str(e)[:80]}
    print(json.dumps([p.stem,b,o['status'],o.get('objective')]),flush=True)"""
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
for i in range(4):
    for a in (["def", "nxs"] if i % 2 == 0 else ["nxs", "def"]):
        if any(r["a"] == a and r["i"] == i for r in R): continue
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_NOCONST="0" if a == "def" else "0,ft,nit,topk,pf1,flip,g5,bgmin")
        q = subprocess.run([sys.executable, "-c", C, str(W)], env=e, capture_output=True, text=True, cwd="/")
        r = {"a": a, "i": i, "rows": [json.loads(l) for l in q.stdout.splitlines() if l.startswith("[")], "rc": q.returncode}; R.append(r)
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(a, i, len(r["rows"]), "rc", q.returncode, "計 %.2f 秒" % sum(x[1] for x in r["rows"]), flush=True)
B = {a: {} for a in ("def", "nxs")}; bad = []; ref = {}
for r in R:
    for p, t, s, o in r["rows"]:
        B[r["a"]][p] = min(t, B[r["a"]].get(p, 9e9)); k = (s, o)
        q = ref.setdefault(p, k)
        if q[0] != s or (o is not None and abs(o - q[1]) > 1e-6 * max(1, abs(o))): bad.append((p, r["a"], q, k))
P = [p for p in B["def"] if p in B["nxs"]]; big = [p for p in P if B["def"][p] > 0.005]
for n, S in (("全部", P), ("5 ミリ秒超", big)):
    v = sorted((math.log(B["nxs"][p] / B["def"][p]), p) for p in S); print(n, len(S), "幾何平均 %.4f" % math.exp(sum(x for x, _ in v) / len(v)), "秒の計 %.3f → %.3f" % tuple(sum(B[a][p] for p in S) for a in ("def", "nxs")), "遅い", [(p, round(math.exp(x), 2)) for x, p in v[-6:]], "速い", [(p, round(math.exp(x), 2)) for x, p in v[:4]])
print("食い違い", bad)
