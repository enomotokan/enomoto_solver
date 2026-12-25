"""count.jsonl から、=1 と =0 でクリーク行の拡張の数えが違う問題を挙げる。python3 diff.py"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for r in map(json.loads, open(D / "count.jsonl")): R.setdefault(r["problem"], {})[r["covered"]] = r
bad = [p for p, v in R.items() if len(v) < 2 or v["1"]["pre"] is None or v["0"]["pre"] is None]
print("問題", len(R), "欠け・前処理の秒なし", bad)
n_same_ext = 0
print("問題 | P58 | 拡張した行 =1/=0 | 足した非零 =1/=0 | 消した行(重複+支配) =1/=0 | 含まれる行 | 拡張の秒 =1/=0 | 含まれる行の拡張の秒 | 前処理の秒 =1/=0 | 縮約同じ")
rows = []
for p, v in R.items():
    if p in bad: continue
    a, b = v["1"], v["0"]
    if a["ext"] == b["ext"] or [x[:5] for x in a["ext"]] == [x[:5] for x in b["ext"]]:
        n_same_ext += 1
        if a["hash"] != b["hash"]: print("拡張は同じで縮約が違う", p)
        continue
    s = lambda e, i: sum(x[i] for x in e)
    cov = a["cov"]
    rows.append((p, a["p58"], s(a["ext"], 0), s(b["ext"], 0), s(a["ext"], 1), s(b["ext"], 1), s(a["ext"], 3) + s(a["ext"], 4), s(b["ext"], 3) + s(b["ext"], 4),
                 sum(c[1] + c[4] for c in cov), s(a["ext"], 5), s(b["ext"], 5), sum(c[6] for c in cov), a["pre"], b["pre"], a["hash"] == b["hash"]))
for r in rows: print(" | ".join(str(round(x, 2)) if isinstance(x, float) else str(x) for x in r))
print("拡張が同じ", n_same_ext, "違う", len(rows), "(P58", sum(r[1] for r in rows), ")")
