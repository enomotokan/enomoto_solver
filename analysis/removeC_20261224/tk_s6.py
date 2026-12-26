"""手間の比 (札 b ÷ 札 a、1T、解けたどうし、問題ごとに種をならした幾何平均と 95% の区間): python3 tk_s6.py <札a> <札b> <種の下> <種の上> res…"""
import gzip, json, math, re, sys
a, b, lo, hi = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); R = {(r["tag"], r["problem"], r["seed"]): r["result"]["status"] for f in sys.argv[5:] for r in map(json.loads, open(f)) if lo <= r["seed"] <= hi}
def tk(k): m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"logs/{k[0]}_{k[1]}_s{k[2]}.log.gz", "rt").read(), re.M); return int(m[-1]) if m else 0
D = {}
for t, p, s in R:
    if t == a and R[a, p, s] == R.get((b, p, s)) == "optimal" and tk((a, p, s)) and tk((b, p, s)): D.setdefault(p, []).append(math.log(tk((b, p, s)) / tk((a, p, s))))
def ci(X): n = len(X); m = sum(X) / n; e = 1.96 * (sum((x - m) ** 2 for x in X) / (n - 1) / n) ** .5; return f"{n} 問 {math.exp(m):.3f} [{math.exp(m-e):.3f}, {math.exp(m+e):.3f}]"
print("種", lo, "〜", hi, "全部", ci([sum(v) / len(v) for v in D.values()]), "解けた", *(sum(v == "optimal" for k, v in R.items() if k[0] == t) for t in (a, b)))
print("状態の違い", [(p, s, R[t, p, s], R[b, p, s]) for t, p, s in R if t == a and (b, p, s) in R and R[a, p, s] != R[b, p, s]]); print(*(f"{p} {math.exp(sum(v) / len(v)):.2f}({len(v)})" for p, v in sorted(D.items(), key=lambda x: -sum(x[1]) / len(x[1]))))
