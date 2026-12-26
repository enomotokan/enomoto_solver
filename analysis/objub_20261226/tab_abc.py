"""TICKPAR=abc まとめ (vabc) と札なし (v0) の比べ。python3 tab_abc.py <結果.jsonl>。比は (秒+10) の比、区間は問題ごとの平均の対数の t 区間 (95%)。"""
import json, math, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
from collections import defaultdict
R = {(r["tag"], r["problem"], r["seed"]): r for r in map(json.loads, open(sys.argv[1]))}
TQ = {4: 2.776, 9: 2.262, 13: 2.160, 14: 2.145}
def ci(L):
    n = len(L); m = sum(L) / n; h = TQ.get(n - 1, 2.0) * math.sqrt(sum((x - m) ** 2 for x in L) / (n - 1) / n)
    return "%.3f [%.3f, %.3f]" % tuple(math.exp(v) for v in (m, m - h, m + h))
def f(x):
    if x["status"] == "optimal": return f"{x['time']:.1f}"
    o, b = x.get("objective"), x.get("bound")
    if o is None or b is None or math.isnan(float(o)) or math.isinf(float(o)): return f"{x['status']}(解なし)"
    return f"切({100 * abs(o - b) / max(1e-9, abs(o)):.2f}%)"
obj = defaultdict(list)
for (t, p, s), r in R.items():
    if r["result"].get("status") == "optimal": obj[p].append(r["result"]["objective"])
print("本数", len(R), "目的値の食い違い", [p for p, v in obj.items() if max(v) - min(v) > 1e-5 * max(1, abs(v[0]))], "おかしな終わり", [k for k, r in R.items() if r["result"].get("status") not in ("optimal", "time_limit")])
P = list(dict.fromkeys(p for _, p, _ in R)); SS = sorted({s for *_, s in R}); L = defaultdict(list); S = [0, 0]
print("\n| 問題 | 札なし | abc | 比 | 節の比 |\n|---|---|---|---|---|")
for p in P:
    prs = [(s, R["v0_4t", p, s]["result"], R["vabc_4t", p, s]["result"]) for s in SS if ("v0_4t", p, s) in R and ("vabc_4t", p, s) in R]
    if not prs: continue
    g = {s: math.log((b["time"] + 10) / (a["time"] + 10)) for s, a, b in prs}
    for s, v in g.items(): L[s].append(v)
    L["全部"].append(sum(g.values()) / len(g)); n = sum(math.log((b["nodes"] + 10) / (a["nodes"] + 10)) for _, a, b in prs) / len(prs)
    S[0] += sum(a["status"] == "optimal" for _, a, _ in prs); S[1] += sum(b["status"] == "optimal" for *_, b in prs)
    print(f"| {p} | {'・'.join(f(a) for _, a, _ in prs)} | {'・'.join(f(b) for *_, b in prs)} | {math.exp(L['全部'][-1]):.2f} | {math.exp(n):.2f} |")
print()
for k, v in L.items():
    if k != "全部": print(f"種 {k}: {len(v)} 問 {ci(v)}")
print(f"全部: {len(L['全部'])} 問 {ci(L['全部'])}、解けた数 {S[0]} → {S[1]}")
