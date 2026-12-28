"""cnew.jsonl の表 (切・試しの秒。並べ替え 1 も)。python3 cnewsum.py"""
import json, re
R = {(r["p"], r["suf"]): r for r in map(json.loads, open("cnew.jsonl"))}
def t(p, s): r = R.get((p, s)); return "—" if r is None else f"{r['t']:.1f}" if "optimal" in (r["res"] or "") else "900 超"
def tr(p, s):
    r = R.get((p, s)); L = [x for x in (r or {}).get("L", []) if "left after" in x]
    return "—" if not L else re.search(r": (\w+) \(used", L[0])[1].replace("NotSolved", "負け").replace("Optimal", "勝ち") + " " + (re.search(r"([0-9.]+)s; counts", L[0]) or [0, "?"])[1]
print("| 問題 | 切 | 試し | 試しの単体 (秒) | 切 (並べ替え) | 試し (並べ替え) | 試しの単体 (秒) |\n|---|---|---|---|---|---|---|")
for p in dict.fromkeys(p for p, _ in R): print("|", " | ".join([p, t(p, "off"), t(p, "trial"), tr(p, "trial"), t(p, "off1"), t(p, "trial1"), tr(p, "trial1")]), "|")
for p in dict.fromkeys(p for p, _ in R):
    o = [float(R[p, s]["res"].split()[2]) for s in ("off", "trial", "off1", "trial1") if (p, s) in R and "optimal" in (R[p, s]["res"] or "")]
    if o and max(o) - min(o) > 1e-6 * (1 + abs(o[0])): print("目的値が違う", p, o)
