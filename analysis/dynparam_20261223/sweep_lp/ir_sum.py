"""命令数の計測 (run_ir.py の出力) を、問題ごとに既定との差 (全体の %・LP の %) と道筋の一致で並べる。"""
import json, sys
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"]] = r
arms = sys.argv[2].split(",") if len(sys.argv) > 2 else ["g1h", "g1d", "g2h", "g2d", "g3h", "g3d"]
def path(r):
    x = r["result"]; return (x["nodes"], r["dyncount"].get("lp_iters"), x["objective"], x["bound"])
print("問題 LPの割合% ノード 反復 | " + " ".join(arms) + "  (全体の % / LP の %、* = 道筋が違う)")
for p, d in R.items():
    if "def" not in d: print(p, "def まだ", list(d)); continue
    b = d["def"]; f = b["dyncount"].get("lp_us", 0) / 1e6 / b["result"]["time"]
    o = [p, "%.0f" % (100 * f), str(path(b)[0]), str(path(b)[1]), "|"]
    for a in arms:
        if a not in d: o.append("-"); continue
        if ("btran_us" in d[a]["dyncount"]) != ("btran_us" in b["dyncount"]): o.append("別ビルド"); continue  # 時計の印を足す前後のビルドは比べない
        g = 100 * (d[a]["ir"] / b["ir"] - 1)
        o.append("%+.3f/%+.3f%s" % (g, g / f if f else 0, "" if path(d[a]) == path(b) else "*"))
    print(" ".join(o))

import math
print("\n腕ごと (道筋が同じ問題だけの幾何平均): 腕 問題の数 全体の % LP の % 最小 最大")
ok = lambda d, a: a in d and path(d[a]) == path(d["def"]) and ("btran_us" in d[a]["dyncount"]) == ("btran_us" in d["def"]["dyncount"])
frac = lambda d: d["def"]["dyncount"]["lp_us"] / 1e6 / d["def"]["result"]["time"]
dl = lambda d, a: 100 * math.log(d[a]["ir"] / d["def"]["ir"])
D = [d for d in R.values() if "def" in d]; mean = lambda v: sum(v) / len(v)
for a in arms:
    E = [d for d in D if ok(d, a)]; v = [dl(d, a) for d in E]
    if v: print(a, len(v), "%+.3f %+.3f %+.3f %+.3f" % (mean(v), mean([x / frac(d) for x, d in zip(v, E)]), min(v), max(v)))
if len(sys.argv) <= 2:
    print("\n問題ごとに最良の腕 (既定・半分・2 倍) を選べたとき: 組 問題の数 全体の % LP の %")
    for g in ("g1", "g2", "g3"):
        E = [d for d in D if ok(d, g + "h") or ok(d, g + "d")]; v = [min([0] + [dl(d, g + c) for c in "hd" if ok(d, g + c)]) for d in E]
        print(g, len(v), "%+.3f %+.3f" % (mean(v), mean([x / frac(d) for x, d in zip(v, E)])))
