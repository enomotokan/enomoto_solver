"""巡回の対称性を持ち、カットが多く出る問題: 巡回でずらしたナップサックの行 (一般整数の列も混ぜる) と巡回の辺に、非対称な塊をつなぐ。
cygen.py より根のカットと木が大きくなりやすい。python3 cygen2.py 置き場 始め 数"""
import random, sys, highspy
d, a, k = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); INF = highspy.kHighsInf; I = highspy.HighsVarType.kInteger
for s in range(a, a + k):
    g = random.Random(10**6 + s); n = g.randint(12, 36); q = g.choice([1, 1, 2]); gen = g.random() < .25
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    for c in range(q):
        w = g.randint(2, 9)
        for j in range(n): h.addVar(0, 3 if gen else 1); h.changeColCost(c * n + j, -w); h.changeColIntegrality(c * n + j, I)
        for _ in range(g.randint(1, 2)):
            D = sorted(g.sample(range(n), g.randint(4, min(9, n)))); v = [g.randint(3, 19) for _ in D]; b = sum(v) * g.uniform(.35, .7) * (3 if gen else 1)
            for j in range(n):
                t = sorted(((c * n + (j + e) % n), x) for e, x in zip(D, v)); h.addRow(-INF, float(int(b)), len(t), [i for i, _ in t], [x for _, x in t])
        if not gen and g.random() < .6:
            for e in g.sample(range(1, n // 2), g.randint(1, 2)):
                for j in range(n): h.addRow(-INF, 1, 2, [c * n + j, c * n + (j + e) % n], [1, 1])
    b = q * n; m = g.randint(6, 25)
    for j in range(m): h.addVar(0, g.choice([1, 1, 1, 5])); h.changeColCost(b + j, -g.randint(1, 30)); h.changeColIntegrality(b + j, I)
    for _ in range(g.randint(1, 3)):
        ix = sorted(g.sample(range(m), g.randint(3, m))); v = [g.randint(3, 40) for _ in ix]; h.addRow(-INF, sum(v) // 3, len(ix), [b + i for i in ix], v)
    if g.random() < .7:
        for c in range(q):
            ix = list(range(c * n, c * n + n)) + [b + i for i in sorted(g.sample(range(m), 3))]; h.addRow(-INF, n * (3 if gen else 1) // 3 + 2, len(ix), ix, [1] * n + [g.randint(1, 5) for _ in range(3)])
    h.writeModel(f"{d}/cz_{s}.mps")
