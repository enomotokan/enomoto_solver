"""段階 1 (数えるだけ): 暫定解の出どころごとに、ヒューリスティクスが出した値と既知の最適値との差を数える。
P の 58 問 (analysis/protoscreen_20261124/solu.json) と 240 問 (analysis/combo2_20261125/s2/problems.json の all) の和の 256 問
× {1, 4} スレッド × 種 1、60 秒。診断 `ENOMOTO_MIP_INCSRC_DIAG=1` (動きは変えない) の `INCSRC` の行だけを取っておく。
成分分解は切る (`ENOMOTO_MIP_COMPSPLIT=0`。成分ごとの求解の暫定解は成分の空間の値で、問題全体の最適値と比べられないため)。

使い方 (リポジトリの根で): python analysis/heurcont_20261202/run.py 分担番号 分担数
  問題を番号で分ける。結果は res_s<分担番号>.jsonl に 1 行ずつ追記し、済んだ組は飛ばす
  (2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
P58 = sorted(json.loads((REPO / "analysis/protoscreen_20261124/solu.json").read_text()).keys())
A240 = json.loads((REPO / "analysis/combo2_20261125/s2/problems.json").read_text())["all"]
PROBS = sorted(set(P58) | set(A240))
ENV = {"ENOMOTO_MIP_INCSRC_DIAG": "1", "ENOMOTO_MIP_COMPSPLIT": "0"}
THREADS = [1, 4]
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
            done.add((r["problem"], r["threads"], r["seed"]))
    probs = [p for i, p in enumerate(PROBS) if i % n == k]
    for p in probs:
        mps = fetch(p, REPO / ".miplib_cache")
        for seed in SEEDS:
            for th in THREADS:
                if (p, th, seed) in done:
                    continue
                env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
                env.update(ENV)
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
                inc = [l for l in pr.stderr.splitlines() if l.startswith("INCSRC")]
                row = {"problem": p, "threads": th, "seed": seed, "tl": TL, "result": res, "incsrc": inc,
                       "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                if res is None:
                    row["stderr_tail"] = pr.stderr[-2000:]
                with out.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                print(p, th, seed, res and (res["status"], res["objective"], round(res["time"], 1)), len(inc), flush=True)


if __name__ == "__main__":
    main()
