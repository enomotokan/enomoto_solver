"""狙いの 11 問の、analysis/ の全部の *.jsonl にある既定の走 (4T・600 秒、環境変数なし、版と台はばらばら) の下界と上限の幅: python spread.py"""
import collections, glob, json
from pathlib import Path
P = "academictimetablesmall brazil3 neos-5107597-kakapo traininstance2 proteindesign121hz512p9 splice1k1 neos-3216931-puriri neos-2746589-doon ns1644855 map10 map16715-04".split()
D = collections.defaultdict(set)
for g in glob.glob(str(Path(__file__).resolve().parents[1] / "**/*.jsonl"), recursive=True):
    for l in open(g, errors="replace"):
        if not any(f'"{p}"' in l for p in P): continue
        try: r = json.loads(l)
        except ValueError: continue
        if not isinstance(r, dict): continue
        q = r["result"] if isinstance(r.get("result"), dict) else r; p = r.get("problem") or r.get("name")
        if p in P and r.get("threads") == 4 and (r.get("tl") or r.get("time_limit")) == 600 and q.get("bound") is not None and (r.get("tag") or r.get("arm") or r.get("solver")) in ("def", "ours", "base") and not r.get("env"):
            D[p].add((r.get("seed"), q.get("objective"), round(q["bound"], 2), g.split("analysis/")[1].split("/")[0]))
for p in P:
    v = D[p]; b = sorted(x[2] for x in v); o = sorted(x[1] for x in v if x[1] is not None)
    print(f"{p}: {len(v)} 走 | 下界 {b} | 上限 {[round(x, 1) for x in o]}")
