"""秒の比 (札 b ÷ 札 a) の問題ごとの幾何平均と 95% の区間: python3 rat_s6.py <札a> <札b> <問題> <種の下> <種の上> res…"""
import json, math, sys
a, b, p, lo, hi = sys.argv[1:6]; R = {(r["tag"], r["seed"]): r for f in sys.argv[6:] for r in map(json.loads, open(f)) if r["problem"] == p and int(lo) <= r["seed"] <= int(hi)}
S = sorted(s for t, s in R if t == a and (b, s) in R); L = [math.log(R[b, s]["wall"] / R[a, s]["wall"]) for s in S]; n = len(L); m = sum(L) / n; e = 1.96 * (sum((x - m) ** 2 for x in L) / (n - 1) / n) ** .5
tr = lambda t: sum((R[t, s]["result"].get("nodes") or 0) > 0 for s in S)
print(p, f"種 {n} 個", f"{math.exp(m):.3f} [{math.exp(m-e):.3f}, {math.exp(m+e):.3f}]", f"木まで進んだ数 {tr(a)} → {tr(b)}", "秒の平均", *(round(sum(R[t, s]["wall"] for s in S) / n, 1) for t in (a, b)))
