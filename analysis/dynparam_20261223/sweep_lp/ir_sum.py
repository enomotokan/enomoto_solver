"""命令数の計測 (run_ir.py の出力) を、問題ごとに既定との差 (全体の %・LP の %) と道筋の一致で並べる。"""
import json, sys
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"]] = r
arms = ["g1h", "g1d", "g2h", "g2d", "g3h", "g3d"]
def path(r):
    x = r["result"]; return (x["nodes"], r["dyncount"].get("lp_iters"), x["objective"], x["bound"])
print("問題 LPの割合% ノード 反復 | " + " ".join(arms) + "  (全体の % / LP の %、* = 道筋が違う)")
for p, d in R.items():
    if "def" not in d: print(p, "def まだ", list(d)); continue
    b = d["def"]; f = b["dyncount"].get("lp_us", 0) / 1e6 / b["result"]["time"]
    o = [p, "%.0f" % (100 * f), str(path(b)[0]), str(path(b)[1]), "|"]
    for a in arms:
        if a not in d: o.append("-"); continue
        g = 100 * (d[a]["ir"] / b["ir"] - 1)
        o.append("%+.3f/%+.3f%s" % (g, g / f if f else 0, "" if path(d[a]) == path(b) else "*"))
    print(" ".join(o))
