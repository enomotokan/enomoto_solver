"""巡回の対称性 (orbitope にならない) を持つ問題: 循環グラフの安定集合・被覆・充填に、非対称な別の塊と連結の行を足す。
目的の刻みで根の固定が一部の軌道だけに出るようにする。python3 cygen.py 置き場 始め 数"""
import random, sys, highspy
d, a, k = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); INF = highspy.kHighsInf
for s in range(a, a + k):
    g = random.Random(s); n = g.randint(15, 45); q = g.choice([1, 1, 2, 3]); ty = g.choice(["stab", "cover", "pack3"])
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    sg = 1 if ty == "cover" else -1
    for c in range(q):
        w = g.randint(2, 6) if g.random() < .5 else 3
        for j in range(n): h.addVar(0, 1)
        for j in range(n): h.changeColCost(c * n + j, sg * w); h.changeColIntegrality(c * n + j, highspy.HighsVarType.kInteger)
        D = sorted(g.sample(range(1, n // 2), g.randint(2, 4)))
        for j in range(n):
            if ty == "stab":
                for e in D: h.addRow(-INF, 1, 2, [c * n + j, c * n + (j + e) % n], [1, 1])
            else:
                ix = sorted({c * n + (j + e) % n for e in [0] + D}); h.addRow(*((1, INF) if ty == "cover" else (-INF, g.choice([1, 2]) if False else 1)), len(ix), ix, [1] * len(ix))
    b = q * n; m = g.randint(5, 25)
    for j in range(m): h.addVar(0, g.choice([1, 1, 1, 4])); h.changeColCost(b + j, -g.randint(1, 30)); h.changeColIntegrality(b + j, highspy.HighsVarType.kInteger)
    for _ in range(g.randint(1, 3)):
        ix = sorted(g.sample(range(m), g.randint(3, m))); v = [g.randint(3, 40) for _ in ix]; h.addRow(-INF, sum(v) // 3, len(ix), [b + i for i in ix], v)
    if g.random() < .6:  # 連結: 塊の全部の和と非対称の列
        ix = list(range(n)) + [b + i for i in sorted(g.sample(range(m), 3))]; h.addRow(-INF, n // 2 + 1, len(ix), ix, [1] * n + [g.randint(1, 5) for _ in range(3)])
    h.writeModel(f"{d}/cy_{s}.mps")
