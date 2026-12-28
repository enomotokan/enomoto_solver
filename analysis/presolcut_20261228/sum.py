"""まとめ: python sum.py <結果.jsonl>。組 (種・REORDER) ごとの数と、決着していない・切れた組"""
import json, sys
from collections import Counter
R = {(r["p"], r["seed"], r["reo"]): r for r in map(json.loads, open(sys.argv[1]))}
print("組", len(R), dict(Counter(r["res"] for r in R.values())), "畳んだ", sum("folded" in r for r in R.values()), "並べ直した", sum("reordered" in r for r in R.values()))
for (s, o), c in sorted(Counter((k[1], k[2]) for k in R).items()): print(f"  種{s} REORDER={o}: {c}", dict(Counter(r["res"] for k, r in R.items() if k[1:] == (s, o))))
for k, r in sorted(R.items()):
    if r["res"] not in ("ok", "ok_b", "ok_solved"):
        print(k, r["res"], {x: r.get(x) for x in ("nout_free", "nout_fixed", "a", "a_obj", "opt", "b", "folded", "mapped", "status", "obj", "err", "tail") if r.get(x) is not None}, (r.get("out") or [])[:3])
