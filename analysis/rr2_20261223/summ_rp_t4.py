"""RSTPREV の 4T・300 秒、6 問 (turia・swath1・eil33-2・mas74・nubu・h80x6320d) × 種 1〜3 のまとめ (HEQ1、2026-12-23)。python3 summ_rp_t4.py
入力: 種 1 は res_rp_t4_s1.jsonl (def・r・WS・WSr、918c5545f) と res_rp_nr_t4_s1.jsonl (nr・WSnr、918c5545f + rstprev_and.patch。4 問だけ)。
種 2・3 は res_rp_t4_s{2,3}_Gzxc.jsonl (Gzxc。種 2 の nubu・h80x6320d の 4 腕と turia の def は当てる前、ほかは当てた作業木)。
比は組ごとの sg10 (秒 + 10 の幾何平均 − 10) の比。両方の腕がある組だけで比べる。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in ("res_rp_t4_s1.jsonl", "res_rp_nr_t4_s1.jsonl", "res_rp_t4_s2_Gzxc.jsonl", "res_rp_t4_s3_Gzxc.jsonl"):
    for r in map(json.loads, open(D / f)):
        R[(r["problem"], r["seed"], r["tag"][3:-3])] = r["result"]
P = ["neos-4413714-turia", "swath1", "eil33-2", "mas74", "neos-3083819-nubu", "h80x6320d"]
A = ["def", "r", "nr", "WS", "WSr", "WSnr"]
bad = [p for p in P if len({round(v["objective"], 4) for k, v in R.items() if k[0] == p and v["status"] == "optimal"}) > 1]
print("落ち", [k for k, v in R.items() if k[0] in P and v["status"] not in ("optimal", "time_limit", "infeasible")], "食い違い", bad)
print("| 問題 | 種 | " + " | ".join(A) + " |\n|---|---|" + "---|" * len(A))
cell = lambda k: (f"{R[k]['time']:.1f}" + ("" if R[k]["status"] == "optimal" else " (時間切れ)")) if k in R else "-"
for p in P:
    for s in (1, 2, 3):
        print(f"| {p} | {s} | " + " | ".join(cell((p, s, a)) for a in A) + " |")
sg = lambda xs: math.exp(sum(math.log(x + 10) for x in xs) / len(xs)) - 10
print()
for a, b in (("nr", "def"), ("WS", "def"), ("WSnr", "def"), ("WSnr", "WS"), ("r", "def"), ("WSr", "WS")):
    pr = [(p, s) for p in P for s in (1, 2, 3) if (p, s, a) in R and (p, s, b) in R]
    x, y = sg([R[p, s, a]["time"] for p, s in pr]), sg([R[p, s, b]["time"] for p, s in pr])
    print(f"{a}/{b}: {len(pr)} 組  sg10 {y:.2f} → {x:.2f} (比 {x / y:.3f})")
