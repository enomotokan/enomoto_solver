"""前処理後の大きさを並べる: python3 size.py [all]。当方 = ../../structheur_20261218/class.jsonl の kind=pre (12-18 の版)、COPT・HiGHS・Optverse = publog.json。all: 240 問の列の比 (各ソルバー / 当方) の中央値も。"""
import json, re, statistics, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P = json.load(open(D / "publog.json")); C = {(r["problem"], r["kind"]): r for r in map(json.loads, open(D.parents[1] / "structheur_20261218" / "class.jsonl"))}
def sz(s):
    if not s: return None
    a, b = re.search(r"(\d+) rows", s), re.search(r"(\d+) col", s); return (int(a[1]), int(b[1])) if a and b else None
W = [l.split("|")[1].strip() for l in open(D / "cmp.txt")][2:]
print("| 問題 | 元 行×列 | 当方 | COPT | HiGHS | Optverse |\n|" + "---|" * 6)
f = lambda t: "—" if not t else f"{t[0]}×{t[1]}"
def row(p):
    g = lambda k: (C[p, k]["m"], C[p, k]["n"]) if (p, k) in C and "m" in C[p, k] else None
    return [g("orig"), g("pre"), *(sz(P.get(p, {}).get(s, {}).get("pre")) for s in ("copt", "highs", "optverse"))]
for p in W: print(f"| {p} | " + " | ".join(map(f, row(p))) + " |")
if "all" in sys.argv:
    for k, n in ((2, "COPT"), (3, "HiGHS"), (4, "Optverse")):
        v = sorted((r[k][1] / r[1][1], p) for p in P if (r := row(p))[1] and r[k] and r[1][1]); print(n, "列の比 (相手 / 当方) 中央値", round(statistics.median(x for x, _ in v), 3), "半分以下:", [(p, round(x, 2)) for x, p in v if x <= 0.5])
