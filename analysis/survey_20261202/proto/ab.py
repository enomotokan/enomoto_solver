"""survey_20261202 の試作 3 件の手元の前後比べ: python ab.py 出力 秒 スレッド,... 種,... [問題,...] [設定,...]。
P の数題で既定 (def) と各試作を交互に 1 本ずつ回す (計測と重ならないよう 1 本ずつ)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
out, tl = D / sys.argv[1], int(sys.argv[2])
threads, seeds = [int(t) for t in sys.argv[3].split(",")], [int(s) for s in sys.argv[4].split(",")]
PROBS = ["mzzv42z", "neos17", "roll3000", "sp150x300d", "neos-860300", "nu25-pr12", "physiciansched6-2", "p200x1188c"]
probs = sys.argv[5].split(",") if len(sys.argv) > 5 and sys.argv[5] else PROBS
CFG = {"def": {}, "wprod": {"ENOMOTO_MIP_WPROD": "1"}, "ratio": {"ENOMOTO_MIP_WPROD": "r"}, "prbdual": {"ENOMOTO_MIP_PRBDUAL": "1"}, "implagg": {"ENOMOTO_MIP_IMPLAGG": "1"}, "infrins": {"ENOMOTO_MIP_INFRINS": "1"},
       "sbr0": {"ENOMOTO_MIP_SBRESTART": "0"}, "sbra": {"ENOMOTO_MIP_SBRESTART": "a"}}
if len(sys.argv) > 6:
    CFG = {k: v for k, v in CFG.items() if k in sys.argv[6].split(",")}
done = {(r["problem"], r["cfg"], r["seed"], r["threads"]) for r in map(json.loads, open(out))} if out.exists() else set()
for th in threads:
    for seed in seeds:
        for p in probs:
            for cfg, ev in CFG.items():
                if (p, cfg, seed, th) in done:
                    continue
                mps = rb.fetch(p, WT / ".miplib_cache")
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(ev); env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
                t0 = time.time()
                r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                                   cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 300)
                try: res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
                except Exception: res = {"status": "crash", "returncode": r.returncode}  # noqa: BLE001
                # INFRINS が働いたか (暫定解なしで根の RINS を回したか) の手がかり
                rins = [l for l in r.stderr.splitlines() if "RINS" in l and "MIP:" in l][:4]
                rec = {"problem": p, "cfg": cfg, "seed": seed, "threads": th, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "rins": rins}
                with open(out, "a") as f:
                    f.write(json.dumps(rec) + "\n")
                print(p, cfg, seed, th, res.get("status"), res.get("time"), res.get("objective"), res.get("bound", res.get("dual_bound")), res.get("nodes"), flush=True)
