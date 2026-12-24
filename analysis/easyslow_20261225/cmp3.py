"""当方と HiGHS の 1T を種ごとに並べる: python3 cmp3.py 当方の結果.jsonl ... -- HiGHS の結果.jsonl。比は (秒+10) の相乗平均 (打ち切りはその秒のまま数える)"""
import json, math, sys
k = sys.argv.index("--"); A = {}; H = {}
for f in sys.argv[1:k]:
    for r in map(json.loads, open(f)):
        if r["tag"] == "on" and r["threads"] == 1: A[r["problem"], r["seed"]] = r["result"]
for r in map(json.loads, open(sys.argv[k + 1])): H[r["problem"], r["seed"]] = r["result"]
R = []
for p in sorted({p for p, _ in H}):
    S = [s for s in (1, 2, 3) if (p, s) in H and (p, s) in A]
    a = [A[p, s]["time"] for s in S]; h = [H[p, s]["time"] for s in S]
    R.append((math.exp(sum(math.log(max(x, .01) / max(y, .01)) for x, y in zip(a, h)) / len(S)), math.exp(sum(math.log((x + 10) / (y + 10)) for x, y in zip(a, h)) / len(S)), p, S, a, h, [A[p, s]["nodes"] for s in S], [H[p, s]["nodes"] for s in S], [H[p, s]["status"] for s in S]))
print("| 問題 | 種 | 当方 秒 | HiGHS 秒 | 秒の比 | (秒+10) の比 | ノード 当方 / HiGHS |\n|---|---|---|---|---|---|---|")
for c, d, p, S, a, h, na, nh, st in sorted(R, reverse=True):
    hh = " / ".join(f"{y:.1f}" + ("切" if "imit" in t else "") for y, t in zip(h, st))
    print(f"| {p} | {','.join(map(str, S))} | {' / '.join(f'{x:.1f}' for x in a)} | {hh} | {c:.2f} | {d:.2f} | {'・'.join(map(str, na))} / {'・'.join(map(str, nh))} |")
