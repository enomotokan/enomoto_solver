# RR2FIX=WSh (9.5 節の (a)) の計測の集計 (HEAD5 の依頼 2026-12-24、JCST): python3 summ_wsh.py [結果.jsonl ...] (既定は種 1〜3 の res_wsh_JCST.jsonl と種 4・5 の res_wsh_s45_GGo5.jsonl)
# 比は (t+10) の幾何平均。区間は種の log 比の t 区間 (95%)。「同じ道筋」は状態とノード数が同じ組。
import json, math, sys, os
from collections import defaultdict
D = os.path.dirname(os.path.abspath(__file__))
fns = sys.argv[1:] or [os.path.join(D, f) for f in ("res_wsh_JCST.jsonl", "res_wsh_s45_GGo5.jsonl")]
R = {}
for l in (l for fn in fns if os.path.exists(fn) for l in open(fn)):
    r = json.loads(l); R[(r["problem"], r["threads"], r["seed"], r["tag"].split("_")[1])] = r["result"]
Q = {2: 12.71, 3: 4.30, 4: 3.18, 5: 2.78, 6: 2.57, 7: 2.45, 8: 2.36, 9: 2.31, 10: 2.26}
def ci(v):
    n = len(v); m = sum(v) / n
    if n < 2: return f"{math.exp(m):.3f}"
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)); h = Q.get(n, 2.0) * sd / math.sqrt(n)
    return f"{math.exp(m):.3f} [{math.exp(m - h):.2f}, {math.exp(m + h):.2f}]"
bad = [k for k, x in R.items() if x["status"] not in ("optimal", "time_limit")]
print("落ちた走:", bad or "なし")
obj = defaultdict(set)
for k, x in R.items():
    if x["status"] == "optimal": obj[k[0]].add(round(x["objective"], 5))
print("目的値の食い違い:", {p: v for p, v in obj.items() if len(v) > 1} or "なし")
print("\n| 問題 | T | 組 | WSh / WS | WS / =0 | WSh / =0 | WSh と =0 が同じ道筋 | WSh と WS が同じ道筋 | 秒 (WS / WSh / =0、種ごと) |\n|---|---|---|---|---|---|---|---|---|")
tot = defaultdict(list)
for p in sorted({k[0] for k in R}):
    for t in (1, 4):
        ss = [s for s in range(1, 11) if all((p, t, s, a) in R for a in ("WS", "WSh", "0"))]
        if not ss: continue
        lr = lambda a, b: [math.log((R[(p, t, s, a)]["time"] + 10) / (R[(p, t, s, b)]["time"] + 10)) for s in ss]
        same = lambda a, b: sum(R[(p, t, s, a)]["nodes"] == R[(p, t, s, b)]["nodes"] and R[(p, t, s, a)]["status"] == R[(p, t, s, b)]["status"] for s in ss)
        for k, (a, b) in {"hW": ("WSh", "WS"), "W0": ("WS", "0"), "h0": ("WSh", "0")}.items(): tot[(t, k)] += lr(a, b)
        sec = "; ".join("/".join(f"{R[(p, t, s, a)]['time']:.0f}{'' if R[(p, t, s, a)]['status'] == 'optimal' else '*'}" for a in ("WS", "WSh", "0")) for s in ss)
        print(f"| {p} | {t} | {len(ss)} | {ci(lr('WSh', 'WS'))} | {ci(lr('WS', '0'))} | {ci(lr('WSh', '0'))} | {same('WSh', '0')} | {same('WSh', 'WS')} | {sec} |")
print("\n8 問まとめ (問題・種の組を全部並べた幾何平均と区間):\n")
for t in (1, 4):
    if tot[(t, "hW")]: print(f"- {t}T ({len(tot[(t, 'hW')])} 組): WSh / WS {ci(tot[(t, 'hW')])}、WS / =0 {ci(tot[(t, 'W0')])}、WSh / =0 {ci(tot[(t, 'h0')])}")
print("\n(* は時間切れ)")
