"""試作 `ENOMOTO_MIP_OVERRUN_DL` の確かめ: python verify.py [分担 分担数] → res_v[_s分担].jsonl に足す (途中から再開できる)。
上限を越えた・越えうる問題 × 1・4 スレッド × 上限 120 秒 × 既定・`OVERRUN_DL=1`、種 1 (analysis/overrun240_20261127/verify.py の形)。
同じ (問題, スレッド) の既定と dl は続けて回す。外から上限 + 300 秒で止める (止めたら status killed)。
見るもの: 上限を守れたか (result.time・wall)、返した目的値の違い (研磨をしない分の悪化)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["snp-02-004-104", "dano3_5", "neos-5049753-cuanza", "neos-5114902-kasavu", "neos-873061", "thor50dday", "roi5alpha10n8", "neos-4647030-tutaki"]
CFGS = {"def": {}, "dl": {"ENOMOTO_MIP_OVERRUN_DL": "1"}}
TL = 120
shard, nsh = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
OUT = D / (f"res_v_s{shard}.jsonl" if nsh > 1 else "res_v.jsonl")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"], r["tl"]))
jobs = [(p, th) for p in PROBS for th in (1, 4)]
for k, (p, th) in enumerate(jobs):
    if k % nsh != shard:
        continue
    for c, ev in CFGS.items():
        if (p, c, th, TL) in done:
            continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = {k2: v for k2, v in os.environ.items() if not k2.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_POLISH_STATS": "v", **ev})
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
            res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            result = json.loads(res[-1]) if res else {"status": "crash"}
            pol = [l[:300] for l in pr.stderr.splitlines() if "POLISH" in l or "ROOTPAR_PH f" in l or "finish start" in l or "solve returned" in l][-8:]
        except subprocess.TimeoutExpired:
            result = {"status": "killed"}
            pol = []
        row = {"problem": p, "cfg": c, "threads": th, "tl": TL, "wall": round(time.time() - t0, 1), "result": result, "polish": pol}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, c, th, TL, result.get("status"), result.get("time"), result.get("objective"), row["wall"], flush=True)
