"""試作 `ENOMOTO_MIP_LINLEARN` の診断: scripts/mip_fuzz_vs_highs.py の乱数問題を HiGHS で解き、その最適解をデバッグ解
(`ENOMOTO_MIP_DEBUG_SOL`、前処理なし `ENOMOTO_MIP_NO_PRESOLVE` で列の並びを揃える) にして当方で解く。学んだ線形の行が、
元の証明の行を満たすデバッグ解を切れば `LINLEARN_CHECK: learned row cuts off` が標準エラーに出る (数えは `LINLEARN_CHECK: checked`)。
python analysis/linlearn_20261207/fuzz_check.py 問題数 [開始seed] 2> 標準エラーの置き場
環境変数 ENOMOTO_MIP_LINLEARN (既定 1o)・ENOMOTO_MIP_PRELCG (既定 A)・ENOMOTO_MIP_THREADS はそのまま渡る。"""
import os, sys, tempfile, time
from pathlib import Path
if not os.environ.get("LINLEARN_FUZZ_DEFAULT"):  # 1 なら既定のまま (LINLEARN・PRELCG を足さない。既定化の確かめ用)
    os.environ.setdefault("ENOMOTO_MIP_LINLEARN", "1o")
    os.environ.setdefault("ENOMOTO_MIP_PRELCG", "A")
os.environ["ENOMOTO_MIP_LINLEARN_CHECK"] = "1"
os.environ["ENOMOTO_MIP_NO_PRESOLVE"] = "1"
os.environ["ENOMOTO_MIP_REL_GAP"] = "1e-9"
sol = Path(tempfile.mkdtemp()) / "dbg.sol"
os.environ["ENOMOTO_MIP_DEBUG_SOL"] = str(sol)
src = (Path(__file__).resolve().parents[2] / "scripts/mip_fuzz_vs_highs.py").read_text()
ns = {}
exec(src.split("N=int(sys.argv[1])")[0], ns)
import highspy
inf = float("inf")


def highs_x(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    st = h.modelStatusToString(h.getModelStatus())
    return st, h.getInfo().objective_function_value, (list(h.getSolution().col_value) if st == "Optimal" else None)


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = ns["gen"](seed)
    hs, ho, x = highs_x(lp)
    if x is None:
        sol.write_text("")
        continue
    sol.write_text("\n".join(repr(v) for v in x) + "\n")
    print(f"seed {seed}", file=sys.stderr, flush=True)
    os_, oo, _ = ns["ours"](lp)
    ok = os_ == "optimal" and abs(ho - oo) <= 1e-6 * (1 + abs(ho))
    if not ok:
        bad += 1
        print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
print("bad", bad, "of", N, "time %.1f" % (time.time() - t0))
