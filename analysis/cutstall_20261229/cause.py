"""1 つ目の表: python3 cause.py → res_cause.jsonl の最初のループを、腕ごとに種 1〜3 で並べる。
埋めた割合 = (下界 − 既定) / (足して回した側 − 既定)。同じ手間で = 腕の下界が既定の終わりの値を越えるまで・足した側に届くまでの手間の秒 (1e9 で割った手間)。"""
import json, statistics as st
from collections import defaultdict
REF = {"neos-1456979": 169.0, "co-100": 1109698.242}
R = defaultdict(dict)
for r in map(json.loads, open("res_cause.jsonl")):
    if r["tl"] == "600" and r["loops"]: R[r["p"], r["arm"]][r["seed"]] = r["loops"][0]
for p, ref in REF.items():
    d = {s: l["stop"]["obj1"] for s, l in R[p, "D"].items()}
    print(f"\n{p} (足して回した側 {ref:g})\n\n| 腕 | 下界 (種 1・2・3) | 埋めた割合の中央値 | 止まった理由・巡数 | 手間 (秒の数え) |\n|---|---|---|---|---|")
    for (q, arm), L in R.items():
        if q != p: continue
        S = sorted(L); f = [(L[s]["stop"]["obj1"] - d[s]) / (ref - d[s]) for s in S if s in d]
        print(f"| {arm} | {'・'.join(f'{L[s]['stop']['obj1']:.8g}' for s in S)} | {st.median(f):.0%} | {'・'.join(L[s]['stop']['reason'] + ' ' + str(L[s]['stop']['rounds']) for s in S)} | {'・'.join(f'{L[s]['stop']['tk_loop'] / 1e9:.1f}' for s in S)} |")
