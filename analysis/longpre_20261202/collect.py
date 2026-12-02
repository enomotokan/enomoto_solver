"""前処理と根の 1 ラウンド目が長い問題の段ごとの秒と効き目を集める (analysis/longpre_20261202)。
使い方: python analysis/longpre_20261202/collect.py [名前] [ENOMOTO_…=値 ...]
5 問 × 1・4 スレッド × 種 1 × 60 秒を、診断 `ENOMOTO_MIP_DEBUG_PRETIME=1`・`ENOMOTO_MIP_LOG=1` つきで解き、
ログを logs/<名前>/<問題>_t<スレッド>.log.gz に、結果を res_<名前>.jsonl に置く (済んだ組は飛ばす)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = ["supportcase6", "neos-3555904-turama", "mzzv11", "nursesched-medium-hint03", "splice1k1"]
NAME = sys.argv[1] if len(sys.argv) > 1 else "def"
EXTRA = dict(a.split("=", 1) for a in sys.argv[2:])
OUT = D / f"res_{NAME}.jsonl"
done = {(r["problem"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
(D / "logs" / NAME).mkdir(parents=True, exist_ok=True)
for p in PROBS:
    for th in (1, 4):
        if (p, th) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="1", **EXTRA)
        t0 = time.time()
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                             "--time-limit", "60", "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, errors="replace", timeout=700)
        with gzip.open(D / "logs" / NAME / f"{p}_t{th}.log.gz", "wt") as lg:
            lg.write(pr.stderr)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        tr = [[float(a), float(b)] for _, a, b in (l.split() for l in pr.stderr.splitlines() if l.startswith("MIP-INC "))]
        pt = [l for l in pr.stderr.splitlines() if l.startswith("PRETIME ")]
        rec = {"problem": p, "threads": th, "status": str(res.get("status") or "").lower(), "objective": res.get("objective"), "bound": res.get("bound"),
               "time": res.get("time"), "nodes": res.get("nodes"), "first": tr[0] if tr else None, "trace": tr, "pretime": pt, "wall": round(time.time() - t0, 1)}
        with open(OUT, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(p, th, rec["status"], rec["objective"], rec["first"], flush=True)
