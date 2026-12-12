"""OBJPROBE p の含意の直しの確かめ: python sweep.py 名前 [環境変数 ...] → res_名前.jsonl (途中から再開できる)。
candp の def_t1 が全種で 25 秒以内に最適を示した 33 問を、`HYBRID=at` (根のカットの合間に ALNS-CP で暫定解を早く出す、
既定の OBJPROBE の p・c が打ち切り値つきで働く形) × 種 1〜3 × 1T・60 秒で解き、既知の最適値と比べて誤答を数える。
直す前の lib (old) と直した後の lib (new) を、呼び出し側が python/enomoto_solver の _core に置いてから回す。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
name = sys.argv[1]
extra = dict(a.split("=", 1) for a in sys.argv[2:])
S = json.load(open(WT / "analysis/combo2_20261125/s2/solu.json"))
S.update({k: v for k, v in json.load(open(WT / "analysis/bighighs_20261201/c/pw/solu.json")).items() if k not in S})
PROBS = ['air03', 'beavma', 'binkar10_1', 'blend2', 'dcmulti', 'drayage-100-23', 'drayage-25-23', 'exp-1-500-5-5', 'fiber', 'flugpl', 'gr4x6',
         'graph20-20-1rand', 'gt2', 'hypothyroid-k1', 'khb05250', 'markshare_4_0', 'mik-250-20-75-4', 'misc07', 'neos-3083819-nubu', 'neos-827175',
         'neos-860300', 'neos-960392', 'neos17', 'neos8', 'noswot', 'nu25-pr12', 'nw04', 'p0201', 'p200x1188c', 'physiciansched6-2', 'qnet1', 'rout',
         'sp150x300d']
OUT = D / f"res_{name}.jsonl"
done = set()
if OUT.exists():
    done = {(r["problem"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())}
bad = 0
for p in PROBS:
    ref = S[p]["value"]
    for seed in (1, 2, 3):
        if (p, seed) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_HYBRID="at", **extra)
        t0 = time.time()
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True)
        try:
            res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
        except Exception:  # noqa: BLE001
            res = {"status": "crash"}
        z, b = res.get("objective"), res.get("bound")
        tol = 1e-6 * max(1.0, abs(ref))
        wrong = (res.get("status") == "optimal" and z is not None and abs(z - ref) > tol) or (b is not None and b > ref + tol)
        bad += wrong
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "seed": seed, "env": extra, "ref": ref, "status": res.get("status"), "objective": z, "bound": b, "time": res.get("time"), "wrong": wrong, "wall": round(time.time() - t0, 1)}) + "\n")
        print(p, seed, res.get("status"), z, b, round(res.get("time") or 0, 1), "WRONG" if wrong else "", flush=True)
print("wrong", bad)
