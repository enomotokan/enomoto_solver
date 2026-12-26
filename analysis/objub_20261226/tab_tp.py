"""res_tp.jsonl の集計。python3 tab_tp.py [結果.jsonl]。TICKPAR の a・b・c を札なし (utp0) と同じ問題・種で比べる。
比は (秒+10) の比の幾何平均。区間は問題ごとの平均の対数の t 区間 (95%)。"""
import json, math, sys
from collections import defaultdict
T = {1: 12.71, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365}
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else "res_tp.jsonl"):
    r = json.loads(l); R[r["tag"], r["problem"], r["seed"]] = r
obj = defaultdict(set)
for (t, p, s), r in R.items():
    if r["result"].get("status") == "optimal": obj[p].add(round(r["result"]["objective"], 4))
print("最適と言った目的値", {p: sorted(v) for p, v in obj.items()})
def gap(x):
    o, b = x.get("objective"), x.get("bound")
    return float("nan") if o is None or b is None else 100 * abs(o - b) / max(1e-9, abs(o))
def f(x): return f"{x['time']:.1f}" if x["status"] == "optimal" else "切(解なし)" if math.isnan(gap(x)) else f"切({gap(x):.2f}%)"
for c in "abc":
    print(f"\n### {c}\n\n| 問題 | 札なし 種1・2・3 | {c} 種1・2・3 | (秒+10) の比 | 節の比 | 解けた数 |\n|---|---|---|---|---|---|")
    ps = list(dict.fromkeys(p for t, p, s in R if t == f"utp{c}_4t")); L = []; S = [0, 0]
    for p in ps:
        ss = [s for s in range(1, 9) if (f"utp{c}_4t", p, s) in R and ("utp0_4t", p, s) in R]
        A = [R["utp0_4t", p, s]["result"] for s in ss]; B = [R[f"utp{c}_4t", p, s]["result"] for s in ss]
        g = sum(math.log((b["time"] + 10) / (a["time"] + 10)) for a, b in zip(A, B)) / len(ss); L.append(g)
        n = math.exp(sum(math.log((b["nodes"] + 10) / (a["nodes"] + 10)) for a, b in zip(A, B)) / len(ss))
        k = [sum(x["status"] == "optimal" for x in X) for X in (A, B)]; S = [S[0] + k[0], S[1] + k[1]]
        print(f"| {p} | {'・'.join(map(f, A))} | {'・'.join(map(f, B))} | {math.exp(g):.2f} | {n:.2f} | {k[0]} → {k[1]} |")
    m = sum(L) / len(L); sd = math.sqrt(sum((x - m) ** 2 for x in L) / (len(L) - 1)); h = T.get(len(L) - 1, 2.0) * sd / math.sqrt(len(L))
    print(f"\n{len(L)} 問の比 {math.exp(m):.3f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}]、解けた数 {S[0]} → {S[1]}")
