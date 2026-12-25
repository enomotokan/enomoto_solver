"""fuzz_dw.py の 1 件を、HiGHS の解を整数で検算し、前処理の後の解をデバッグ解にして解き直す: python3 dbg_fuzz.py シード 出力 [環境変数=値 ...]"""
import sys, os, pathlib
D = pathlib.Path(__file__).resolve().parent; sd = int(sys.argv[1]); O = sys.argv[2]; ex = dict(a.split("=", 1) for a in sys.argv[3:])
src = (D / "fuzz_dw.py").read_text(); src = src[:src.index("\nN = int(sys.argv[1])")].replace("__file__", repr(str(D / "fuzz_dw.py"))); exec(src)
lp = gen(sd); lo, up, c, it, rows, rl, ru = lp
def hs(h): h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 0.0); h.run(); return list(h.getSolution().col_value)
h = highspy.Highs(); [h.addVar(l, u if u < inf else highspy.kHighsInf) for l, u in zip(lo, up)]; [h.changeColCost(j, v) for j, v in enumerate(c)]
for j, i in enumerate(it):
    if i: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
for r, l, u in zip(rows, rl, ru): h.addRow(max(l, -1e30), min(u, 1e30), len(r), [a for a, _ in r], [b for _, b in r])
x = hs(h)
if all(it) and all(b == int(b) for r in rows for _, b in r):
    x = [round(v) for v in x]; ok = all(l <= sum(int(b) * x[a] for a, b in r) <= u for r, l, u in zip(rows, rl, ru)) and all(l <= v <= u for v, l, u in zip(x, lo, up)); print("整数の検算: 実行可能", ok, "目的", sum(int(a) * b for a, b in zip(c, x)))
h.writeModel(O + ".mps"); f = O + ".pre.mps"
if os.path.exists(f): os.remove(f)
sys.stdout.flush(); q = os.fork()
if q == 0:  # 書き出すとプロセスごと終わる
    os.environ.update(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=f, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1"); ours(lp); os._exit(1)
os.waitpid(q, 0)
g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(f); y = [float(round(v)) for v in hs(g)]; print("前処理の後の最適値", g.getInfo().objective_function_value)
open(O + ".sol", "w").write("\n".join(map(repr, y)) + "\n"); os.environ.update(ENOMOTO_MIP_DEBUG_SOL=O + ".sol", ENOMOTO_MIP_LOG="1", **ex); print("当方", ours(lp))
