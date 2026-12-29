"""形 (b): 行き先から枝 T 本までだけ分けた LP の値と秒。python depth.py 問題 向き(1|-1) 上限秒"""
import sys; from fsplit import *
p, s, tl = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]); h, a, R, sw, NN = scan(p); T, last, t0 = 1, None, time.time(); print(p, s, "元", lpval(h)[0])
while time.time() - t0 < tl:
    Ps = plans(a, R, sw, NN, s, T); nc = ncol(Ps)
    if nc == last: break
    last = nc
    if Ps: g = extended(h, a, Ps); g.setOptionValue("time_limit", tl); g.run(); print(p, s, "T", T, "列", nc, "行", g.getNumRow() - a["m"], "LP", round(g.getInfo().objective_function_value, 3), g.modelStatusToString(g.getModelStatus()), round(g.getRunTime(), 2), flush=True)
    T *= 2
