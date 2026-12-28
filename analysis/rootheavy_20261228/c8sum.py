"""c8.jsonl の表: python3 c8sum.py"""
import json
R = {(r["p"], r["suf"]): r for r in map(json.loads, open("c8.jsonl"))}
def t(p, s): r = R.get((p, s)); return "—" if r is None else f"{r['t']:.1f}" if "optimal" in (r["res"] or "") else "900 超"
print("| 問題 | 切 | 試し | 切 (並べ替え) | 試し (並べ替え) | 途中の基底から |\n|---|---|---|---|---|---|")
for p in dict.fromkeys(p for p, _ in R): print("|", " | ".join([p] + [t(p, s) for s in ("off", "trial", "off1", "trial1", "fin")]), "|")
