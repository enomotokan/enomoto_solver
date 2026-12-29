"""根で式を足しきった後、枝を進めたノードの LP 解にまだ破れが残るか: python3 nodebal.py 置き場 balc.so 出力.jsonl 潜る回数 深さの上限 秒 問題
分枝: 分数の 0-1 列を、0.5 に近い順の上位 10 本から乱数で選び、乱数の側へ (伝播か LP で実行不能・最適値以上なら反対側、両方だめならその回は終わり)。
g = 大域の境界で作る式 (どこでも正しい)、l = ノードの境界で作る式 (その枝だけで正しい) のうち、g を足しきった後にまだ破れるもの。どちらも測ったら外し、次の深さへは根の LP のまま進む。
破れ = (左辺 − 右辺) ÷ 係数の長さ。gain = LP の値の伸び (足しきるまで最大 5 巡)"""
import sys, json, time, random, ctypes as C
from balloop import *
root, so, of, nd, md, tl, name = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), float(sys.argv[6]), sys.argv[7]
s = Inst(root, name); lib = C.CDLL(so); OK = highspy.HighsModelStatus.kOptimal; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(s.pre + "_lp.mps"); h.run(); off = s.h.getLp().offset_; opt = solu()[name]; G0, G1 = s.lb.copy(), s.ub.copy(); val = lambda: h.getInfo().objective_function_value + off
def rnds(k, lo, up):
    """今の LP 解で分離 → 足す、を k 巡。戻り: 1 巡目の (本数, 破れの最大), 巡の後の値 (実行不能なら None), 尽きたか"""
    f = None
    for r in range(k):
        s.lb, s.ub = lo, up; x = np.clip(np.array(h.getSolution().col_value), lo, up); L, _ = sep(lib, s, x, 0, 30); s.lb, s.ub = G0, G1
        w = [float(v @ x[c] - u) / float(np.linalg.norm(v)) for c, v, u, i in L]; f = f or (len(L), max(w, default=0.0))
        if not L: return f, val(), True
        for c, v, u, i in L: h.addRow(-INF, u, len(c), c, v)
        h.run()
        if h.getModelStatus() != OK: return f, None, True
    return f, val(), False
t0 = time.time(); z0 = val(); _, z1, full = rnds(60, G0, G1); m0 = h.getNumRow(); base = h.getBasis(); print(name, "根", z0, "→", z1, "尽きた", full, round(time.time() - t0, 1), "秒", flush=True)
def prop(lo, up, j):
    p = lambda v, t: v.ctypes.data_as(C.POINTER(t)); I, D = C.c_int, C.c_double
    return lib.nprop(s.a["n"], s.a["m"], p(s.csr[0], I), p(s.csr[1], I), p(s.csr[2], D), p(lo, D), p(up, D), p(rl, D), p(ru, D), p(s.ii, C.c_ubyte), int(j))
rl, ru = np.ascontiguousarray(s.rl, float), np.ascontiguousarray(s.ru, float); I0 = np.arange(len(G0), dtype=np.int32)
cut = lambda: h.deleteRows(m0, h.getNumRow() - 1) if h.getNumRow() > m0 else None
t0 = time.time(); out = open(of, "a")
for d in range(nd):
    rnd = random.Random(1000 + d); lo, up = G0.copy(), G1.copy(); h.changeColsBounds(len(lo), np.arange(len(lo), dtype=np.int32), lo, up); h.setBasis(base); h.run(); x = np.array(h.getSolution().col_value)
    for dep in range(1, md + 1):
        F = [j for j in np.flatnonzero(s.bin) if 1e-6 < x[j] < 1 - 1e-6]
        if not F or time.time() - t0 > tl: break
        F.sort(key=lambda j: abs(x[j] - .5)); j = int(rnd.choice(F[:10])); v = rnd.randrange(2); ok = False
        for q in (v, 1 - v):
            l2, u2 = lo.copy(), up.copy(); l2[j] = u2[j] = q      # 普通のソルバーと同じく、先に伝播で境界を締める
            if not prop(l2, u2, j): continue
            h.changeColsBounds(len(lo), I0, l2, u2); h.run()
            if h.getModelStatus() == OK and val() < opt - 1e-6: ok = True; break
        if not ok: break
        lo, up = l2, u2; x = np.array(h.getSolution().col_value); z = val(); B = h.getBasis()
        g, zg, _ = rnds(5, G0, G1); l, zl = (0, 0.0), zg
        if zg is not None: l, zl, _ = rnds(5, lo, up)
        cut(); h.setBasis(B); h.run()
        out.write(json.dumps(dict(p=name, d=d, dep=dep, z=z, g=g, zg=zg, l=l, zl=zl, z1=z1, opt=opt, full=full)) + "\n"); out.flush()
