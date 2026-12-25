"""木の中の再スタートの診断の集計。python3 trgsum.py <res_trg.jsonl> <res_tree.jsonl (HiGHS の行)>"""
import json, sys
from collections import defaultdict
from rate import solu
D = defaultdict(dict)
for f, tags in ((sys.argv[1], ("tg_d", "tg_r")), (sys.argv[2], ("tr_h",))):
    for r in map(json.loads, open(f)):
        if r["tag"] in tags: D[r["problem"], r["seed"]][r["tag"]] = r
print("| 種 | 問題 | 下界の g 既定 → 診断 | HiGHS | 解の g 既定 → 診断 | 秒 | ノード |\n|---|---|---|---|---|---|---|")
sg = lambda a, b: 0 if abs(a - b) <= max(1e-6, .01 * max(a, b)) else (1 if b < a else -1)
C = {"下界": [0, 0, 0], "解": [0, 0, 0]}
for (p, s), x in sorted(D.items(), key=lambda t: (t[0][1], t[0][0])):
    if not {"tg_d", "tg_r"} <= set(x): continue
    v = float(solu[p]["value"]); g = lambda t, k: abs(v - float(x[t]["result"][k])) / max(1, abs(v))
    b, o = [(g("tg_d", k), g("tg_r", k)) for k in ("bound", "objective")]
    M = {1: "良", 0: "同", -1: "悪"}
    if p not in ("neos5", "pk1"): C["下界"][1 - sg(*b)] += 1; C["解"][1 - sg(*o)] += 1
    h = f"{g('tr_h', 'bound'):.4g}" if "tr_h" in x else "-"
    print(f"| {s} | {p} | {b[0]:.4g} → {b[1]:.4g} {M[sg(*b)]} | {h} | {o[0]:.4g} → {o[1]:.4g} {M[sg(*o)]} | {x['tg_d']['wall']:.0f} → {x['tg_r']['wall']:.0f} | {x['tg_d']['result']['nodes']} → {x['tg_r']['result']['nodes']} |")
print("\n差のある 6 問 × 2 種の良・同・悪:", C)
