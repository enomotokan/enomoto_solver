"""段階 2: 試作 `ENOMOTO_MIP_LMIP_CONTLP` (Local-MIP の実行可能な点の連続の列を、整数を固定した LP で決め直す) を既定と比べる。
段階 1 で「連続列の割合 > 0.75 で FJ・Local-MIP の解が最後の暫定解に残った」8 問 × {1, 4} スレッド × 種 1〜3 × {既定, 試作 (単体法)}、60 秒。PDLP の形 (`p`) は 4 スレッド・種 1 だけ。
暫定解の時刻を見るため診断 `ENOMOTO_MIP_INCSRC_DIAG=1` (動きは変えない) を付ける。ほかは既定 (成分分解も既定のまま)。

使い方 (リポジトリの根で): python analysis/heurcont_20261202/s2/run.py [問題の一覧 (カンマ区切り)] [出力の名前]
  結果は res.jsonl (か指定の名前) に 1 行ずつ追記し、済んだ組は飛ばす (2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PROBS = ["supportcase12", "map16715-04", "neos-848589", "neos-5114902-kasavu", "neos-5049753-cuanza", "net12", "rmatr200-p5", "buildingenergy"]
ARMS = {"def": {}, "contlp": {"ENOMOTO_MIP_LMIP_CONTLP": "1v"}, "pdlp": {"ENOMOTO_MIP_LMIP_CONTLP": "pv"}}
# PDLP の形は 1 回の評価が単体法の数十〜数百倍遅いと分かった (README) ので、4 スレッド (Local-MIP が回る) の種 1 だけ
ONLY = {"pdlp": ([4], [1])}
THREADS = [1, 4]
SEEDS = [1, 2, 3]
TL = 60


def main():
    probs = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else PROBS
    out = HERE / (sys.argv[2] if len(sys.argv) > 2 else "res.jsonl")
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    done = set()
    if out.exists():
        for l in out.read_text().splitlines():
            r = json.loads(l)
            done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
    for p in probs:
        mps = fetch(p, REPO / ".miplib_cache")
        for seed in SEEDS:
            for th in THREADS:
                for arm, aenv in ARMS.items():
                    if (p, th, seed, arm) in done or (arm in ONLY and (th not in ONLY[arm][0] or seed not in ONLY[arm][1])):
                        continue
                    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
                    env.update({"ENOMOTO_MIP_INCSRC_DIAG": "1", "ENOMOTO_T_MIP_SEED": str(seed)})
                    env.update(aenv)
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
                    # CONTLP の回数の行は局所探索の切れ目ごとに出るので、最後の 8 行 (スレッドごとの最後) だけ
                    inc += [l for l in pr.stderr.splitlines() if "CONTLP:" in l][-8:]
                    row = {"problem": p, "threads": th, "seed": seed, "arm": arm, "tl": TL, "result": res, "incsrc": inc,
                           "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                    if res is None:
                        row["stderr_tail"] = pr.stderr[-2000:]
                    with out.open("a") as f:
                        f.write(json.dumps(row) + "\n")
                    print(p, th, seed, arm, res and (res["status"], res["objective"], round(res["time"], 1)), flush=True)


if __name__ == "__main__":
    main()
