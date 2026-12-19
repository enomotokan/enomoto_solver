"""試作 `ENOMOTO_MIP_CUTMARG` (根のカットの回りを限界の効率で止める、README の 8 節) の前後比べ。
組 (第 1 引数):
  P      P の 58 問 × 1T × 種 1 × 60 秒、腕 def・cutmarg・cutmarg_t (根のカットの長い問題を探す下見。cutmarg_t は限界値定理の形)
  puriri neos-3216931-puriri × {1T, 4T} × 種 1〜3 × 600 秒、腕 def・cutmarg
  chrom  chromaticindex512-7・1024-7 × 1T × 種 1〜3 × 600 秒、腕 all+cutmarg (all は README 7 節の組み合わせ)
  名前 秒 [問題...]  任意の問題を 1T × 種 1 × 秒で def・cutmarg
結果は res_cutmarg.jsonl に 1 行ずつ追記し、済んだ組は飛ばす。ソルバーは同時に 1 つ。
使い方 (リポジトリの根で): python analysis/deep_chromatic_20261203/cutmarg.py 組
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "res_cutmarg.jsonl"
ALL = {"ENOMOTO_MIP_G5SEQ_SCALE_CAP": "1", "ENOMOTO_T_MIP_G5SEQ_C": "0.1", "ENOMOTO_MIP_GAP1": "uw", "ENOMOTO_MIP_ALNS_TREE0": "1", "ENOMOTO_MIP_SUBFIX_SAME": "1"}
CM = {"ENOMOTO_MIP_CUTMARG": "1"}
CMT = {"ENOMOTO_MIP_CUTMARG": "t"}
KEEP = re.compile(r"cut round [0-9]+: [0-9]+ cuts|CUTMARG|cut loop done|root cut time cap check|after root heuristics|TRSTAT|root LP [0-9]")


def plan(name):
    if name == "P":
        sys.path.insert(0, str(REPO / "analysis/cbcimpl_20261029"))
        from probs import PROBS
        return [(p, 1, 1, 60, a, e) for p in PROBS for a, e in (("def", {}), ("cutmarg", CM), ("cutmarg_t", CMT))]
    if name == "puriri":
        return [("neos-3216931-puriri", th, s, 600, a, e) for th in (1, 4) for s in (1, 2, 3) for a, e in (("def", {}), ("cutmarg", CM))]
    if name == "chrom":
        return [(p, 1, s, 600, "all_cutmarg", {**ALL, **CM}) for p in ("chromaticindex512-7", "chromaticindex1024-7") for s in (1, 2, 3)]
    tl = int(sys.argv[2])
    return [(p, 1, 1, tl, a, e) for p in sys.argv[3:] for a, e in (("def", {}), ("cutmarg", CM))]


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["problem"], r["threads"], r["seed"], r["tl"], r["arm"]))
    for p, th, s, tl, arm, extra in plan(sys.argv[1]):
        if (p, th, s, tl, arm) in done:
            continue
        mps = fetch(p, REPO / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": str(s)})
        env.update(extra)
        w = time.time()
        pr = subprocess.run([sys.executable, str(REPO / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                            env=env, capture_output=True, text=True)
        res = None
        for line in pr.stdout.splitlines():
            if line.startswith("{"):
                try:
                    res = json.loads(line)
                except json.JSONDecodeError:
                    pass
        log = [l for l in pr.stderr.splitlines() if KEEP.search(l)]
        log = log[:40] + log[-10:] if len(log) > 50 else log
        row = {"problem": p, "threads": th, "seed": s, "tl": tl, "arm": arm, "result": res, "log": log, "rc": pr.returncode, "wall": round(time.time() - w, 1)}
        with OUT.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, th, s, arm, res and (res["status"], res["objective"], res["bound"], round(res["time"], 1)), flush=True)


if __name__ == "__main__":
    main()
