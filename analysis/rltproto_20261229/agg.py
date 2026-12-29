"""ab.py の結果の集計: python3 agg.py 結果.jsonl... : 問題ごとに 既定/RLT の秒 (時間切れは *) と、スレッドごとの秒の比の幾何平均 (1 秒のずらし)・使えたカットの本数。"""
import json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for f in sys.argv[1:]:
    for l in (D / f).read_text().splitlines():
        r = json.loads(l); r["src"] = Path(f).stem; R.setdefault((r["problem"], r["th"], r["perm"]), {})[r["arm"]] = r
G = {}
for (n, th, q), d in sorted(R.items()):
    if len(d) < 2: continue
    a, b = d["0"], next(v for k, v in d.items() if k != "0")
    s = lambda r: f"{r.get('time', -1):7.1f}{'' if r['status'] == 'optimal' else '*'}"
    same = a.get("nodes") == b.get("nodes") and a.get("bound") == b.get("bound") and a.get("objective") == b.get("objective")
    x = (b["time"] + 1) / (a["time"] + 1); G.setdefault(th, []).append((x, same, a["time"], b["time"]))
    bad = a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 2e-4 * max(1, abs(a["objective"]))
    print(f"{n:22s} {th}T q{q} {s(a)} {s(b)}  x{x:.2f} nodes {a.get('nodes')} {b.get('nodes')}{'  同じ道筋' if same else ''}{'  解が違う!' if bad else ''}")
for th, v in G.items():
    gm = lambda w: math.exp(sum(math.log(x[0]) for x in w) / len(w)) if w else float("nan")
    w = [x for x in v if not x[1]]
    print(f"{th}T: {len(v)} 組 比 {gm(v):.3f} / 道筋の変わった {len(w)} 組 比 {gm(w):.3f}  合計秒 {sum(x[2] for x in v):.0f} → {sum(x[3] for x in v):.0f}  1.2 倍以上遅い {sum(x[0]>1.2 for x in v)} 速い {sum(x[0]<1/1.2 for x in v)}")
