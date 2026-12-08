"""cmp.jsonl (cmp.sh の出力) を問題ごとにまとめる: 普通のプロービングの成果のうち LCG のプロービングの手でも出た割合・手間。
python3 analysis/probefuse_20261207/summ.py [cmp.jsonl]"""
import json, sys
f = sys.argv[1] if len(sys.argv) > 1 else "analysis/probefuse_20261207/cmp.jsonl"
K = ["0-1", "整数", "連続"]
tot = {}
def add(d, k, v):
    d[k] = d.get(k, 0) + v
rows = []
for l in open(f):
    x = json.loads(l)
    s = {}
    calls = 0
    for c in x["cmp"]:
        if "normal" not in c or c.get("bins", 0) == 0:
            continue
        calls += 1
        nm, lc, b = c["normal"], c["lcg"], c["both"]
        for i in range(3):
            add(s, "nb%d" % i, nm["bounds"][i]); add(s, "bb%d" % i, b["bounds"][i]); add(s, "lb%d" % i, lc["bounds_only"][i])
            add(s, "ni%d" % i, nm["implied"][i])
            if "implied" in b:
                add(s, "bi%d" % i, b["implied"][i])
        for k in ("edges", "equiv"):
            add(s, "n" + k, nm[k]); add(s, "l" + k, lc[k]); add(s, "b" + k, b[k])
        add(s, "nsecs", nm["secs"]); add(s, "lsecs", lc["secs"]); add(s, "ibe", b["implied_bin_as_edge"])
        add(s, "linf", int(lc["infeasible"]))
    for k, v in s.items():
        add(tot, k, v)
    rows.append((x["problem"], x["status"], calls, s))
pct = lambda a, b: "-" if b == 0 else "%.0f%%" % (100.0 * a / b)
print("| 問題 | 回 | 普通の秒 | LCG の秒 | 0-1 の固定 (LCG でも) | 整数の締め (LCG でも) | 連続の締め (LCG でも) | LCG だけの締め | 組 普通 / LCG / 両方 | 同値 普通 / LCG / 両方 | implied 整数の相手 (LCG でも) | implied 連続の相手 (LCG でも) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for p, st, calls, s in rows:
    g = lambda k: s.get(k, 0)
    if calls == 0:
        print("| %s | 0 | | | | | | | | | | |" % p); continue
    print("| %s | %d | %.2f | %.2f | %d (%s) | %d (%s) | %d (%s) | %d | %d / %d / %d | %d / %d / %d | %d (%s) | %d (%s) |" % (
        p, calls, g("nsecs"), g("lsecs"), g("nb0"), pct(g("bb0"), g("nb0")), g("nb1"), pct(g("bb1"), g("nb1")), g("nb2"), pct(g("bb2"), g("nb2")),
        g("lb0") + g("lb1"), g("nedges"), g("ledges"), g("bedges"), g("nequiv"), g("lequiv"), g("bequiv"), g("ni1"), pct(g("bi1"), g("ni1")), g("ni2"), pct(g("bi2"), g("ni2"))))
g = lambda k: tot.get(k, 0)
print()
print("合計: 普通 %.1f 秒・LCG %.1f 秒" % (g("nsecs"), g("lsecs")))
print("- 0-1 の固定 %d のうち LCG でも %s、整数の締め %d のうち %s、連続の締め %d のうち %s、LCG だけの締め %d" % (
    g("nb0"), pct(g("bb0"), g("nb0")), g("nb1"), pct(g("bb1"), g("nb1")), g("nb2"), pct(g("bb2"), g("nb2")), g("lb0") + g("lb1")))
print("- 組 %d のうち LCG でも %s (LCG は %d)、同値 %d のうち %s (LCG は %d)" % (g("nedges"), pct(g("bedges"), g("nedges")), g("ledges"), g("nequiv"), pct(g("bequiv"), g("nequiv")), g("lequiv")))
print("- implied_bounds: 相手 0-1 %d (うち LCG の組で表せる %d)・整数 %d (うち LCG でも %s)・連続 %d (うち LCG でも %s)" % (g("ni0"), g("ibe"), g("ni1"), pct(g("bi1"), g("ni1")), g("ni2"), pct(g("bi2"), g("ni2"))))
