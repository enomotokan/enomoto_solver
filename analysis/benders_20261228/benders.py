#!/usr/bin/env python3
"""根の LP をベンダーズの式で解く。python3 benders.py <前処理の後の MPS> <std|norm> <in-out を使うなら io、使わないなら no> [上限の秒] [整数の列の名前を取る MPS (カットの LP のとき)] [親の MIP の書き出し先] → 1 行の JSON
- 親: 整数の列 (緩和) + 部品ごとの θ。整数だけの行はそのまま置く。θ の下限は、整数を箱の中で自由にした部品の LP の値。
- std: 部品の LP をそのまま解き、最適なら最適性の式、実行不能なら双対の光線の実行可能性の式。
- norm: 正規化した LP (Fischetti–Salvagnin–Zanette の形)。整数の付く行と θ の行を同じ量 η だけ緩め、η を最小にする。両方の式が 1 つの LP から出る。
- 式は双対の値から作り直し (被約費用の符号で列の境界を選ぶ)、部品の LP の誤差によらず正しい形にする。無限の境界が要る式は捨てる。
- in-out: Maher (2021) の手順。内側の点は、整数だけの行と箱の、内点法 (クロスオーバーなし、費用 0) の点。"""
import json, sys, time
from pathlib import Path
import numpy as np
import scipy.sparse as sp
import highspy
import bdlib as b
OPT, INFEAS = highspy.HighsModelStatus.kOptimal, highspy.HighsModelStatus.kInfeasible

EPS = 1e-6  # 式の大きさをそろえた (最大の係数 1) 後の、離れの下限


class Sub:
    def __init__(s, P, cols, rows, mode):
        I = np.flatnonzero(P["int"]); A = P["A"].tocsr()[rows]; s.X = A[:, I].tocsr(); s.Y = A[:, cols].tocsc(); s.mode = mode
        s.lo, s.up, s.c, s.rl, s.ru = P["lo"][cols], P["up"][cols], P["c"][cols], P["rl"][rows], P["ru"][rows]
        if mode == "norm":  # 両側の行は片側ずつに分ける (η の符号が違うため)
            g, l = np.flatnonzero(s.rl > -b.INF), np.flatnonzero(s.ru < b.INF); k = np.r_[g, l]; ng = len(g)
            s.X, s.Y = s.X[k], s.Y.tocsr()[k].tocsc(); s.rl, s.ru = np.r_[s.rl[g], np.full(len(l), -b.INF)], np.r_[np.full(ng, b.INF), s.ru[l]]
            w = (np.diff(s.X.indptr) > 0) * np.r_[np.ones(ng), -np.ones(len(l))]
            M = sp.bmat([[s.Y, sp.csc_matrix(w[:, None])], [sp.csc_matrix(s.c[None, :]), sp.csc_matrix([[-1.0]])]]).tocsc(); nc = len(cols)
            lp = b.mklp(M, np.r_[s.lo, 0.0], np.r_[s.up, b.INF], np.r_[np.zeros(nc), 1.0], np.r_[s.rl, -b.INF], np.r_[s.ru, b.INF])
        else: lp = b.mklp(s.Y, s.lo, s.up, s.c, s.rl, s.ru)
        s.m = len(s.rl); s.YT = s.Y.T.tocsr(); s.XT = s.X.T.tocsr(); s.h = b.quiet(presolve="off", solver="simplex"); s.h.passModel(lp); s.t = 0.0; s.it = 0; s.bad = 0; s.e = None

    def cut(s, pi, p0, x):
        """π0 θ + g·x ≥ r の形 (π0 = 0 なら実行可能性の式)"""
        pi = np.where(((pi > 0) & (s.rl <= -b.INF)) | ((pi < 0) & (s.ru >= b.INF)), 0.0, pi)
        d = p0 * s.c - s.YT @ pi; e = np.where(d > 0, s.lo, s.up); big = np.abs(e) >= b.INF; tol = 1e-7 * max(1.0, np.abs(pi).max(initial=0.0))
        if np.any(big & (np.abs(d) > tol)): s.bad += 1; return None
        rh = np.where(pi > 0, s.rl, s.ru); z = pi != 0
        g = s.XT @ pi; sc = max(np.abs(g).max(initial=0.0), p0)
        if sc <= 0: return None
        return p0 / sc, g / sc, float(pi[z] @ rh[z] + d[~big] @ e[~big]) / sc

    def elastic(s, lo, up, x):
        """行を緩めた量の和を最小にする LP。いつも解けて双対が 1 以下なので、光線が使えないときの実行可能性の式の代わり"""
        if s.e is None:
            I = sp.identity(s.m, format="csc"); nc = s.Y.shape[1]
            s.e = b.quiet(solver="simplex"); s.e.passModel(b.mklp(sp.hstack([s.Y, I, -I]), np.r_[s.lo, np.zeros(2 * s.m)], np.r_[s.up, np.full(2 * s.m, b.INF)], np.r_[np.zeros(nc), np.ones(2 * s.m)], s.rl, s.ru))
        s.e.changeRowsBounds(s.m, np.arange(s.m, dtype=np.int32), lo, up); s.t += b.run(s.e)
        return s.cut(np.array(s.e.getSolution().row_dual), 0.0, x) if s.e.getModelStatus() == OPT and s.e.getInfo().objective_function_value > 1e-7 else None

    def sep(s, x, th):
        """点 (x, θ) を離す式と、部品の値 (std で最適のときだけ)"""
        sh = s.X @ x; idx = np.arange(s.m, dtype=np.int32); lo, up = s.rl - sh, s.ru - sh
        if s.mode == "norm": idx = np.arange(s.m + 1, dtype=np.int32); lo, up = np.r_[lo, -b.INF], np.r_[up, th]
        s.h.changeRowsBounds(len(idx), idx, lo, up); s.t += b.run(s.h); s.it += max(s.h.getInfo().simplex_iteration_count, 0); st = s.h.getModelStatus()
        if st == OPT:
            y = np.array(s.h.getSolution().row_dual)
            if s.mode == "norm":
                if s.h.getInfo().objective_function_value <= 1e-9: return None, None
                return s.cut(y[:-1], max(-y[-1], 0.0), x), None
            return s.cut(y, 1.0, x), s.h.getInfo().objective_function_value
        if st == INFEAS and s.mode == "std":
            r = s.h.getDualRay(); y = np.array(r[-1])[:s.m]
            for sg in (1.0, -1.0):
                q = s.cut(sg * y, 0.0, x)
                if q is not None and q[1] @ x < q[2] - EPS: return q, np.inf
        if s.mode == "std":  # 数値の乱れで決まらないときは、基底を捨てて一度だけ解き直す。だめなら緩めた LP
            if st not in (OPT, INFEAS):
                s.h.clearSolver(); s.t += b.run(s.h)
                if s.h.getModelStatus() == OPT: return s.cut(np.array(s.h.getSolution().row_dual), 1.0, x), s.h.getInfo().objective_function_value
            q = s.elastic(lo, up, x)
            if q is not None: return q, np.inf
        s.bad += 1
        return None, None


class Master:
    def __init__(s, P, mode):
        I = P["int"]; s.P = P; cc, K, rc = b.split(P); s.ix = np.flatnonzero(I); C = np.flatnonzero(~I); s.nx = len(s.ix); s.subs = []; free = 0.0; s.t_build = time.perf_counter(); s.t_low = 0.0
        oc, orr = np.argsort(cc, kind="stable"), np.argsort(rc, kind="stable"); ce, re_ = np.searchsorted(cc[oc], np.arange(K + 1)), np.searchsorted(rc[orr], np.arange(K + 1)); L = []
        for k in range(K):
            cols, rows = C[oc[ce[k]:ce[k + 1]]], orr[re_[k]:re_[k + 1]]
            if not len(rows):  # 行のない列は費用の良い側の境界
                free += float(sum(P["c"][j] * (P["lo"][j] if P["c"][j] > 0 else P["up"][j]) for j in cols if P["c"][j] != 0)); continue
            h = b.quiet(); rr = P["A"].tocsr()[rows]; xx = np.flatnonzero(np.diff(rr[:, s.ix].tocsc().indptr) > 0); al = np.r_[cols, s.ix[xx]]
            h.passModel(b.mklp(rr[:, al], P["lo"][al], P["up"][al], np.r_[P["c"][cols], np.zeros(len(xx))], P["rl"][rows], P["ru"][rows])); s.t_low += b.run(h)
            L.append(h.getInfo().objective_function_value if h.getModelStatus() == OPT else -b.INF); s.subs.append(Sub(P, cols, rows, mode))
        s.K = len(s.subs); pr = np.flatnonzero(rc < 0); A0 = P["A"].tocsr()[pr][:, s.ix]; n = s.nx + s.K; s.off = P["off"] + free; s.L = np.array(L)
        s.lo0, s.up0 = P["lo"][s.ix], P["up"][s.ix]; s.A0, s.r0 = A0, (P["rl"][pr], P["ru"][pr])
        s.h = b.quiet(presolve="off", solver="simplex"); s.h.passModel(b.mklp(sp.hstack([A0, sp.csr_matrix((len(pr), s.K))]), np.r_[s.lo0, s.L], np.r_[s.up0, np.full(s.K, b.INF)], np.r_[P["c"][s.ix], np.ones(s.K)], *s.r0))
        s.base = len(pr); s.age = np.zeros(0, int); s.t = 0.0; s.it = 0; s.ncut = 0; s.t_build = time.perf_counter() - s.t_build

    def solve(s):
        s.t += b.run(s.h)
        if s.h.getModelStatus() not in (OPT, INFEAS): s.h.clearSolver(); s.t += b.run(s.h)  # 数値の都合で投げ出したときは、基底を捨てて一度だけ解き直す
        i = s.h.getInfo(); s.it += max(i.simplex_iteration_count, 0)
        if s.h.getModelStatus() != OPT: return None
        z = np.array(s.h.getSolution().col_value); s.obj = i.objective_function_value + s.off; return z[:s.nx], z[s.nx:]

    def add(s, cuts):
        """(部品, 式) を足す。大きさをそろえ、係数の小さすぎるものは箱で吸収する"""
        st, ix, va, lo = [0], [], [], []
        for k, (p0, g, r) in cuts:
            sc = max(np.abs(g).max(initial=0.0), p0); g = g / sc; p0, r = p0 / sc, r / sc; p0 = p0 if p0 >= 1e-9 else 0.0; t = (np.abs(g) < 1e-9) & (g != 0)
            if t.any(): v = np.maximum(g[t] * s.lo0[t], g[t] * s.up0[t]); r -= float(v[np.isfinite(v)].sum()); g = np.where(t, 0.0, g)
            if not np.isfinite(r): continue
            nz = np.flatnonzero(g); ix += [*nz, *([s.nx + k] if p0 > 0 else [])]; va += [*g[nz], *([p0] if p0 > 0 else [])]; st.append(len(ix)); lo.append(r)
        k = len(lo)
        if k: s.h.addRows(k, np.array(lo), np.full(k, b.INF), len(ix), np.array(st[:-1], np.int32), np.array(ix, np.int32), np.array(va, float)); s.age = np.r_[s.age, np.zeros(k, int)]; s.ncut += k
        return k

    def purge(s, keep=10):
        """続けて keep 周ゆるい式を消す"""
        if not len(s.age): return
        d = np.array(s.h.getSolution().row_dual)[s.base:]; s.age = np.where(np.abs(d) > 1e-12, 0, s.age + 1); dead = np.flatnonzero(s.age >= keep)
        if len(dead) > 0.2 * len(s.age): s.h.deleteRows(len(dead), (dead + s.base).astype(np.int32)); s.age = np.delete(s.age, dead)

    def centre(s):
        h = b.quiet(solver="ipm", run_crossover="off", presolve="off"); h.passModel(b.mklp(s.A0, np.maximum(s.lo0, -1e4), np.minimum(s.up0, 1e4), np.zeros(s.nx), *s.r0)); s.t += b.run(h)
        v = np.array(h.getSolution().col_value); return v if h.getModelStatus() == OPT else np.clip((s.lo0 + s.up0) / 2, -1e4, 1e4)

    def loop(s, target, io, tl, tol=1e-6):
        """親の値が target に着くまで式を足す。戻り値: 周の数、経過 [(秒, 親の値)]、終わり方"""
        t0 = time.perf_counter(); T0 = s.t + sum(q.t for q in s.subs); tr = []; core = s.centre() if io else None; lam, dl, stall, best, rnd = 0.5, 0.0, 0, -np.inf, 0; ct = None
        while True:
            z = s.solve(); rnd += 1
            if z is None: return rnd, tr, "master " + str(s.h.getModelStatus())
            x, th = z; tr.append((round(s.t + sum(q.t for q in s.subs) - T0, 4), s.obj))
            if s.obj >= target - tol * max(1.0, abs(target)): return rnd, tr, "reached"
            if time.perf_counter() - t0 > tl: return rnd, tr, "time"
            if s.obj > best + 1e-7 * max(1.0, abs(best)) if np.isfinite(best) else True: best = s.obj; stall = 0
            else: stall += 1
            s.purge()
            if io: a, dl = (0.5, 0.0) if stall < 5 else (0.5, 1e-6) if stall < 10 else (1.0, 0.0); xs = x if a == 1.0 else np.clip(a * x + (1 - a) * core + dl, s.lo0, s.up0); core = 0.5 * x + 0.5 * core
            else: a, xs = 1.0, x
            got = 0
            for pt in ([xs, x] if a < 1.0 else [x]):  # 内側の点の式が親の解を 1 本も離さなければ、親の解そのもので作る
                cs = []
                for k, q in enumerate(s.subs):
                    c, _ = q.sep(pt, th[k])
                    if c is not None and c[0] * th[k] + c[1] @ x < c[2] - EPS: cs.append((k, c))
                got = s.add(cs)
                if got: break
            if not got: return rnd, tr, "no cut"


def full(P, **kw):
    h = b.quiet(**kw); h.passModel(b.mklp(P["A"], P["lo"], P["up"], P["c"], P["rl"], P["ru"])); t = b.run(h); return h, t


def dive(P, M, h, io, depth=10, seed=1):
    """元の LP と親の LP を同じ分枝で潜る。各段の [元の秒, 元の反復, 親だけの秒, 親だけの反復, 式の追加も入れた秒, 周, 親だけの値の遅れ]"""
    rng = np.random.default_rng(seed); h.setOptionValue("presolve", "off"); h.setOptionValue("solver", "simplex"); b.run(h); out = []
    for _ in range(depth):
        x = np.array(h.getSolution().col_value)[M.ix]; fr = np.flatnonzero(np.abs(x - np.round(x)) > 1e-6)
        if not len(fr): break
        j = int(fr[np.argmin(np.abs(x[fr] % 1 - 0.5) + 1e-3 * rng.random(len(fr)))]); v = np.floor(x[j]) if rng.random() < 0.5 else np.ceil(x[j])
        lo, up = (M.lo0[j], v) if v < x[j] else (v, M.up0[j]); h.changeColBounds(int(M.ix[j]), lo, up); M.h.changeColBounds(j, lo, up); M.lo0[j], M.up0[j] = lo, up
        t = b.run(h); it = h.getInfo().simplex_iteration_count
        if h.getModelStatus() != OPT: out.append([t, it, None, None, None, None, "full " + str(h.getModelStatus())]); break
        T, I0 = M.t, M.it; q0 = sum(q.t for q in M.subs); z = M.solve(); tm, im = M.t - T, M.it - I0; tg = h.getInfo().objective_function_value + P["off"]
        if z is None: out.append([t, it, tm, im, None, None, "master"]); break
        lag = tg - M.obj; r, _, e = M.loop(tg, io, 60.0); out.append([t, it, tm, im, M.t - T + sum(q.t for q in M.subs) - q0, r, lag, e])
    return out


if __name__ == "__main__":
    f, mode, io = sys.argv[1], sys.argv[2], sys.argv[3] == "io"; tl = float(sys.argv[4]) if len(sys.argv) > 4 else 300.0; P = b.read(f, b.int_names(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] != "-" else None)
    hs, ts = full(P, solver="simplex"); _, ti = full(P, solver="ipm"); z = hs.getInfo().objective_function_value + P["off"]; w = time.perf_counter(); M = Master(P, mode)
    r, tr, e = M.loop(z, io, tl); R = dict(problem=Path(f).name.split(".mps")[0], mode=mode, io=io, lp=z, t_simplex=ts, t_ipm=ti, comps=M.K, end=e, rounds=r, master_value=M.obj, t_master=M.t, t_sub=sum(q.t for q in M.subs),
        t_theta_low=M.t_low, wall=time.perf_counter() - w, cuts=M.ncut, rows_end=len(M.age), it_master=M.it, it_sub=sum(q.it for q in M.subs), bad=sum(q.bad for q in M.subs), trace=tr[:: max(1, len(tr) // 40)] + tr[-1:])
    if len(sys.argv) > 6: M.h.changeColsIntegrality(M.nx, np.arange(M.nx, dtype=np.int32), np.full(M.nx, 1, np.uint8)); M.h.changeObjectiveOffset(M.off); M.h.writeModel(sys.argv[6])
    if e == "reached": R["dive"] = dive(P, M, hs, io)
    print(json.dumps(R))
