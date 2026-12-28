"""EXACT=1 と 2 の秒: python3 ab.py 作業木 出力.jsonl スレッド 上限秒 問題,… 並べ替え,… [種,…]。1 組ずつ直列、同じ組の腕は続けて、順は組ごとに入れ替える。REORDER=0"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; SRC, O, th, tl = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3], sys.argv[4]; P, Q = sys.argv[5].split(","), sys.argv[6].split(","); SD = (sys.argv[7] if len(sys.argv) > 7 else "1").split(","); i = 0
done = {(r["p"], r["q"], r["seed"], r["th"], r["v"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set()
for sd in SD:
    for q in Q:
        for p in P:
            i += 1; src = WT / f".miplib_cache/{p}.mps"
            with tempfile.TemporaryDirectory() as t:
                m = src
                if q != "0": m = Path(t) / "p.mps"; subprocess.run([sys.executable, "-I", str(WT / "analysis/frac_20261226/permute_mps.py"), str(src), str(m), q], check=True)
                for v in ("12" if i % 2 else "21"):
                    if (p, q, sd, th, v) in done: continue
                    env = {k: w for k, w in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(SRC / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_REORDER="0", ENOMOTO_T_COEF_TIGHTEN_EXACT=v)
                    z = subprocess.run([sys.executable, str(WT / "analysis/rel240g_20261228/worker.py"), "ours", str(m), tl, th, "0.0001"], cwd="/", env=env, capture_output=True, text=True)
                    r = dict(p=p, q=q, seed=sd, th=th, v=v, **json.loads(z.stdout.splitlines()[-1])); open(O, "a").write(json.dumps(r) + "\n"); print(p, q, sd, th + "T", "EXACT=" + v, r["status"], round(r["time"], 2), r["nodes"], r["objective"], flush=True)
print("### 済み", flush=True)
