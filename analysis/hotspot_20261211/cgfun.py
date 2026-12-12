"""cachegrind の出力 (cachegrind.out) を関数ごとにまとめる (cg_annotate を通さず直接読む)。
python cgfun.py 問題.cg [上位の数] → 命令の多い順に: 命令の割合、L1 データのミス / 千命令、最終段のミス / 千命令、
条件分岐の予測失敗 / 千命令、条件分岐の予測失敗率、間接分岐の予測失敗率。記号の名前は dem.py で短くする"""
import re, sys
from collections import defaultdict
from dem import name

path = sys.argv[1]; k = int(sys.argv[2]) if len(sys.argv) > 2 else 25
ev, cur, acc = None, None, defaultdict(lambda: None)
fn = None
tot = None
for l in open(path, errors="replace"):
    if l.startswith("events:"):
        ev = l.split()[1:]; continue
    if l.startswith("fn="):
        fn = l[3:].strip(); continue
    if l.startswith("summary:") or l.startswith("totals:"):
        tot = list(map(int, l.split()[1:])); continue
    if fn and l[:1].isdigit():
        p = l.split()
        v = list(map(int, p[1:])) + [0] * (len(ev) - len(p) + 1)
        a = acc[fn]
        acc[fn] = v if a is None else [x + y for x, y in zip(a, v)]
ix = {e: i for i, e in enumerate(ev)}
agg = defaultdict(lambda: [0] * len(ev))
for f, v in acc.items():
    n = name(f)
    agg[n] = [x + y for x, y in zip(agg[n], v)]
T = sum(v[ix["Ir"]] for v in agg.values())
def g(v, e): return v[ix[e]] if e in ix else 0
print(f"命令の総数 {T/1e9:.2f} 億×10 = {T:,}")
print("| 関数 | 命令 % | D1 ミス/千命令 | LL ミス/千命令 | 条件分岐の予測失敗/千命令 | 条件の失敗率 | 間接の失敗率 |")
print("|---|---|---|---|---|---|---|")
for n, v in sorted(agg.items(), key=lambda x: -x[1][ix["Ir"]])[:k]:
    ir = v[ix["Ir"]]; d1 = g(v, "D1mr") + g(v, "D1mw"); ll = g(v, "DLmr") + g(v, "DLmw")
    bc, bcm, bi, bim = g(v, "Bc"), g(v, "Bcm"), g(v, "Bi"), g(v, "Bim")
    print(f"| `{re.sub(r"<_core::simplex::mip_lp::TwoStageLp>", "", n)[-70:]}` | {100*ir/T:.1f} | {1000*d1/ir:.1f} | {1000*ll/ir:.2f} | {1000*bcm/ir:.1f} | {100*bcm/max(bc,1):.1f}% | {100*bim/max(bi,1):.0f}% |")
