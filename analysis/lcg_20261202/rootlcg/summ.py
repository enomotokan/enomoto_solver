"""res.jsonl を問題 × スレッドごとに、種 1〜3 の (終わりの値, 時間) を設定ごとに並べる。"""
import json
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
T = defaultdict(dict)
for l in (D / "res.jsonl").read_text().splitlines():
    r = json.loads(l)
    T[(r["problem"], r["threads"], r["cfg"])][r["seed"]] = r["result"]
def cell(res):
    if res is None:
        return "-"
    o = res.get("objective")
    s = res.get("status")
    t = res.get("time") or 0
    v = "なし" if o is None else f"{o:g}"
    return f"{v}" + (f" ({t:.1f}s)" if s == "optimal" else "")
probs = sorted({k[0] for k in T})
for th in (1, 4):
    print(f"== {th}T")
    for p in probs:
        row = [p]
        for c in ("cf", "cfA", "cfB"):
            d = T.get((p, th, c), {})
            row.append(" / ".join(cell(d.get(s)) for s in (1, 2, 3)))
        print(" | ".join(row))
