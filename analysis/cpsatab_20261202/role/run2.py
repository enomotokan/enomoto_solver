"""試作 `ENOMOTO_MIP_NODEROLE` (案 3: LP の潜りの役、既定オフ) の前後比べ。
問題: 2 節の 11 問。{1T, 4T} × 種 1 × 腕 {def, rtc} (res2.jsonl、c と t の窓を足した後) × 60 秒 = 44 回。`ENOMOTO_MIP_LOG=1` で NODEROLE・ALNS-CP の行を取っておく。

使い方 (リポジトリの根で): python analysis/cpsatab_20261202/role/run.py
  結果は res.jsonl に 1 行ずつ追記し、済んだ組は飛ばす (2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PROBS = ["comp07-2idx", "comp21-2idx", "splice1k1", "supportcase6", "neos-662469", "nursesched-medium-hint03", "square47",
         "highschool1-aigio", "mzzv11", "30n20b8", "proteindesign122trx11p8"]
THREADS = [1, 4]
SEEDS = [1]
TL = 60
ARMS = {"def": {}, "rtc": {"ENOMOTO_MIP_NODEROLE": "rtc"}}


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    out = HERE / "res2.jsonl"
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
    for p in PROBS:
        mps = fetch(p, REPO / ".miplib_cache")
        for seed in SEEDS:
            for th in THREADS:
                for arm, val in ARMS.items():
                    if (p, th, seed, arm) in done:
                        continue
                    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
                    env["ENOMOTO_MIP_LOG"] = "1"
                    env["ENOMOTO_T_MIP_SEED"] = str(seed)
                    env.update(val)
                    w = time.time()
                    pr = subprocess.run([sys.executable, str(REPO / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps),
                                         "--time-limit", str(TL), "--threads", str(th)], env=env, capture_output=True, text=True)
                    res = None
                    for line in pr.stdout.splitlines():
                        if line.startswith("{"):
                            try:
                                res = json.loads(line)
                            except json.JSONDecodeError:
                                pass
                    alns = [l for l in pr.stderr.splitlines() if l.startswith("NODEROLE") or l.startswith("ALNS-CP summary")]
                    row = {"problem": p, "threads": th, "seed": seed, "arm": arm, "tl": TL, "result": res, "diag": alns,
                           "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                    if res is None:
                        row["stderr_tail"] = pr.stderr[-2000:]
                    with out.open("a") as f:
                        f.write(json.dumps(row) + "\n")
                    print(p, th, seed, arm, res and (res["status"], res["objective"], round(res["time"], 1)), [l for l in alns if l.startswith("NODEROLE")] if arm == "rtc" else "", flush=True)


if __name__ == "__main__":
    main()
