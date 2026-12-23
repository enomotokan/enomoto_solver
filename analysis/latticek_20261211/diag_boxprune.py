"""途中の層の箱の刈りの見込み (boxprune.md): fuzz_markshare.py と同じ乱数の問題を、こちらだけで解き、層の結果の行と
診断 `ENOMOTO_MIP_DIAG_LATBOX` の行を問題ごとに残す (比べ先は解かない)。
使い方 (リポジトリの根で): OPENBLAS_NUM_THREADS=1 python3 analysis/latticek_20261211/diag_boxprune.py 問題数 [開始seed] > 出力"""
import os, re, sys
os.environ["ENOMOTO_MIP_DIAG_LATBOX"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz_markshare as fm  # noqa: E402  (fuzz と同じ環境変数: 1T・層の手間の上限 5 秒分・ログ)
import tempfile  # noqa: E402

N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
for seed in range(start, start + N):
    lp = fm.gen(seed)
    lo, up, c, it, rows, rlo, rup, off, sense = lp
    M = fm.Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)) + off, sense)
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -fm.inf: M.add_constraint(e >= l)
            if u < fm.inf: M.add_constraint(e <= u)
    sys.stdout.flush()
    fd, path = tempfile.mkstemp(); saved = os.dup(2); saved1 = os.dup(1); os.dup2(fd, 2); os.dup2(fd, 1)
    try:
        s = M.solve(mip_rel_gap=1e-9, threads=1)
    finally:
        sys.stdout.flush(); os.dup2(saved, 2); os.dup2(saved1, 1); os.close(saved); os.close(saved1); os.close(fd)
    log = open(path).read(); os.unlink(path)
    lines = [l for l in log.splitlines() if l.startswith("HNFPRE_LAT_K:")]
    print(f"seed {seed} status {s.status}", flush=True)
    for l in lines:
        print("  " + l, flush=True)
