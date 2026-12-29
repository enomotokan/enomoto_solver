"""bench.jsonl のまとめ: python benchsum.py 出力.jsonl 基準の腕 → 問題・スレッドごとの秒 (種 1〜3・q1・q2 の順) と幾何平均の比 (時間切れは上限の秒で数える)"""
import json, sys, math, collections
T = collections.defaultdict(dict); A = []
for r in map(json.loads, open(sys.argv[1])):
    T[r["p"], r["th"]].setdefault(r["cond"], {})[r["arm"]] = r
    if r["arm"] not in A: A.append(r["arm"])
base = sys.argv[2]; A = [base] + [a for a in A if a != base]; tot = collections.defaultdict(list)
ok = lambda r: r["status"] in ("optimal", "infeasible")
print("| 問題 | T | " + " | ".join(A) + " | " + " | ".join(f"{a}/{base}" for a in A[1:]) + " |\n|" + "---|" * (2 * len(A) + 1))
for (p, t), C in T.items():
    C = {c: v for c, v in C.items() if all(a in v for a in A)}
    if not C: continue
    s = lambda r: r["time"] if ok(r) else max(r["time"], r["tl"])
    q = {a: [math.log(s(C[c][a]) / s(C[c][base])) for c in C] for a in A}
    for a in A[1:]: tot[a, t].append(sum(q[a]) / len(q[a]))
    print(f"| {p} | {t} | " + " | ".join("・".join(f"{s(C[c][a]):.1f}" if ok(C[c][a]) else "切れ" for c in C) for a in A) + " | " + " | ".join(f"{math.exp(sum(q[a]) / len(q[a])):.2f}" for a in A[1:]) + " |")
for k, v in tot.items(): print(k, "問題ごとの比の幾何平均", round(math.exp(sum(v) / len(v)), 3), len(v))
