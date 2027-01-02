"""rootcmp.jsonl の比べ: python3 tab.py 腕 [版] [@used|@hold]。伸び = (腕 − base) ÷ (最適 − base) (最小化の向きにそろえる)。|伸び| が 5% 以上の問題を並べ、数を出す"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; arm = sys.argv[1]; ver = sys.argv[2] if len(sys.argv) > 2 else "v8"; S = json.load(open(D / "sets.json"))[(sys.argv[3] if len(sys.argv) > 3 else "@used")[1:]]
opt = {t[1]: float(t[2]) for t in map(str.split, open(D.parents[0] / "coll2017_20261219/raw/miplib2017-v38.solu")) if len(t) > 2 and t[0] in ("=opt=", "=best=")}
R = {(r["p"], r["arm"]): r for r in map(json.loads, open(D / "rootcmp.jsonl")) if r["ver"] == ver}; up = []; dn = []; n = hit = done = 0; over = []; t = [0., 0.]
for p in S:
    a, b = R.get((p, "base")), R.get((p, arm))
    if not a or not b or p not in opt: continue
    n += 1; hit += b["cuts"] > 0; o = opt[p]; za, zb = a["bound"], b["bound"]; t[0] += a["wall"]; t[1] += b["wall"]
    if za is None or zb is None or abs(za) > 1e19 or abs(zb) > 1e19: continue
    s = 1 if za <= o + 1e-6 * max(1, abs(o)) else -1; g = s * (o - za); tol = 1e-5 * max(1, abs(o))
    if s * (zb - o) > tol: over.append((p, za, zb, o))
    if g <= 1e-4 * max(abs(o), 1e-3): done += 1; continue
    f = s * (zb - za) / g
    if f >= .05: up.append((f, p, za, zb, o, b["cuts"], a["wall"], b["wall"]))
    if f <= -.05: dn.append((f, p, za, zb, o, b["cuts"], a["wall"], b["wall"]))
print(f"{arm} {ver}: 比べた {n} 問 (カットが出た {hit}、base が根で閉じている {done})、5% 以上伸び {len(up)}・下がり {len(dn)}、最適値を越えた {over}、秒の和 {t[0]:.0f} → {t[1]:.0f}")
for L in (sorted(up, reverse=True), sorted(dn)):
    for f, p, za, zb, o, c, w, v in L: print(f"| {p} | {za:.6g} | {zb:.6g} | {o:.6g} | {100 * f:+.0f}% | {c:.0f} | {w}→{v} |")
