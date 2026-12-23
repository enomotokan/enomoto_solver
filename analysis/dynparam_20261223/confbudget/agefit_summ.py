"""試作 AGEFIT の比べ (res_agefit.jsonl) の表: python3 agefit_summ.py
問題 × 腕 (fdef / f500 / fnew) ごとに、種ごとの「状態 秒 (最適で終わったとき) か 間隙 % (時間切れ)」・ノード数・池の伝播の秒。"""
import json, re, collections
from pathlib import Path
D = Path(__file__).resolve().parent
R = collections.defaultdict(dict)
for l in open(D / "res_agefit.jsonl"):
    r = json.loads(l); R[(r["problem"], r["arm"])][r["seed"]] = r
def cell(r):
    x = r["result"]; st = x.get("status")
    pool = next((float(m[1]) for d in r.get("deep", []) for m in [re.search(r"clause pool propagation ([0-9.]+)s", d)] if m), None)
    if st == "optimal":
        a = f"{x['time']:.1f}s"
    else:
        o, b = x.get("objective"), x.get("bound")
        a = f"gap {100*abs(o-b)/max(1e-9,abs(o)):.2f}%" if o is not None and b is not None else st
    return f"{a} {x.get('nodes')}n p{pool:.1f}" if pool is not None else f"{a} {x.get('nodes')}n"
probs = sorted({p for p, _ in R}, key=lambda p: list(dict.fromkeys(p for p, _ in R)).index(p))
print("| 問題 | 腕 | 種 1 | 種 2 | 種 3 |"); print("|---|---|---|---|---|")
for p in probs:
    for a in ("fdef", "f500", "fnew"):
        if (p, a) in R:
            print(f"| {p} | {a} | " + " | ".join(cell(R[(p, a)][s]) if s in R[(p, a)] else "" for s in (1, 2, 3)) + " |")
