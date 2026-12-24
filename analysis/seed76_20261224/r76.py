"""種 76 を解き、目的値と、元の問題での破れ (整数を丸めた後、絶対値・行の許容 1e-6+1e-9|rhs| の比) を出す"""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import lp_fuzz_wide as w
s = int(sys.argv[1]) if len(sys.argv) > 1 else 76
p = w.gen(s, True)
for _ in range(int(os.environ.get("REP", "2"))):
    st, o, x = w.ours(p)
    if not x: print(st, o); continue
    lo, up, it, c, rows = p; y = [float(round(v)) if i else v for v, i in zip(x, it)]
    V = max((max(l - a, a - u, 0) / (1e-6 + 1e-9 * abs(l if a < l else u)), max(l - a, a - u, 0), i) for i, (r, l, u) in enumerate(rows) for a in [sum(v * y[j] for j, v in r)])
    print(st, repr(o), "破れ/許容 %.3f 絶対 %.3g 行 %d" % V, "整数の丸め %.2g" % max(abs(a - b) for a, b in zip(x, y)))
