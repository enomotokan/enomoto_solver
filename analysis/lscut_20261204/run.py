"""段階 1 で当たった問題を、1 スレッド・60 秒・種 1 で既定 (def) と ENOMOTO_MIP_LSCUT=1 (ls) で解く: python run.py [問題 ...] → res.jsonl
同じ機械で続けて解く。ログ (ENOMOTO_MIP_LOG=1) から LSCUT の検出の行を拾う。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
HITS = [json.loads(l) for l in open(D / "scan.jsonl")]
probs = sys.argv[1:] or [r["problem"] for r in HITS if r.get("chains_with_setup", 0) > 0]
out = D / "res.jsonl"
done = {(json.loads(l)["problem"], json.loads(l)["cfg"]) for l in open(out)} if out.exists() else set()
for p in probs:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for cfg, extra in (("def", {}), ("ls", {"ENOMOTO_MIP_LSCUT": "1"})):
        if (p, cfg) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", **extra)
        t0 = time.time()
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=600)
        try:
            res = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            res = {"status": "crash", "stderr_tail": r.stderr[-500:]}
        m = re.findall(r"LSCUT: (\d+) chains \((\d+) periods\)", r.stderr)
        rec = {"problem": p, "cfg": cfg, "result": res, "lscut": m[:1], "wall": round(time.time() - t0, 1)}
        with open(out, "a") as f: f.write(json.dumps(rec) + "\n")
        print(json.dumps(rec)[:300], flush=True)
