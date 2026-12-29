"""p58.py の出力のまとめ: python3 ratio.py 出力.jsonl 版A 版B。(秒 + 10) の比の幾何平均と、問題の抜き直し 1 万回の 95% の幅"""
import json, math, random, sys
R = {tuple(d[:2]): d for d in map(json.loads, open(sys.argv[1]))}; A, B = sys.argv[2:4]; P = sorted({k[0] for k in R if (k[0], A) in R and (k[0], B) in R})
ok = lambda d: d[2] == "optimal"; t = lambda d: d[3] if ok(d) and d[3] is not None else 60.0
L = [math.log((t(R[p, B]) + 10) / (t(R[p, A]) + 10)) for p in P]; g = random.Random(1); b = sorted(sum(g.choices(L, k=len(L))) / len(L) for _ in range(10000))
print(f"{len(P)} 問、解けた数 {sum(ok(R[p, A]) for p in P)} → {sum(ok(R[p, B]) for p in P)}、比 {math.exp(sum(L) / len(L)):.4f} (95% {math.exp(b[249]):.4f}〜{math.exp(b[9749]):.4f})")
for p in P:
    a, c = R[p, A], R[p, B]
    if ok(a) != ok(c) or abs(t(a) - t(c)) > 0.2 * (t(a) + 2): print("  動いた", p, a[2:4], a[5], "→", c[2:4], c[5])
    if ok(a) and ok(c) and abs(a[4] - c[4]) > 1e-6 * (1 + abs(a[4])): print("  値が違う", p, a[4], c[4])
    for d in (a, c):
        if d[6] > 63: print("  制限時間を越えた", p, d[1], d[6])
