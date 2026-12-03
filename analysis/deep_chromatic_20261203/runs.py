"""chromaticindex の今の先端での回し (README の 2 節)。{1T, 4T} × 種 1〜3 × 600 秒、ログ (`ENOMOTO_MIP_LOG=1`) の要点の行を残す。
使い方 (リポジトリの根で): python analysis/deep_chromatic_20261203/runs.py [問題名] [腕名 ENV=値 ...]
  スレッド数は環境変数 RUNS_THREADS (既定 "1,4") で絞れる。
結果は res_runs.jsonl に 1 行ずつ追記し、済んだ組は飛ばす (2 時間の上限で止まったら同じコマンドで続ける)。ソルバーは同時に 1 つ。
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
OUT = HERE / "res_runs.jsonl"
KEEP = re.compile(r"root LP [0-9]|root LP work|symmetry: [0-9]+ generators|orbital fixing|cut round [0-9]+:|restart [0-9]|early restart|"
                  r"node diag|branching: |literal conflicts|dual proofs|new incumbent|MCFCARRY|HYBRID|MIP: LCG|LCGF leaf|ROLE|^\{")


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    prob = sys.argv[1] if len(sys.argv) > 1 else "chromaticindex512-7"
    arm = sys.argv[2] if len(sys.argv) > 2 else "def"
    extra = dict(a.split("=", 1) for a in sys.argv[3:])
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
    mps = fetch(prob, REPO / ".miplib_cache")
    ths = [int(t) for t in os.environ.get("RUNS_THREADS", "1,4").split(",")]
    for th in ths:
        for s in (1, 2, 3):
            if (prob, th, s, arm) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": str(s)}, **extra)
            w = time.time()
            pr = subprocess.run([sys.executable, str(REPO / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600",
                                 "--threads", str(th)], env=env, capture_output=True, text=True)
            res = None
            for line in pr.stdout.splitlines():
                if line.startswith("{"):
                    try:
                        res = json.loads(line)
                    except json.JSONDecodeError:
                        pass
            keep = [l for l in pr.stderr.splitlines() if KEEP.search(l)]
            keep = keep[:30] + keep[-30:] if len(keep) > 60 else keep
            row = {"problem": prob, "threads": th, "seed": s, "arm": arm, "env": extra, "result": res, "log": keep, "rc": pr.returncode,
                   "wall": round(time.time() - w, 1)}
            with OUT.open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(prob, th, s, arm, res and (res["status"], res["objective"], res["bound"], round(res["time"], 1), res.get("nodes")), flush=True)


if __name__ == "__main__":
    main()
