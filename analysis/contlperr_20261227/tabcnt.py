"""count.py の結果の集計: python3 tabcnt.py <結果.jsonl>…"""
import json, sys
from collections import Counter
for f in sys.argv[1:]:
    R = [json.loads(l) for l in open(f)]; c, i, a, fr = Counter(), Counter(), Counter(), Counter()
    for r in R: c.update(r["contlp"]); i.update(r["imp"]); a.update(r["arm"]); fr[r["first"]] += 1
    print(f"== {f}: {len(R)} 問、contlp を呼んだ問題 {sum(bool(r['contlp']) for r in R)}、状態", dict(Counter(r["status"] for r in R)))
    print("  contlp の結果", dict(c)); print("  Optimal の中身", dict(i)); print("  印の見る所 (回数)", dict(a)); print("  最初に印が立った訳 (問題数)", dict(fr))
    print("  合図でない Error (LPERR_REAL):", sum(r["nreal"] for r in R), [(r["p"], r["nreal"], r["real"][:1]) for r in R if r["nreal"]])
    for r in R:
        if r["contlp"].get("Error") or r["arm"].get("cancelled"): print("   ", r["p"], "P58" if r["p58"] else "", r["status"], "contlp", r["contlp"], "印", r["arm"], "最初", r["first"])
