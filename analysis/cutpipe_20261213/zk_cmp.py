# 候補 2 (ZEROKEEP) と既定の比べ: 問題・種ごとに 印なし → 印あり の順で解いて結果を並べる。
# zk_cmp.py <作業木> <スレッド数> <種,...> <上限秒> <出力 jsonl> <問題,...>
import json, os, subprocess, sys
from pathlib import Path
WT = Path(sys.argv[1]); TH = sys.argv[2]; SEEDS = sys.argv[3].split(","); TL = sys.argv[4]; OUT = Path(sys.argv[5]); probs = sys.argv[6].split(",")
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb
for p in probs:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for s in SEEDS:
        for zk in ("0", "1"):
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_CUTSEL_PROBE_ZEROKEEP=zk, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=TH, ENOMOTO_T_MIP_SEED=s, OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"))
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", TH],
                                cwd=WT, env=env, capture_output=True, text=True, errors="replace")
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else None
            fired = any("ZEROKEEP" in l for l in pr.stderr.splitlines())
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "th": TH, "seed": s, "zk": zk, "fired": fired, "result": res}) + "\n")
            print(p, s, zk, fired, res and {k: res.get(k) for k in ("status", "time", "nodes", "objective", "bound")}, flush=True)
