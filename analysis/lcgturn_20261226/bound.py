"""LCG に割合 r を必ず残す形の机上の見積り (def.jsonl)。python3 bound.py [all] (all = 「LCG: Closed」の行がある走は、最後の番が当たりでなくても閉じた側に入れる)
得 (楽観): LCG が閉じた走は、閉じるまでの手間が S/r に縮む (LCG の仕事の量は変わらず、いつ始めてもよいとする)。閉じた後は変わらない。
無駄 (下限): 閉じない走は、LCG の割合 s が r より小さければ全体が (1-s)/(1-r) 倍。時間切れの走は 1 とおく (どちらにも数えない)。"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
D = {}
for l in open(Path(__file__).with_name("def.jsonl")): d = json.loads(l); D[d["p"], d["seed"]] = d
P58 = {l.split()[0] for l in open(Path(__file__).parents[1] / "lightprobe_20261226/p58.txt") if l.strip()}
def closed(d): T = d["turns"]; return bool(d["lcg_closed"]) and d["status"] in ("optimal", "infeasible") and bool(T) and (T[-1]["hit"] or "all" in sys.argv)
print("| r | 閉じた走 (木か根で 1 秒以上) の比 | 閉じない・解けた走の比 | P58 の比 | 損得なしに要る、LCG の閉じの割合 |\n|---|---|---|---|---|")
for r in (.05, .1, .2, 1 / 3, .5):
    A, B, G = [], [], defaultdict(list)
    for (p, s), d in D.items():
        T, w = d["turns"], d["secs"]; x = 1.0
        if d["status"] in ("optimal", "infeasible") and w >= 1:
            S = T[-1]["S"] if T else 0; el = T[-1]["at"] if T else 0
            if closed(d): x = (w - max(0, el - S / r)) / w if el > S / r and S > 0 else 1.0; A.append(x)
            else: x = max(1, (1 - S / w) / (1 - r)); B.append(x)
        if p in P58: G[p].append(math.log((x * w + 1) / (w + 1)) if w else 0)
    g = lambda v: math.exp(sum(map(math.log, v)) / len(v)); a, b = g(A), g(B); q = math.log(b) / (math.log(b) - math.log(a)) if a < 1 else float("nan")
    print(f"| {r:.2f} | {a:.3f} ({len(A)}) | {b:.3f} ({len(B)}) | {math.exp(sum(sum(v) / len(v) for v in G.values()) / len(G)):.3f} | {q:.2f} |")
