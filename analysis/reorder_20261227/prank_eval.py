"""prank.py の点の数え (HEAD5 の依頼、2026-12-27)。python3 prank_eval.py > prank_eval.txt
- 3 通りの入力 (×1・q1・q2) で順が一致するか (名前で比べる): 位置の一致の割合、上位 50 の重なり。
- 戻る確率 0.15 と 0.05・0.3 で、上位 50 の重なり。
- 上位の整数の列が、LP の緩和 (HiGHS で整数の条件を外した、元の問題の LP。前処理も切除平面もなし) の解で小数の列とどれだけ重なるか。
  - K = 小数の整数の列の数。点の上位 K 本の整数の列のうち小数のものの割合と、当て推量の割合 K / 整数の列の数 を比べる。
- 強分枝で効いた列は、ソルバーのログに出ていないので数えていない。
"""
import json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; C = Path("/home/user/enomoto_solver/.miplib_cache")
PS = ["30n20b8", "10teams", "mc11", "eil33-2", "graph20-20-1rand", "nw04", "hypothyroid-k1"]
def prank(f, a):
    r = subprocess.run(["nice", sys.executable, "-I", str(D / "prank.py"), str(f), str(a)], capture_output=True, text=True)
    info = r.stderr.strip().splitlines()[-1]
    rows = [l.split() for l in r.stdout.splitlines()]
    return [x[0] for x in rows], {x[0]: float(x[1]) for x in rows}, {x[0]: x[2] == "1" for x in rows}, info
def lpfrac(f):
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    h.readModel(str(f)); lp = h.getLp(); n = lp.num_col_
    names = [h.getColName(j)[1] for j in range(n)]
    integ = [lp.integrality_[j] == highspy.HighsVarType.kInteger for j in range(n)] if len(lp.integrality_) else [False] * n
    h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    h.run(); x = h.getSolution().col_value
    return {names[j] for j in range(n) if integ[j] and abs(x[j] - round(x[j])) > 1e-6}, h.getInfo().objective_function_value, {names[j] for j in range(n) if integ[j]}
print("問題 | 点の計算の秒 | 同点の列 (点 / 色分け) | ×1 と q1・q2 の位置の一致 | 上位 50 の重なり q1・q2 | 戻る確率 0.05・0.3 との上位 50 の重なり | LP の小数の整数の列 K | 点の上位 K のうち小数 (当て推量)")
gl = {}
for l in open("/tmp/claude-0/s/146636746282/scratchpad/gen_r.log"):
    t = l.split()
    if t and t[0] == "REORDER": gl[t[1]] = int(t[t.index("cols_in_ties") + 1])
for p in PS:
    o1, s1, it1, info = prank(C / f"{p}.mps", 0.15)
    secs = info.split()[-1]; ties = int(info.split("cols_in_ties ")[1].split()[0])
    pos = {c: k for k, c in enumerate(o1)}
    agree, top = [], []
    for v in ("__q1", "__q2"):
        o, _, _, _ = prank(C / f"{p}{v}.mps", 0.15)
        agree.append(sum(pos[c] == k for k, c in enumerate(o)) / len(o)); top.append(len(set(o[:50]) & set(o1[:50])) / 50)
    rs = []
    for a in (0.05, 0.3):
        o, _, _, _ = prank(C / f"{p}.mps", a); rs.append(len(set(o[:50]) & set(o1[:50])) / 50)
    fr, z, iset = lpfrac(C / f"{p}.mps")
    ints = [c for c in o1 if c in iset]; K = len(fr)  # 整数かは HiGHS の読みで (MARKER の外で BOUNDS の UI・BV で整数にした列も数える)
    hit = len(set(ints[:K]) & fr) / K if K else float("nan"); base = K / len(ints) if ints else float("nan")
    print(f"{p} | {secs} | {ties} / {gl.get(p + '.mps', '?')} | {agree[0]:.3f} {agree[1]:.3f} | {top[0]:.2f} {top[1]:.2f} | {rs[0]:.2f} {rs[1]:.2f} | {K} (LP {z:.4g}) | {hit:.2f} ({base:.3f})", flush=True)
