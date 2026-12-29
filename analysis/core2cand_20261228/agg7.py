"""7 問の比べの集計: python agg7.py res3.jsonl [基準の腕 def]。(秒+10) の比 (問題ごとに並び・種の対数平均)、役の使った秒。"""
import collections, gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ref = sys.argv[2] if len(sys.argv) > 2 else "def"
R = {(r["problem"], r["seed"], r["tag"]): r for r in map(json.loads, open(D / sys.argv[1]))}
PRE = "" if sys.argv[1] == "res3.jsonl" else Path(sys.argv[1]).stem + "_"
tags = [t for t in dict.fromkeys(k[2] for k in R) if t != ref]; T = lambda r: r["result"]["time"] + 10
def used(p, s, t, r):
    x = gzip.open(D / "logs" / f"{PRE}{t}_{p}_s{s}_t{r['threads']}_{r['tl']:g}.log.gz", "rt", errors="replace").read()
    e = re.findall(r"CORE2: end \(([\d.]+)s\) used ([\d.]+)s", x); return float(e[-1][1]) if e else 0.0
A = collections.defaultdict(lambda: collections.defaultdict(list))
for p, s in sorted({k[:2] for k in R}):
    r0 = R[p, s, ref]; row = [f"{r0['result']['time']:.1f}"]
    for t in tags:
        r = R[p, s, t]; A[t][p.removesuffix("_q1")].append(math.log(T(r) / T(r0))); row.append(f"{r['result']['time']:.1f}({used(p, s, t, r):.1f}){'' if r['result']['status'] == 'optimal' else '*'}")
    print(f"{p:16s} s{s} {ref} {row[0]:>6s} ", "  ".join(f"{t} {x:>12s}" for t, x in zip(tags, row[1:])))
for t in tags:
    g = {p: sum(v) / len(v) for p, v in A[t].items()}
    print(t, "全体", round(math.exp(sum(g.values()) / len(g)), 3), {p: round(math.exp(v), 2) for p, v in g.items()})
