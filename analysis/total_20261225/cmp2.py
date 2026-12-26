#!/usr/bin/env python3
"""neos5 4T・mas74 1T の旧と先端を種ごとに比べる。秒は (秒+10)、比は種で引き直す bootstrap 95%。ログから反復/LP・最良解の時刻も出す。
使い方: python3 cmp2.py"""
import gzip, json, math, random, re
from pathlib import Path
D = Path(__file__).resolve().parent
def ci(v):
    random.seed(1); n = len(v); b = sorted(sum(random.choices(v, k=n)) / n for _ in range(20000))
    return "%.3f [%.3f, %.3f]" % tuple(math.exp(x) for x in (sum(v) / n, b[500], b[19499]))
def lg(p, a, s, th, tl):
    t = gzip.open(D / "logs" / f"{p}_{a}_s{s}_t{th}{'' if tl == 300 else f'_{tl}'}.log.gz", "rt").read()
    m = re.findall(r"node diag: nodes (\d+) node LPs (\d+) mean rows ([\d.]+) iters (\d+)", t)
    return tuple(sum(int(x[i]) for x in m) for i in (0, 1, 3)) if m else (0, 0, 0)
if __name__ == "__main__":
    for p, th, tl, f, sets in (("neos5", 4, 300, "res_total.jsonl", ((2, 8), (8, 16), (2, 16))), ("mas74", 1, 600, "res_total600.jsonl", ((1, 6), (6, 11), (1, 11)))):
        r = {(x["s"], x["a"]): x["result"] for x in map(json.loads, open(D / f)) if x["p"] == p and x["th"] == th and x["a"] in ("old", "tip")}
        print(p, f"{th}T"); L = {}
        for s in sorted({k[0] for k in r}):
            if (s, "tip") not in r or (s, "old") not in r: continue
            o, t = r[s, "old"], r[s, "tip"]; L[s] = {a: lg(p, a, s, th, tl) for a in ("old", "tip")}
            print(s, *(f"{a} {x['status']} {x['time']:.1f}s n={x['nodes']} it/LP={L[s][a][2] / max(1, L[s][a][1]):.2f} LP/節={L[s][a][1] / max(1, L[s][a][0]):.3f} obj={x['objective']:.6g} |" for a, x in (("old", o), ("tip", t))))
        for lo, hi in sets:
            S = [s for s in L if lo <= s < hi]
            print(f"種 {lo}〜{hi - 1}: 秒", ci([math.log((r[s, 'tip']['time'] + 10) / (r[s, 'old']['time'] + 10)) for s in S]), "節", ci([math.log(r[s, 'tip']['nodes'] / r[s, 'old']['nodes']) for s in S]),
                  "反復/LP", ci([math.log((L[s]['tip'][2] / L[s]['tip'][1]) / (L[s]['old'][2] / L[s]['old'][1])) for s in S]))
