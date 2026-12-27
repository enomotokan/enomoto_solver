"""pair.py の結果の表: python3 sum_pair.py 結果.jsonl 基準 比べる腕"""
import json, math, random, sys
R = {}; [R.setdefault((r["arm"], r["problem"]), []).append(r) for r in map(json.loads, open(sys.argv[1]))]; a, b = sys.argv[2:4]
P = [p for (k, p) in R if k == a and (b, p) in R]
def ci(x):
    if not x: return "-"
    rng = random.Random(1); n = len(x); z = sorted(sum(rng.choices(x, k=n)) / n for _ in range(10000)); return "%.3f [%.3f, %.3f] (%d)" % (*(math.exp(t) for t in (sum(x) / n, z[250], z[9749])), n)
mn = lambda k, p, f: min(r[f] or 0 for r in R[k, p]); bad = []
for p in P:
    sg = {json.dumps(r["sig"]) for r in R[a, p]}, {json.dumps(r["sig"]) for r in R[b, p]}
    if len(sg[0] | sg[1]) > 1: bad.append((p, "前どうしも違う" if len(sg[0]) > 1 else "前は同じ", [r["status"] for r in R[a, p] + R[b, p]]))
print("道筋の違い:", *(bad or ["なし"]), sep="\n  ")
V = {"×1": lambda p: "__" not in p, "q1・q2": lambda p: "__q" in p, "全部": lambda p: True}
print(f"\n{b} ÷ {a} (回の最小どうし)\n\n| 組 | 全体 | 探り | 対称の細分 | FOLD | 根の LP |\n|---|---|---|---|---|---|")
for n, g in V.items():
    print(f"| {n} | " + " | ".join(ci([math.log(mn(b, p, f) / mn(a, p, f)) for p in P if g(p) and mn(a, p, f) > (0.05 if f != "time" else 0) and mn(b, p, f) > 0]) for f in ("time", "probe", "sym", "fold", "rootlp")) + " |")
print("\n| 問題 | " + f"{a} 秒 | {b} 秒 | 比 | {a} 探り | {b} 探り |\n|---|---|---|---|---|---|")
for p in P: print(f"| {p} | {mn(a, p, 'time'):.2f} | {mn(b, p, 'time'):.2f} | {mn(b, p, 'time') / mn(a, p, 'time'):.3f} | {mn(a, p, 'probe'):.2f} | {mn(b, p, 'probe'):.2f} |")
