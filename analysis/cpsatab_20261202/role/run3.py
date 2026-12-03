"""試作 `ENOMOTO_MIP_NODEROLE` (案 3: LP の潜りの役、既定オフ) の前後比べ。
問題: 1T で c が悪くした 3 問と得をした 2 問 (comp07-2idx・comp21-2idx・mzzv11・supportcase6・neos-662469)。1T × 種 1〜3 × 腕 {def, rt, rtc} (res3.jsonl、c の潜りを自然な 1 本にし、根の合間の木の当たりに root_cut_lb を入れた後) × 60 秒 = 45 回。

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
PROBS = ["comp07-2idx", "comp21-2idx", "mzzv11", "supportcase6", "neos-662469"]
THREADS = [1]
SEEDS = [1, 2, 3]
TL = 60
ARMS = {"def": {}, "rt": {"ENOMOTO_MIP_NODEROLE": "rt"}, "rtc": {"ENOMOTO_MIP_NODEROLE": "rtc"}}


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    out = HERE / "res3.jsonl"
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
