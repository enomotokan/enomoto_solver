"""成分分解の試作の計測 (b): P の 58 問 (analysis/protoscreen_20261124/solu.json) × {既定, 案 1} × 1 スレッド × 種 1、60 秒。
分けない問題の道筋が既定と同じ (状態・ノード数・目的値が一致) ことと、分ける 3 問 (fiber・mzzv42z・physiciansched6-2) の差を見る。

使い方 (リポジトリの根で): python analysis/components_20261201/p/run.py 分担番号 分担数
  問題を番号で分ける (同じ問題・種は同じ機械で)。結果は res_s<分担番号>.jsonl に 1 行ずつ追記し、済んだ組は飛ばす
  (2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。
設定: def = 既定、c1 = ENOMOTO_MIP_COMPSPLIT=d (案 1 + 時間切れの解き直し。`d` は分けたときに標準エラーに 1 行出すだけ)。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PROBS = sorted(json.loads((REPO / "analysis/protoscreen_20261124/solu.json").read_text()).keys())
CFGS = {"def": {}, "c1": {"ENOMOTO_MIP_COMPSPLIT": "d"}}
THREADS = [1]
SEEDS = [1]
TL = 60


def main():
    k, n = int(sys.argv[1]), int(sys.argv[2])
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    out = HERE / f"res_s{k}.jsonl"
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            r = json.loads(l)
            done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
    probs = [p for i, p in enumerate(PROBS) if i % n == k]
    for p in probs:
        mps = fetch(p, REPO / ".miplib_cache")
        for seed in SEEDS:
            for th in THREADS:
                for cfg, extra in CFGS.items():
                    if (p, cfg, th, seed) in done:
                        continue
                    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
                    env.update(extra)
                    env["ENOMOTO_T_MIP_SEED"] = str(seed)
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
                    comp = [l for l in pr.stderr.splitlines() if l.startswith("COMPSPLIT")]
                    row = {"problem": p, "cfg": cfg, "threads": th, "seed": seed, "tl": TL, "result": res, "comp": comp,
                           "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                    if res is None:
                        row["stderr_tail"] = pr.stderr[-2000:]
                    with out.open("a") as f:
                        f.write(json.dumps(row) + "\n")
                    print(p, cfg, th, seed, res and (res["status"], res["objective"], res["bound"], round(res["time"], 1)), flush=True)


if __name__ == "__main__":
    main()
