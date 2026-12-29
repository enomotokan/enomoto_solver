"""1 節の証明の確かめ: 乱数の範囲・等式の行 (整数列 5 本まで + 連続列 1 本) で、2 つの形の前後の整数の実行可能性が同じかを総当たり。python brute.py [件数] [種]。
等式で当てはまった行は、当てはまった列のどの値でも行を満たせないか、片方の値に固定されることも見る。連続列の範囲は区間の交わりで、すべて分数で比べる"""
import itertools, random, sys
from rc import *
N, g = int(sys.argv[1]) if len(sys.argv) > 1 else 4000, random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 0); bad = hit = strict = eqh = 0
for _ in range(N):
    nb = g.randint(1, 5); big = g.choice([1, 1, 10**3, 10**6]); lb = [float(g.randint(-1, 1)) for _ in range(nb)] + [-g.randint(0, 8) / 4]; ub = [l + g.choice([1, 1, 1, 2, 3]) for l in lb[:-1]] + [lb[-1] + g.randint(0, 12) / 4]
    v = np.array([float(g.choice([-1, 1]) * g.randint(1, 12) * g.choice([1, big])) for _ in range(nb)] + [float(g.choice([-1, 1, 2]))]); a = dict(lb=np.array(lb), ub=np.array(ub), integ=np.array([1] * nb + [0])); c = np.arange(nb + 1); ok = width(a, True)
    mid = sum(x * g.choice([l, u]) for x, l, u in zip(v, lb, ub)); L = float(round(mid - g.choice([0, 2, 8, 20, big]))); U = L if g.random() < 0.2 else L + g.choice([1, 5, 15, 40, big])
    zU, zL = z_of(a, c, v, L, U); f1 = []
    if max(zU, zL) > 0: f1.append([tighten(a, c, v, L, U, max(zU, zL), ok)])
    if zU > 0 and zL > 0: f1.append([tighten(a, c, v, -np.inf, U, zU, ok), tighten(a, c, v, L, np.inf, zL, ok)])
    def feas(rows, y):
        lo, hi = F(lb[-1]), F(ub[-1])
        for r, l, u, *_ in rows:
            s = sum(F(q) * F(t) for q, t in zip(r, y)); w = F(r[-1]); b = [(F(l) - s) / w if l > -np.inf else None, (F(u) - s) / w if u < np.inf else None]
            if w < 0: b.reverse()
            if b[0] is not None: lo = max(lo, b[0])
            if b[1] is not None: hi = min(hi, b[1])
        return (lo, hi) if lo <= hi else None
    pts = list(itertools.product(*[range(int(l), int(u) + 1) for l, u in zip(lb[:-1], ub[:-1])])); base = [feas([(v, L, U)], y) for y in pts]
    if any(r[3] for q in f1 for r in q):
        if L == U: eqh += 1; js = [j for j in range(nb) if abs(v[j]) > float(min(z for z in (zU, zL)))]; strict += all(len({y[j] for y, b in zip(pts, base) if b}) <= 1 for j in js)
        else: hit += 1
    for q in f1: bad += [feas(q, y) for y in pts] != base
print(f"{N} 件: 範囲の行で当てはまり {hit}、等式で当てはまり {eqh} (うち当てはまる列がどれも固定 {strict})、食い違い {bad}")
