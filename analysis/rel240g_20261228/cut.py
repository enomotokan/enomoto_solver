"""分担の切り直し (層別): python cut.py [分担の数=8] → shards.json。前回の 4T の解けた形の数・4T と 1T の比・4T と 1T の時間が分担の間でそろうように、
plan.plan の割り方から始めて 2 問の入れ替えを、ばらつきの和が減らなくなるまで繰り返す (乱数は種 1 で決まる)。分担の中は時間の大きい順でなく、混ぜた順 (途中で切れても偏らないように)。"""
import json, random, sys
import plan, strat
K = int(sys.argv[1]) if len(sys.argv) > 1 else 8; P = plan.P; n = len(P) // K; assert n * K == len(P)
F = {}
for p in P:
    k, r4, _ = strat.cls(p); r1 = strat.cls(p, 1)[1]; F[p] = [float(k == x) * 1.0 for x in "両EH無"] + [r4 * 2, r1 * 2, plan.est(p, 4) * 6, plan.est(p, 1) * 6]
m = [sum(F[p][i] for p in P) / K for i in range(8)]; rnd = random.Random(1)
Q = sorted(P, key=lambda p: (strat.cls(p)[0], strat.cls(p)[1])); S = [Q[i::K] for i in range(K)]; T = [[sum(F[p][i] for p in s) for i in range(8)] for s in S]
dev = lambda t: sum((a - b) ** 2 for a, b in zip(t, m))  # noqa: E731
for _ in range(400000):
    a, b = rnd.sample(range(K), 2); i, j = rnd.randrange(n), rnd.randrange(n); p, q = S[a][i], S[b][j]
    ta = [x - u + v for x, u, v in zip(T[a], F[p], F[q])]; tb = [x + u - v for x, u, v in zip(T[b], F[p], F[q])]
    if dev(ta) + dev(tb) < dev(T[a]) + dev(T[b]) - 1e-12: S[a][i], S[b][j], T[a], T[b] = q, p, ta, tb
for s in S: rnd.shuffle(s)
(strat.D / "shards.json").write_text(json.dumps(S, ensure_ascii=False) + "\n")
