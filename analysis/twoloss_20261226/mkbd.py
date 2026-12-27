"""HiGHS の前処理だけの式 (hp) に、HiGHS が根の間に得た境界を種類ごとに足した式を作る: python3 mkbd.py <置き場> <HiGHS の種>
hx<種>i 0-1 列の固定だけ / hx<種>p 連続列のうち被約費用の固定より前・プロービング由来の締めだけ (上界の値に頼らない) / hx<種>r 連続列のうち被約費用の固定の後の伝播だけ / hx<種>a 全部"""
import sys, highspy
S, s = sys.argv[1:]; C = "/home/user/enomoto_solver/.miplib_cache/"
ix = [int(x) for x in open(S + "/hp_idx.txt")]; pos = {o: i for i, o in enumerate(ix)}; sol = [float(x) for x in open(S + "/uc7.sol")]
E = [l.split() for l in open(f"{S}/bt_s{s}.txt") if l[0] != "="]
for kind in "ipra":
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(C + "unitcal_7_hp.mps"); lp = h.getLp()
    lo, up = list(lp.col_lower_), list(lp.col_upper_); w = [b - a for a, b in zip(lo, up)]; skip = set()
    for t in E:
        o, isint, side, val, sd = int(t[0]), t[1] == "1", int(t[2]), float(t[4]), t[6]
        k = "i" if isint else "r" if sd == "redcost" else "p"
        if kind != "a" and k != kind: continue
        if o not in pos: skip.add(o); continue
        j = pos[o]
        if side == 0: lo[j] = max(lo[j], val)
        else: up[j] = min(up[j], val)
    ch = sum(b - a < w0 - 1e-7 for a, b, w0 in zip(lo, up, w)); bad = sum(sol[o] < lo[j] - 1e-6 or sol[o] > up[j] + 1e-6 for o, j in pos.items()); inf = sum(a > b + 1e-7 for a, b in zip(lo, up))
    lp.col_lower_, lp.col_upper_ = lo, [max(a, b) for a, b in zip(lo, up)]
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(lp); g.writeModel(f"{C}unitcal_7_hx{s}{kind}.mps")
    print(f"HiGHS 種 {s} {kind}: 締まった列 {ch}、固定 {sum(b - a <= 1e-9 for a, b in zip(lo, up))}、最適解を外す列 {bad}、逆転 {inf}、対応なし {len(skip)}")
