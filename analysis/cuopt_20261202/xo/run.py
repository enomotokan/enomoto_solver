"""交叉の組の試作 (`ENOMOTO_MIP_ALNS_XO`) の前後比べ: 既定 (def) と `cgp` を 1・4 スレッド・種 1・60 秒で解く。
使い方: python analysis/cuopt_20261202/xo/run.py   (済んだ組は飛ばす。結果は res.jsonl、ログは logs/<問題>_<設定>_t<スレッド>.log.gz)
暫定解の履歴は診断 `ENOMOTO_MIP_TRACE_INC` の `MIP-INC 秒 値` 行から (analysis/cpsat_20261202/worker.py の ours と同じ取り方)。"""
import gzip, json, math, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
PROBS = ["comp07-2idx", "splice1k1", "brazil3", "neos-2657525-crna", "rail01", "mzzv11", "neos-3555904-turama", "ex9", "rococoC10-001000"]
CFG = {"def": {}, "cgp": {"ENOMOTO_MIP_ALNS_XO": "cgp"}}
TL, SEED = 60, 1
OUT = D / "res.jsonl"
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
(D / "logs").mkdir(exist_ok=True)
for p in PROBS:
    for th in (1, 4):
        for c, extra in CFG.items():
            if (p, c, th) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_LOG="1", **extra)
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(TL), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, errors="replace", timeout=TL + 600)
            with gzip.open(D / "logs" / f"{p}_{c}_t{th}.log.gz", "wt") as lg:
                lg.write(pr.stderr)
            res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            tr = [[float(a), float(b)] for _, a, b in (l.split() for l in pr.stderr.splitlines() if l.startswith("MIP-INC "))]
            obj = res.get("objective")
            if tr and isinstance(obj, (int, float)) and math.isfinite(obj) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
                tr = [[t, -z] for t, z in tr]
            alns = [l for l in pr.stderr.splitlines() if l.startswith("ALNS-CP summary")]
            rec = {"problem": p, "cfg": c, "threads": th, "seed": SEED, "status": str(res.get("status") or "").lower(), "objective": obj,
                   "bound": res.get("bound"), "time": res.get("time"), "nodes": res.get("nodes"), "trace": tr, "alns": alns[-1] if alns else None,
                   "wall": round(time.time() - t0, 1)}
            with open(OUT, "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(p, th, c, rec["status"], obj, round(rec["time"] or 0, 1), rec["alns"], flush=True)
