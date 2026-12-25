"""大きい純粋な LP での b1: python3 biglp.py 出力.jsonl 問題,... 回数 [腕,腕]
1T の双対単体法 (lp_solver='simplex')。環境変数 AUTO=1 で既定の解き方 (lp_solver=auto、4T。二段解法と内点法の同時実行)。反復数は段の計測 ENOMOTO_PROF_PHASES_EXT から。腕の順は 1 回ごとに入れ替える。def は NOCONST=0 (束なしの形)。続きから回る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(W / "scripts"))
C = """import sys,time,json
from pathlib import Path
sys.path.insert(0,sys.argv[2]+'/scripts')
from run_mittelmann_benchmark import _read_our_model_compat as rd
from enomoto_solver import benchmark_highs as bh
m=rd(bh,Path(sys.argv[1]))[0]; t=time.perf_counter(); o=m.solve(lp_solver=sys.argv[3], threads=int(sys.argv[4])); print(json.dumps({'t':time.perf_counter()-t,'status':o['status'],'obj':o.get('objective')}))"""
# 切り分けの腕: nx = b1 から xb を抜く、nxs = xb と short を抜く。値の名を 1 つ書けばその値だけ
# (印は `0,…` で渡す: 2026-12-25 の既定化の後は、0 がないと 7 個がいつも入る)。b1 は抜く前の 9 個
B1 = ["ft", "nit", "topk", "pf1", "flip", "xb", "short", "g5", "bgmin"]
NC = {"def": "0", "b1": ",".join(B1), "nx": ",".join(x for x in B1 if x != "xb"), "nxs": ",".join(x for x in B1 if x not in ("xb", "short"))}
NC["b2r"] = NC["nxs"] + ",crow1,kfrac,kmax"  # 既定の 7 個 (nxs) に b2 の 3 個を足した形
def mps(p):
    k = W / f".kennington_cache/mps/{p}.mps"
    return str(k if k.exists() else W / f".mittelmann_cache/mps/{p}.mps")
OUT, P, N = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3]); AUTO = os.environ.get("AUTO") == "1"; B = sys.argv[4].split(",") if len(sys.argv) > 4 else ["def", "b1"]
done = {(r["p"], r["a"], r["i"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for i in range(N):
    for k, p in enumerate(P):
        for a in (B if (i + k) % 2 == 0 else B[::-1]):
            if (p, a, i) in done: continue
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_PROF_PHASES_EXT="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_NOCONST="0," + NC.get(a, a))
            try:
                q = subprocess.run([sys.executable, "-c", C, mps(p), str(W), "auto" if AUTO else "simplex", "4" if AUTO else "1"], env=e, capture_output=True, text=True, cwd="/", timeout=600)
                o = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"status": "crash", "err": q.stderr[-300:]}
                h = re.findall(r"wall=([\d.]+)ms iters=(\d+)", q.stderr); o["iters"] = [int(x[1]) for x in h]; o["phase_ms"] = [float(x[0]) for x in h]; o["prof"] = q.stderr[-6000:]
            except subprocess.TimeoutExpired: o = {"status": "timeout", "t": 600}
            with open(OUT, "a") as f: f.write(json.dumps({"p": p, "a": a, "i": i, "at": time.strftime("%m-%d %H:%M:%S"), **o}) + "\n")
            print(p, a, i, {k: v for k, v in o.items() if k != "prof"}, flush=True)
