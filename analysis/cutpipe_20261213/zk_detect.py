# ZEROKEEP が働く (カット選びの比べが 1 ラウンド目で両方の伸び 0 で決まる) 問題を洗い出す:
# zk_detect.py <作業木> <スレッド数> <種,...> <上限秒> <出力 jsonl> <問題の組 (p58 / lcgproof / 名前,...)>
# 印 ENOMOTO_MIP_CUTSEL_PROBE_ZEROKEEP=1 で ENOMOTO_MIP_LOG=1 のログから、比べの結論の行と ZEROKEEP の行を拾う。
import json, os, subprocess, sys
from pathlib import Path
WT = Path(sys.argv[1]); TH = sys.argv[2]; SEEDS = sys.argv[3].split(","); TL = sys.argv[4]; OUT = Path(sys.argv[5]); PSET = sys.argv[6]
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb
R = Path("/home/user/enomoto_solver/analysis")
if PSET == "p58":
    probs = sorted({x[0] for s in json.loads((R / "scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
elif PSET == "lcgproof":
    probs = sorted({x[0] for sh in json.loads((R / "lcgproof_20261207/shards.json").read_text())["shards"] for x in sh})
else:
    probs = PSET.split(",")
for p in probs:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for s in SEEDS:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_CUTSEL_PROBE_ZEROKEEP="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=TH, ENOMOTO_T_MIP_SEED=s, OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"))
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", TH],
                            cwd=WT, env=env, capture_output=True, text=True, errors="replace")
        lines = pr.stderr.splitlines()
        probe = [l for l in lines if "cut selection probe (" in l]
        zk = [l for l in lines if "ZEROKEEP" in l]
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "th": TH, "seed": s, "probe": probe[:2], "zerokeep": bool(zk)}) + "\n")
        print(p, s, "ZEROKEEP" if zk else ("probe" if probe else "-"), flush=True)
