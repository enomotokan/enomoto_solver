"""LP だけの分枝限定 (上限の見積もり)。候補: r = 集合詰めの行の和・2 行の交わりの和 (Ryan–Foster)、c = 0-1 の列。どちらも 0.5 に近い順 K 本の両側の LP を解き、積の点数で選ぶ。
毎回はじめから (前処理つきで) 解く。4 並列。候補が全部整数の葉は「残り」。
python3 rfbranch.py MPS 打ち切り値 秒 K r|c 行の最小の長さ"""
import sys, heapq, time, collections, itertools, json
from multiprocessing import Pool
from mlib import *
P, cut, tl, K, mode, ml = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]), sys.argv[5], int(sys.argv[6])
if "/" not in P: P = C + P + ".mps"
h = load(P); a = arrays(h); R = rows_of(a); B = (a["integ"] == 1) & (a["lb"] >= 0) & (a["ub"] <= 1); lp = h.getLp(); lp.integrality_ = []; INF = highspy.kHighsInf
L = [i for i, (c, v) in enumerate(R) if len(c) >= ml and (v == 1).all() and B[c].all() and a["ru"][i] == 1]; Ls = {i: set(R[i][0].tolist()) for i in L}; mem = collections.defaultdict(list)
for i in L:
    for j in R[i][0].tolist(): mem[j].append(i)
def solve(fix):
    ub, lb = a["ub"].copy(), a["lb"].copy(); rl = {}
    for k, v in fix:
        if k[0] == "c": lb[k[1]] = ub[k[1]] = v; continue
        I = Ls[k[1]] if len(k) == 2 else Ls[k[1]] & Ls[k[2]]
        if v == 0: ub[list(I)] = 0
        else:
            for r in k[1:]:
                rl[r] = 1.0
                if len(k) == 3: ub[list(Ls[r] - I)] = 0
    if (lb > ub).any(): return INF, None
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); lp.col_upper_ = ub; lp.col_lower_ = lb; q = a["rl"].copy()
    for r, v in rl.items(): q[r] = v
    lp.row_lower_ = q; g.passModel(lp); g.run(); s = g.modelStatusToString(g.getModelStatus())
    if s != "Optimal": return (INF if "nfeasible" in s else -INF), None
    x = np.array(g.getSolution().col_value); J = np.where(x > 1e-7)[0]; return g.getInfo().objective_function_value, (J, x[J])
def cands(x, fix):
    J, v = x; d = collections.defaultdict(float); F = {k for k, _ in fix}
    if mode == "c": return [(abs(t - .5), ("c", int(j))) for j, t in zip(J, v) if B[j] and 1e-5 < t < 1 - 1e-5]
    for j, t in zip(J.tolist(), v):
        r = mem.get(j, ())
        for i in r: d[("r", i)] += t
        for p in itertools.combinations(sorted(r), 2): d[("r",) + p] += t
    o = {}
    for k, t in d.items():
        if 1e-5 < t < 1 - 1e-5 and k not in F: o.setdefault(round(t, 6), []).append(k)  # 同じ値のものは 2 本まで (同じ列の組の写しを省く)
    return [(abs(t - .5), k) for t, ks in o.items() for k in sorted(ks, key=len)[:2]]
if __name__ == "__main__":
    t0 = time.time(); z, x = solve(()); print("行", len(L), "LP", z, round(time.time() - t0, 1), "s", flush=True); Q = [(z, 0, (), x)]; leaves = []; n = nodes = lps = left = 0; lbl = INF; last = 0; hist = []
    with Pool(4) as pool:
        while Q and time.time() - t0 < tl and Q[0][0] < cut - 1e-6:
            z, _, fix, x = heapq.heappop(Q); nodes += 1; f = sorted(cands(x, fix))[:K]
            if not f: left += 1; lbl = min(lbl, z); leaves.append((z, fix)); continue
            r = pool.map(solve, [fix + ((k, v),) for _, k in f for v in (0, 1)], chunksize=1); lps += len(r); best = max(range(len(f)), key=lambda i: max(1e-6, min(r[2 * i][0], cut) - z) * max(1e-6, min(r[2 * i + 1][0], cut) - z))
            for v in (0, 1):
                q = r[2 * best + v]
                if q[0] < cut - 1e-6: n += 1; heapq.heappush(Q, (q[0], n, fix + ((f[best][1], v),), q[1]))
            if time.time() - last > 20: last = time.time(); print(round(last - t0), "s 節", nodes, "LP", lps, "下界", round(min(lbl, Q[0][0] if Q else cut), 3), "開", len(Q), "残り", left, "深さ", len(fix), flush=True)
    done = not Q or Q[0][0] >= cut - 1e-6; r = dict(p=P.split("/")[-1], mode=mode, K=K, ml=ml, cut=cut, done=done, nodes=nodes, lps=lps, lb=min(cut, lbl, Q[0][0] if Q else cut), left=left, lbleft=lbl if left else None, open=len(Q), t=round(time.time() - t0, 1)); open("rfbranch.jsonl", "a").write(json.dumps(r) + "\n"); print(r)
    if len(sys.argv) > 7:  # 葉を MPS に書く
        for q, (z, fix) in enumerate(leaves):
            g = load(P); ub = a["ub"].copy(); rl = {}
            for k, v in fix:
                if k[0] == "c": continue
                I = Ls[k[1]] if len(k) == 2 else Ls[k[1]] & Ls[k[2]]
                if v == 0: ub[list(I)] = 0
                else:
                    for r_ in k[1:]:
                        g.changeRowBounds(int(r_), 1.0, 1.0)
                        if len(k) == 3: ub[list(Ls[r_] - I)] = 0
            for j in np.where(ub < a["ub"])[0]: g.changeColBounds(int(j), float(a["lb"][j]), 0.0)
            g.writeModel(f"{sys.argv[7]}{q}.mps"); print("葉", q, "LP", z, "自由な列", int((ub > 0).sum()), "固定", len(fix), fix)
