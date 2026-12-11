"""案 5〜7 の数え上げ (前処理の後の形): P の 58 問を前処理の後 (クリーク行の拡張・冗長行の削除の後) で書き出し、次を数える。
python count_pre.py 出力 [作業ディレクトリ]
- 案 5 (列方向の係数消去、Xpress 9.5): 自由な列 (上下限とも無限) j と別の列 k で、x_k の列に δ·(列 j) を足すと非零が減る数
  (共通の行で a_ik = −δ a_ij なら消え、j だけにある行は増える) の最大。整数の自由な列は δ = ±1 だけ。減る非零の合計と、全体の非零との比
- 案 6 (probing 中の dual fixing、HiGHS #3244): 目的の係数が 0 で固定されていない整数列の数と割合
- 案 7 (含意の集約、Chen ほか): 変数の上下限の行 (2 項で片方が 0-1: x ≤ u·y・x ≥ l·y の形) の数と割合
案 9 (ancestral pseudocosts) は構造に依らないので数えない"""
import json, os, subprocess, sys
from collections import defaultdict
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
out = D / sys.argv[1]
work = Path(sys.argv[2] if len(sys.argv) > 2 else "/tmp/count_pre"); work.mkdir(parents=True, exist_ok=True)
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
INF = 1e20
for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    f = work / f"{p}_pre.mps"
    if not f.exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(f), ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
        subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=900)
    if not f.exists():
        rec = {"problem": p, "dump": False}
        with open(out, "a") as fo:
            fo.write(json.dumps(rec) + "\n")
        print(p, "no dump", flush=True)
        continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f))
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    a = lp.a_matrix_
    integ = list(lp.integrality_) if len(lp.integrality_) else [highspy.HighsVarType.kContinuous] * n
    isint = [t != highspy.HighsVarType.kContinuous for t in integ]
    lo, up, cost = list(lp.col_lower_), list(lp.col_upper_), list(lp.col_cost_)
    cols = [dict() for _ in range(n)]
    st, idx, val = list(a.start_), list(a.index_), list(a.value_)
    if a.format_ == highspy.MatrixFormat.kColwise:
        for j in range(n):
            for k in range(st[j], st[j + 1]):
                cols[j][idx[k]] = val[k]
    else:
        for i in range(m):
            for k in range(st[i], st[i + 1]):
                cols[idx[k]][i] = val[k]
    rows = defaultdict(dict)
    for j in range(n):
        for i, v in cols[j].items():
            rows[i][j] = v
    nnz = sum(len(c) for c in cols)
    free = [j for j in range(n) if lo[j] <= -INF and up[j] >= INF and len(cols[j]) >= 2]
    save_tot, nfree_pos = 0, 0
    for j in free:
        best = 0
        cand = defaultdict(lambda: defaultdict(int))  # k -> δ -> 消える数
        for i, aij in cols[j].items():
            for k, aik in rows[i].items():
                if k != j:
                    d = round(-aik / aij, 9)
                    if not isint[j] or d in (1.0, -1.0):
                        cand[k][d] += 1
        for k, ds in cand.items():
            for d, c in ds.items():
                fill = sum(1 for i in cols[j] if i not in cols[k])
                best = max(best, c - fill)
        if best > 0:
            nfree_pos += 1; save_tot += best
    zc = sum(1 for j in range(n) if isint[j] and cost[j] == 0 and lo[j] < up[j])
    nint_free = sum(1 for j in range(n) if isint[j] and lo[j] < up[j])
    isbin = [isint[j] and lo[j] >= 0 and up[j] <= 1 for j in range(n)]
    vb = sum(1 for i, r in rows.items() if len(r) == 2 and sum(isbin[j] for j in r) == 1)
    rec = {"problem": p, "dump": True, "n": n, "m": m, "nnz": nnz, "free_cols": len(free), "free_cols_saving": nfree_pos,
           "nnz_saving": save_tot, "nnz_saving_frac": round(save_tot / max(nnz, 1), 4),
           "zero_cost_int": zc, "zero_cost_int_frac": round(zc / max(nint_free, 1), 3), "vb_rows": vb, "vb_rows_frac": round(vb / max(m, 1), 3)}
    with open(out, "a") as fo:
        fo.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)
