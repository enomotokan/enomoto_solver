"""残りの隙間の表: python3 tabg.py <jsonl> [元の腕]。隙間 = |最適 (solu) − 下界| ÷ max(1, |最適|)。解けた走は 0"""
import json, sys; from pathlib import Path
H = Path(__file__).resolve().parent; O = {}
for l in open(H.parent / "coll2017_20261219/raw/miplib2017-v38.solu"):
    t = l.split()
    if len(t) > 2 and t[0] in ("=opt=", "=best="): O[t[1]] = float(t[2])
R = {(r["p"], r["q"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}; b = sys.argv[2] if len(sys.argv) > 2 else "def"; A = list(dict.fromkeys(a for *_, a in R))
def v(r): return "解 %.0f" % r["time"] if r["status"] == "optimal" else "-" if r.get("bound") is None or r["p"] not in O else "%.5f" % (abs(O[r["p"]] - r["bound"]) / max(1, abs(O[r["p"]])))
def z(r): return "なし" if r.get("objective") is None else "%.4f" % (abs(r["objective"] - O[r["p"]]) / max(1, abs(O[r["p"]]))) if r["p"] in O else "?"
for p, q in dict.fromkeys((p, q) for p, q, _ in R):
    if sum((p, q, a) in R for a in A) > 1: print(p, q, *(f"| {a} 下 {v(R[p, q, a])} 解 {z(R[p, q, a])}" for a in A if (p, q, a) in R))
