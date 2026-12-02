"""試作 `ENOMOTO_MIP_LSBOOST` (FJ・Local-MIP・FP の中身の強化、既定オフ) の前後比べ。
問題: CP-SAT で FJ が最初の解を早く出した 8 問 (analysis/cpsatab_20261202) と heurcont の 8 問 (analysis/heurcont_20261202/s2)。
× {1T, 4T} × 種 1 × 腕 (既定、FJ2 の符号を直す前、文字 1 つずつ、全部)、60 秒。診断 `ENOMOTO_MIP_INCSRC_DIAG=1` (動きは変えない) の INCSRC の行を取っておく。

使い方 (リポジトリの根で): python analysis/lsboost_20261202/run.py 分担番号 分担数
  問題を番号で分ける (同じ問題は同じ分担)。結果は res_s<分担番号>.jsonl に 1 行ずつ追記し、済んだ組は飛ばす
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
PROBS = ["comp07-2idx", "comp21-2idx", "mzzv11", "bnatt400", "ex9", "ex10", "neos-3555904-turama", "chromaticindex1024-7",
         "supportcase12", "map16715-04", "neos-848589", "neos-5114902-kasavu", "neos-5049753-cuanza", "net12", "rmatr200-p5", "buildingenergy"]
THREADS = [1, 4]
SEEDS = [1]
TL = 60
# 腕 (足す環境変数): 既定 (FJ2 の目的の符号を直した版)、直す前の符号 (`oldsign`)、LSBOOST の文字 1 つずつ、`all` (= `1` = rbdqfjg)
ARMS = {"def": {}, "oldsign": {"ENOMOTO_MIP_FJ_OBJSIGN": "0"},
        **{c: {"ENOMOTO_MIP_LSBOOST": c} for c in "rbdqfjgevknh"}, "kn": {"ENOMOTO_MIP_LSBOOST": "kn"}, "kh": {"ENOMOTO_MIP_LSBOOST": "kh"}, "all": {"ENOMOTO_MIP_LSBOOST": "1"}}


def main():
    k, n = int(sys.argv[1]), int(sys.argv[2])
    # 3 つ目の引数 (任意): 腕を絞る (コンマ区切り)、4 つ目 (任意): 結果の名札 (res_<名札>_s<分担>.jsonl。直した版の再計測用)
    arms = {a: ARMS[a] for a in sys.argv[3].split(",")} if len(sys.argv) > 3 else ARMS
    tag = f"{sys.argv[4]}_" if len(sys.argv) > 4 else ""
    # 5 つ目 (任意): 問題を差し替える (コンマ区切り)
    plist = sys.argv[5].split(",") if len(sys.argv) > 5 else PROBS
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    out = HERE / f"res_{tag}s{k}.jsonl"
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
    probs = [p for i, p in enumerate(plist) if i % n == k]
    for p in probs:
        mps = fetch(p, REPO / ".miplib_cache")
        for seed in SEEDS:
            for th in THREADS:
                for arm, val in arms.items():
                    if (p, th, seed, arm) in done:
                        continue
                    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
                    env["ENOMOTO_MIP_INCSRC_DIAG"] = "1"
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
                    inc = [l for l in pr.stderr.splitlines() if l.startswith("INCSRC inc")]
                    row = {"problem": p, "threads": th, "seed": seed, "arm": arm, "tl": TL, "result": res, "incsrc": inc,
                           "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                    if res is None:
                        row["stderr_tail"] = pr.stderr[-2000:]
                    with out.open("a") as f:
                        f.write(json.dumps(row) + "\n")
                    print(p, th, seed, arm, res and (res["status"], res["objective"], round(res["time"], 1)), flush=True)


if __name__ == "__main__":
    main()
