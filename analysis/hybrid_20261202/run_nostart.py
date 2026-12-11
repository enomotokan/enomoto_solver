"""1T の neos-662469・mzzv11 で、組み合わせ (elrapgt + rtc) の副の流れの解を開始解にする回としない回 (診断 ENOMOTO_MIP_SIDE_NOSTART) を比べる (README 24 節)。
種 1〜3、60 秒。結果は res_nostart.jsonl (同じ行があれば飛ばす)。ログの要点 (暫定解の更新・ノード数・HYBRID t の腕の秒) も残す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = ["neos-662469", "mzzv11"]
BASE = {"ENOMOTO_MIP_HYBRID": "elrapgt", "ENOMOTO_MIP_NODEROLE": "rtc"}
CFG = {"combo2": BASE, "combo2_nostart": dict(BASE, ENOMOTO_MIP_SIDE_NOSTART="1")}
TL = 60
OUT = D / "res_nostart.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for SEED in (1, 2, 3):
    for p in PROBS:
        for c in CFG:
            if (p, c, SEED) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_LOG="1")
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(TL), "--threads", "1"], cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "err": pr.stderr[-500:]}
            res.pop("x", None)
            log = pr.stderr
            inc = [(m.group(1), m.group(2), m.group(3)) for m in re.finditer(r"^MIP: new incumbent (\S+) at node \d+ \((\S+)s\) \[([^\]]*)\]", log, re.M)]
            arms = {}
            for m in re.finditer(r"HYBRID t: (\S+) for ([0-9.]+)s", log):
                arms[m.group(1)] = round(arms.get(m.group(1), 0.0) + float(m.group(2)), 2)
            row = {"problem": p, "cfg": c, "threads": 1, "seed": SEED, "tl": TL, "result": res, "incumbents": inc, "arm_secs": arms, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, SEED, res.get("objective"), res.get("nodes"), arms, flush=True)
