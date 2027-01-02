"""G1 の照合: 乱数の小さい混合 0-1 問題で、LP 解 (と無作為の箱の中の点) が破る行を作り、(1) HiGHS の MIP の最適値が足しても変わらない (費用を 3 通りに替える)、(2) 整数の点で行が成り立つ。写しの形は最適値だけ。
python3 fuzz1.py 種の始め 件数 [bad] (bad = 右辺をわざと強める負の対照)"""
import sys, random
from try1 import *
def prob(r):
    K = r.randint(2, 5); ng = r.randint(1, 3); nb = r.randint(0, 3); nc = r.randint(1, 3); ni = r.randint(0, 1); n = ng * K + nb + nc + ni; lb = np.zeros(n); ub = np.r_[np.ones(ng * K + nb), [r.choice([5., 10., 20.]) for _ in range(nc)], np.full(ni, 4.)]; I = np.r_[np.ones(ng * K + nb, bool), np.zeros(nc, bool), np.ones(ni, bool)]
    for j in range(ng * K + nb, ng * K + nb + nc):
        if r.random() < .3: lb[j] = -3.
    R = []
    for g in range(ng):
        ne = [r.random() < .2 for _ in range(K)]; row = np.zeros(n); row[g * K:(g + 1) * K] = [-1 if a else 1 for a in ne]; b = 1 - sum(ne); R.append((row, b if r.random() < .6 else -INF, b))
    for _ in range(r.randint(2, 9)):
        row = np.zeros(n); g = r.randrange(ng); T = r.random()
        if T < .5:                                          # z = 1 なら y ≥ a (+ 列)
            k = g * K + r.randrange(K); y = ng * K + nb + r.randrange(nc); a = r.randint(1, 5); row[y] = 1; row[k] = -a; rhs = lb[y]
            if r.random() < .4 and nb: row[ng * K + r.randrange(nb)] = r.randint(-3, 3)
            if r.random() < .3 and nc > 1: q = ng * K + nb + r.randrange(nc); row[q] += r.choice([-1, 1, 2])
            rhs += r.choice([0, 0, -1]); s = r.choice([1, 1, -1]); R.append((s * row, rhs, INF) if s > 0 else (s * row, -INF, -rhs + r.randint(4, 12)))
        elif T < .8: row[g * K:(g + 1) * K] = [r.randint(0, 5) for _ in range(K)]; row[ng * K + nb + r.randrange(nc)] = -r.randint(1, 2); R.append((row, -INF, r.randint(0, 2)))
        else:
            for j in r.sample(range(n), min(n, 4)): row[j] = r.randint(-4, 4)
            R.append((row, -INF, r.randint(0, 6)))
    return dict(A=sp.csc_matrix(np.array([a for a, _, _ in R])), c=np.array([float(r.randint(-5, 5)) for _ in range(n)]), lb=lb, ub=ub, rl=np.array([a for _, a, _ in R], float), ru=np.array([a for _, _, a in R], float), I=I, cn=[f"c{j}" for j in range(n)], rn=[f"r{i}" for i in range(len(R))], off=0., sense=highspy.ObjSense.kMinimize)
def mip(m, h=None):
    h = quiet(mip_rel_gap=0., mip_abs_gap=0.); h.passModel(toh(m)); h.run(); s = h.modelStatusToString(h.getModelStatus()); return s, h.getInfo().objective_function_value, np.array(h.getSolution().col_value)
if __name__ == "__main__":
    a, k = int(sys.argv[1]), int(sys.argv[2]); bad = "bad" in sys.argv; st = collections.Counter(); t0 = time.time()
    for sd in range(a, a + k):
        if time.time() - t0 > 50: break
        r = random.Random(sd); m = prob(r); st['件'] += 1
        for ext in (False, True):
            z, sta, x, _, _ = lp(m)
            if sta != 'Optimal': st['LP なし'] += 1; break
            G = G1(m, 2); G.ext = ext; h = quiet(mip_rel_gap=0., mip_abs_gap=0.); M = dict(m); q = dict(m); q['I'] = np.zeros(len(m['c']), bool); h.passModel(toh(q)); h.run(); nr = 0; rows = []; seen = set()
            for _ in range(6):
                x = np.array(h.getSolution().col_value)[:len(m['c'])]; c = G.cuts(x, time.time() + 5); c = [e for e in c if str(e[:2]) not in seen]; seen |= {str(e[:2]) for e in c}
                if not c: break
                E = [e for e in c if isinstance(e[1], tuple)]; addb(h, G, E, 1e9, [0]); nr += len(c)
                for w, b, _ in [e for e in c if not isinstance(e[1], tuple)]: j = sorted(w); b += (.15 * abs(b) + .1) if bad else 0.; rows.append((w, b)); h.addRow(b, INF, len(j), np.array(j, np.int32), np.array([w[i] for i in j], float))
                h.run()
            if not nr: continue
            st['当たり' + ('写し' if ext else '行')] += 1
            n0 = len(m['c']); N = h.getNumCol()
            for j in range(N): h.changeColIntegrality(j, highspy.HighsVarType.kInteger if j < n0 and m['I'][j] else highspy.HighsVarType.kContinuous)
            for t in range(3):
                c = m['c'] if t == 0 else np.array([float(r.randint(-5, 5)) for _ in range(n0)]); M['c'] = c; s0, v0, x0 = mip(M); h.changeColsCost(n0, np.arange(n0, dtype=np.int32), c); h.run(); s1 = h.modelStatusToString(h.getModelStatus()); v1 = h.getInfo().objective_function_value
                if s0 != s1 or s0 == 'Optimal' and abs(v0 - v1) > 1e-5 * max(1, abs(v0)): st['違い' + ('写し' if ext else '行')] += 1; bad or print(sd, ext, t, s0, v0, s1, v1, flush=True); break
                if s0 == 'Optimal' and any(b - sum(a * x0[j] for j, a in w.items()) > 1e-5 * max(1, abs(b)) for w, b in rows): st['点の破れ'] += 1
    print(dict(st), round(time.time() - t0, 1))
