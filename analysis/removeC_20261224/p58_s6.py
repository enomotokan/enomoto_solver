"""P58 の秒の比 (札 b ÷ 札 a、+10・+1) と 95% の区間、解けた数、目的値の食い違い: python3 p58_s6.py <札a> <札b> res…"""
import json, math, sys
a, b = sys.argv[1:3]; R = {(r["tag"], r["problem"], r["seed"]): r for f in sys.argv[3:] for r in map(json.loads, open(f))}
K = sorted((p, s) for t, p, s in R if t == a and (b, p, s) in R); st = lambda t, k: R[(t, *k)]["result"].get("status"); ob = lambda t, k: R[(t, *k)]["result"].get("objective")
print("組", len(K), "解けた", *(sum(st(t, k) == "optimal" for k in K) for t in (a, b)))
def rat(K, sh):
    L = [math.log((R[(b, *k)]["wall"] + sh) / (R[(a, *k)]["wall"] + sh)) for k in K]; n = len(L); m = sum(L) / n; e = 1.96 * (sum((x - m) ** 2 for x in L) / (n - 1) / n) ** .5
    return f"{math.exp(m):.3f} [{math.exp(m-e):.3f}, {math.exp(m+e):.3f}]"
B = [k for k in K if st(a, k) == st(b, k) == "optimal"]
for sh in (10, 1): print(f"+{sh} 全部", rat(K, sh), "/ 両方解けた", len(B), rat(B, sh))
print("状態の違い", [(k, st(a, k), st(b, k)) for k in K if st(a, k) != st(b, k)])
print("optimal どうしの目的値の食い違い", [(k, ob(a, k), ob(b, k)) for k in B if abs(ob(a, k) - ob(b, k)) > 1e-6 * max(1, abs(ob(a, k)))])
print("その他の状態・警告", {(r["tag"], p): (r["result"].get("status"), r["result"].get("warn")) for (t, p, s), r in R.items() if r["result"].get("status") not in ("optimal", "time_limit") or r["result"].get("warn")})
for k in sorted(K, key=lambda k: -abs(math.log((R[(b, *k)]["wall"] + 1) / (R[(a, *k)]["wall"] + 1))))[:14]: print(k, *(f'{R[(t, *k)]["wall"]} 秒 {R[(t, *k)]["result"].get("nodes")} 節' for t in (a, b)))
for k in K:
    if st(a, k) != "optimal" or st(b, k) != "optimal": print("未解決", k, *((R[(t, *k)]["wall"], ob(t, k), R[(t, *k)]["result"].get("bound")) for t in (a, b)))
