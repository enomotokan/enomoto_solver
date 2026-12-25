"""sf16 の 4T の秒の比 (21 個 ÷ 20 個、問題ごとに種をならした幾何平均と 95% の区間): python3 y4_s6.py  (種 2・3 は res_y.jsonl、種 1 は前の土台の res_w.jsonl から同じ問題だけ)"""
import json, math
R = {(r["tag"][1:], r["problem"], r["seed"]): r for f in ("res_y.jsonl", "res_w.jsonl") for r in map(json.loads, open(f)) if r["problem"] != "s250r10"}
P = sorted({k[1] for k in R if k[2] == 2}); st = lambda t, p, s: R[t, p, s]["result"]["status"]
def rat(S, sh, Q=P):
    L = [sum(math.log((R["21", p, s]["wall"] + sh) / (R["20", p, s]["wall"] + sh)) for s in S) / len(S) for p in Q]; n = len(L); m = sum(L) / n; e = 1.96 * (sum((x - m) ** 2 for x in L) / (n - 1) / n) ** .5
    return f"{math.exp(m):.3f} [{math.exp(m-e):.3f}, {math.exp(m+e):.3f}]"
for S in ((2,), (3,), (2, 3), (1, 2, 3)): print("種", S, len(P), "問 +10", rat(S, 10), "+1", rat(S, 1), "解けた", *(sum(st(t, p, s) == "optimal" for p in P for s in S) for t in ("20", "21")))
print("状態の違い", [(p, s, st("20", p, s), st("21", p, s)) for p in P for s in (2, 3) if st("20", p, s) != st("21", p, s)])
print("目的値の食い違い", [(p, s) for p in P for s in (2, 3) if st("20", p, s) == st("21", p, s) == "optimal" and abs(R["20", p, s]["result"]["objective"] - R["21", p, s]["result"]["objective"]) > 1e-6 * max(1, abs(R["20", p, s]["result"]["objective"]))])
for p in P: print(p, *(f'{R["20", p, s]["wall"]}→{R["21", p, s]["wall"]}' for s in (1, 2, 3)), f'{math.exp(sum(math.log((R["21", p, s]["wall"] + 1) / (R["20", p, s]["wall"] + 1)) for s in (2, 3)) / 2):.2f}')
