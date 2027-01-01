"""前の担当の 4T の記録 (../rootheavy_20261228/lp240_4t.jsonl) のうち、まだ測っていない問題の元の並びの行を res.jsonl に写す (reused を付ける)"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent; A = set((H / "probs236.txt").read_text().split()); F = H / "res.jsonl"; done = {(r["p"], r["arm"]) for r in map(json.loads, open(F)) if r["pm"] == "o"}; n = 0
both = {p for p, _ in done}
with open(F, "a") as o:
    for r in map(json.loads, open(H.parent / "rootheavy_20261228/lp240_4t.jsonl")):
        a = "our" if r["arm"] == "def4" else "hi"
        if r["p"] in A and r["p"] not in both: r.update(arm=a, pm="o", tl=float(r["tl"]), reused="lp240_4t"); r.pop("perm", None); o.write(json.dumps(r, ensure_ascii=False) + "\n"); n += 1
print(n, "行")
