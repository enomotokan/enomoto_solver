#!/usr/bin/env python3
"""treeinc B: 診断の出力を足した HiGHS 1.16.1 (CLI) で、木の中のサブ MIP の 1 回ごとの中身を取る。

HiGHS の足した出力 (HighsPrimalHeuristics::solveSubMip、主の MIP の呼び出しだけ、stderr):
  SUBMIPDBG <RINS|RENS|rRC> call <近傍ごとの何回目> node <主のノード数> t <秒> dt <この回の秒> fixrate <固定率>
            ncol nint nrow fixed fixedint maxnodes status subnodes sublpit sol ub_before ub_after improved
  (`infeasible-at-root` の行は 1 ノード以下で実行不能だった回)
足し方は README の §9 にある。highspy と同じ設定 (threads 1・mip_rel_gap 0・random_seed=種) で、highspy の 66 組の計測と同じ道筋になる
(sct2 種 1 で L の行のノード・値が一致することを確かめた)。

時間の上限は、66 組の計測で HiGHS が最適値を見つけた秒 + 30 秒 (見つけなかった組は 300 秒)。
  python3 hdbg.py <highs の実行ファイル> [問題 ...]   → logs/hdbg/<p>_s<種>.{out,err}.gz
"""
import gzip, json, os, subprocess, sys
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parent.parent
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

HIGHS = Path(sys.argv[1]).resolve()
PROBS = sys.argv[2:] or ["sct2", "nexp-150-20-8-5", "neos-2746589-doon", "fast0507"]
FIND = {(x["problem"], x["seed"]): x for x in json.load(open(D / "find.json"))}
OUT = D / "logs" / "hdbg"; OUT.mkdir(parents=True, exist_ok=True)
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat treeinc B hdbg\n")
try:
    for p in PROBS:
        mps = rb.fetch(p, WT / ".miplib_cache")
        for s in (1, 2, 3):
            if (OUT / f"{p}_s{s}.err.gz").exists(): continue
            hf = ((FIND.get((p, s)) or {}).get("highs") or {}).get("find") or {}
            tl = min(600, hf["t"] + 30) if hf.get("t") else 300
            opt = OUT / f"{p}_s{s}.opt"
            opt.write_text(f"random_seed = {s}\ntime_limit = {tl}\nthreads = 1\nmip_rel_gap = 0\n")
            env = dict(os.environ, OPENBLAS_NUM_THREADS="1", LD_LIBRARY_PATH=str(HIGHS.parent.parent / "lib"))
            r = subprocess.run([str(HIGHS), "--options_file", str(opt), str(mps)], env=env, capture_output=True, text=True, timeout=tl + 300)
            gzip.open(OUT / f"{p}_s{s}.out.gz", "wt").write(r.stdout)
            gzip.open(OUT / f"{p}_s{s}.err.gz", "wt").write(r.stderr)
            opt.unlink()
            print(p, s, tl, r.stderr.count("SUBMIPDBG"), flush=True)
finally:
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
