"""行の列を GUB (Σx<=1 か =1 の行) の組に分け、2 つの組の間の階段クリークのカットを LP のループで足して、根の LP がどれだけ上がるかを見る。
- 行 Σ a x <= b (= は両向き)。組 g の最小の寄与 m_g (その GUB が =1 で全部の列がこの行に入っていれば min a、でなければ min(0, min a))、u = a - m_g >= 0、余裕 S = b - Σ m_g。
  2 つの組 g・h とその値 t について {i∈g: u_i >= t} ∪ {j∈h: u_j > S - t} は同時に 2 つ 1 になれないので、和 <= 1。
- 整数・連続の列 I が等式 I = Σ a x + c (x は 0-1 で組に分かれる) と書かれていれば、I を含むほかの行にこれを入れてから同じことをする (符号の列)。
python3 gubpair.py 秒 問題 ... → gubpair.jsonl"""
import sys, collections, json, time, os
from mlib import *
E = 1e-6
def run(p, tl):
    t0 = time.time(); h = load(p); a = arrays(h); n, m = a["n"], a["m"]
    if len(a["v"]) > 6e6: return dict(p=p, st="big")
    sg = -1.0 if a["sense"] == highspy.ObjSense.kMaximize else 1.0
    B = (a["integ"] == 1) & (a["lb"] > -1e-9) & (a["ub"] < 1 + 1e-9); R = rows_of(a); rl, ru, lb, ub = a["rl"], a["ru"], a["lb"], a["ub"]
    gu = []; mem = collections.defaultdict(list)  # GUB の行 (否定の列は使わない)
    for i, (c, v) in enumerate(R):
        if len(c) >= 2 and B[c].all():
            q = v[0]
            if (v == q).all() and ((q > 0 and abs(ru[i] / q - 1) < 1e-9) or (q < 0 and abs(rl[i] / q - 1) < 1e-9)):
                e = abs(rl[i] / q - 1) < 1e-9 and abs(ru[i] / q - 1) < 1e-9; k = len(gu); gu.append((e, len(c), c))
                for j in c.tolist(): mem[j].append(k)
    def groups(cs, vs):
        """[(等式で全部入りか, 列, 係数)]。いちばん多くの列を持つ GUB から取る"""
        rest = dict(zip(cs, vs)); G = []; cset = np.array(cs); cnt = collections.Counter()
        for j in cs: cnt.update(mem.get(j, ()))
        for k, _ in cnt.most_common(40):
            J = [j for j in rest if k in mem[j]] if len(rest) < 2000 else [j for j in rest if k in set(mem[j])]
            if len(J) < 2: continue
            w = [rest.pop(j) for j in J]
            if len(J) < gu[k][1] and gu[k][1] < 50000:  # 行にない GUB の列は係数 0 で組に入れる (ほかの組の列はその組に任せる)
                X = np.setdiff1d(gu[k][2], cset, assume_unique=False); J = np.concatenate([J, X]); w = np.concatenate([w, np.zeros(len(X))])
            G.append((gu[k][0] and len(J) == gu[k][1], np.array(J, dtype=np.int64), np.array(w, dtype=float)))
            if not rest: break
        for j, v in rest.items(): G.append((False, np.array([j]), np.array([v])))
        return G
    gubrow = np.zeros(m, bool)
    defs = {}; uses = collections.defaultdict(list)
    for i, (c, v) in enumerate(R):
        nb = c[~B[c]]
        for j in nb.tolist(): uses[j].append(i)
    cand = []  # (列の配列, 係数, 下, 上)
    enc = 0
    for i, (c, v) in enumerate(R):
        if len(c) < 2 or (v == v[0]).all() and B[c].all(): continue
        nb = np.where(~B[c])[0]
        if len(nb) == 0: cand.append((c, v, rl[i], ru[i]))
        elif len(nb) == 1 and rl[i] == ru[i] and len(c) > 2:
            I = int(c[nb[0]]); k = v[nb[0]]; o = np.arange(len(c)) != nb[0]; D = (c[o], -v[o] / k, rl[i] / k)  # I = Σ D1 x + D2
            if I not in defs:
                defs[I] = (i, D)
                if np.isfinite(lb[I]) or np.isfinite(ub[I]): cand.append((D[0], D[1], lb[I] - D[2], ub[I] - D[2]))
            elif len(np.unique(np.concatenate([D[0], defs[I][1][0]]))) == len(D[0]) + len(defs[I][1][0]):
                enc += 1; d = defs[I][1]; cand.append((np.concatenate([D[0], d[0]]), np.concatenate([D[1], -d[1]]), d[2] - D[2], d[2] - D[2]))
    for i, (c, v) in enumerate(R):  # 残りの行 (不等式など) に代入
        nb = c[~B[c]]
        if not len(nb) or len(nb) > 6 or not all(int(j) in defs and defs[int(j)][0] != i for j in nb): continue
        d = collections.defaultdict(float); s = 0.0
        for j, x in zip(c.tolist(), v):
            if B[j]: d[j] += x
            else:
                _, (dc, dv, d0) = defs[j]; s += x * d0
                for q, y in zip(dc.tolist(), dv): d[q] += x * y
        if len(d) < 20000 and len(d) > 1: cand.append((np.array(list(d)), np.array(list(d.values())), rl[i] - s, ru[i] - s))
    PR = []; two = 0
    for c, v, lo, hi in cand:
        if time.time() - t0 > tl: return dict(p=p, st="time_scan", n=n, m=m, enc=enc)
        G = groups(c.tolist(), v.tolist())
        if len(G) < 2 or not any(len(g[1]) > 1 for g in G): continue
        two += len(G) == 2
        for s, b in ((1.0, hi), (-1.0, -lo)):
            if not np.isfinite(b): continue
            H = []; S = b
            for e, J, w in G:
                w = s * w; mn = w.min() if e else min(0.0, w.min()); S -= mn; H.append((J, w - mn))
            if S < -1e-6: return dict(p=p, st="infeasible_row?")
            mx = [u.max() for _, u in H]; top = sorted(mx)[-2:]
            if sum(top) > S + E * max(1, abs(b)): PR.append((H, S, max(1.0, abs(b)), mx))
    r = dict(p=p, n=n, m=m, enc=enc, rows2=two, rows=len(PR), scan=round(time.time() - t0, 1))
    if not PR: return dict(r, st="none")
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("time_limit", float(tl)); lp = h.getLp(); lp.integrality_ = []; g.passModel(lp); g.run()
    if g.modelStatusToString(g.getModelStatus()) != "Optimal": return dict(r, st="lp_time")
    z0 = z = g.getInfo().objective_function_value; nc = 0; hist = []; t1 = time.time(); seen = set(); lpt = t1 - t0; why = "rounds_or_time"
    for rnd in range(30):
        x = np.array(g.getSolution().col_value); new = []
        for H, S, sc, mx in PR:
            for gi in range(len(H)):
                J, u = H[gi]; X = x[J]; P = np.where(X > 1e-6)[0]
                if not len(P): continue
                for hi_ in range(len(H)):
                    if hi_ == gi or mx[gi] + mx[hi_] <= S + E * sc: continue
                    K, w = H[hi_]; Xk = x[K]
                    best = None
                    for t in np.unique(u[P]):
                        if t <= E * sc: continue
                        q = w > S - t + E * sc
                        if not q.any(): continue
                        s = X[u >= t - 1e-9 * sc].sum() + Xk[q].sum()
                        if s > 1 + 1e-4 and (best is None or s > best[0] + 1e-9): best = (s, t, q)
                    if best: new.append((best[0], np.unique(np.concatenate([J[u >= best[1] - 1e-9 * sc], K[best[2]]]))))
            if time.time() - t1 > tl: break
        new.sort(key=lambda q: -q[0]); k = 0
        for s, c in new:
            key = c.tobytes()
            if key in seen: continue
            seen.add(key); g.addRow(-highspy.kHighsInf, 1.0, len(c), c.astype(np.int32), np.ones(len(c))); k += 1
            if k >= 3000: break
        if not k: why = "no_cut"; break
        nc += k; g.setOptionValue("time_limit", g.getRunTime() + max(1.0, tl - (time.time() - t1))); g.run()
        if g.modelStatusToString(g.getModelStatus()) != "Optimal": why = g.modelStatusToString(g.getModelStatus()); break
        z = g.getInfo().objective_function_value; hist.append(round(z, 6))
        if time.time() - t1 > tl: break
    return dict(r, st="ok", why=why, z0=z0, z1=z, cuts=nc, rounds=len(hist), hist=hist[:3] + hist[-1:], lp_s=round(lpt, 1), t=round(time.time() - t0, 1))
if __name__ == "__main__":
    tl = float(sys.argv[1]); S = json.load(open("../rel240g_20261228/solu.json"))
    for p in sys.argv[2:]:
        try: r = run(p, tl)
        except Exception as e: r = dict(p=p, st="err", e=repr(e)[:200])
        s = S.get(p, {}).get("value"); r["opt"] = s
        if r.get("st") == "ok" and s is not None and abs(s - r["z0"]) > 1e-9: r["closed"] = round((r["z1"] - r["z0"]) / (s - r["z0"]), 4)
        open("gubpair.jsonl", "a").write(json.dumps(r, default=float) + "\n"); print(json.dumps(r, default=float)[:330], flush=True)
