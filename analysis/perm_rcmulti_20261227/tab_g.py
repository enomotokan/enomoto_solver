"""RRPERM の診断の表。python3 tab_g.py 札 [問題...]"""
import gzip, json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; tag = sys.argv[1]
A = defaultdict(lambda: [0, 0, 0, 0.0, 0, 0])
for f in sorted((D / "logs").glob(f"{tag}_*.log.gz")):
    p = f.name[len(tag) + 1:].split("_s1")[0]
    if sys.argv[2:] and p.split("__")[0] not in sys.argv[2:]: continue
    for l in gzip.open(f, "rt"):
        if not l.startswith("RRPERM {"): continue
        r = json.loads(l[7:].replace("inf", "Infinity"))
        if "-v" not in sys.argv: pass
        a = A[p, r["kind"]]; a[0] += r["n"]; a[1] += r["hit"]; a[2] += r["better"]; a[3] += r["n"] * r["ms"]; a[4] += 1; a[5] += r["better"] > 0
        if len(sys.argv) > 2: print(p, r["round"], r["kind"], f'{r["hit"]}/{r["n"]} better {r["better"]} best {r["best"]} med {r["med"]} u {r["u"]} free {r["free"]} sup {r["support"]} fix {r["fix_now"]}->{r["fix_best"]} {r["ms"]}ms {r["mticks"]}Mt key {r["key_ms"]}ms')
for (p, k), a in A.items(): print(f"| {p} | {k} | 試し {a[0]} | 解 {a[1]/a[0]:.3f} | 良くなる解 {a[2]/a[0]:.4f} | 当たったラウンド {a[5]}/{a[4]} | {a[3]/a[0]:.2f} ms |")
