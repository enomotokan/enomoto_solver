"""解探し (README 1 節の C): python3 csearch.py <元の MPS> <出発の .x> <秒> <outer.jsonl の問題名> [選択肢の番号] [種]
外の整数列だけを動かし、動かすたびに残り (網・連続の LP・小さい塊) を、触れた成分だけ解き切って値を比べる。1T。
手: 外の列 1 本の ±1 と、外の列だけの行が破れるときの 2 本の組。内側の LP の双対で見積もった得の順に、本当の値で確かめる。良くならなければタブー付きで一番ましな手を受ける。"""
import json, re, sys, time
import numpy as np, scipy.sparse as sp, highspy
import detect
from collections import defaultdict
from pathlib import Path
OK = highspy.HighsModelStatus.kOptimal; EPS = 1e-6
def outer_cols(q, names, spec):
    free = q.up > q.lo; pre = [re.match(r"[^\d\[\(#_,]*", s).group(0) for s in names]; I = np.flatnonzero(q.int & free); many = len({pre[j] for j in I}) > 1; g = defaultdict(list)
    for j in I: g[(pre[j] if many else "/".join(map(str, np.unique(q.cls[q.C.indices[q.C.indptr[j]:q.C.indptr[j + 1]]])))) + ("b" if q.bin[j] else "i")].append(int(j))
    G = sorted(g.items(), key=lambda a: len(a[1])); 
    if len(G) > 10: G = G[:9] + [("ほか", [j for _, v in G[9:] for j in v])]
    G = dict(G); return np.array(sorted(j for k in spec for j in G[k]), int)
class Inner:
    def __init__(s, q, O, x, kind, t):
        # 連続の混じる網は LP が整数とは限らないので、整数計画として解く
        s.q = q; s.O = O; isO = np.zeros(q.n, bool); isO[O] = True; s.isO = isO; s.lpk = kind == "連続" or kind == "網" and not (~q.int & ~isO & (q.up > q.lo)).any(); I = np.flatnonzero(~isO); s.AO = q.A.tocsc()[:, O].tocsc(); AI = q.A.tocsc()[:, I].tocsr(); ni = np.diff(AI.indptr); s.only = np.flatnonzero(ni == 0)
        R = np.flatnonzero(ni > 0); nc, lab = sp.csgraph.connected_components(sp.bmat([[None, AI[R] != 0], [(AI[R] != 0).T, None]], format="csr"), directed=False); s.rc = np.full(q.m, -1); s.rc[R] = lab[:len(R)]; cl = lab[len(R):]
        if s.lpk and nc > 200: s.rc[R] = s.rc[R] % 200; cl = cl % 200; nc = 200    # 成分ごとに求解器を作るとメモリが足りない (map10)。LP なのでまとめて解いても同じ
        oc = np.argsort(cl, kind="stable"); orr = np.argsort(s.rc[R], kind="stable"); cc = np.searchsorted(cl[oc], np.arange(nc + 1)); cr = np.searchsorted(s.rc[R][orr], np.arange(nc + 1))
        s.C = [I[oc[cc[k]:cc[k + 1]]] for k in range(nc)]; s.R = [R[orr[cr[k]:cr[k + 1]]] for k in range(nc)]; s.nc = nc; s.act = np.zeros(q.m); s.h = [None] * nc; s.val = np.zeros(nc); s.pi = np.zeros(q.m); s.x = x.copy(); s.t = t; s.pos = np.zeros(q.m, int); s.n = 0
        for r in s.R: s.pos[r] = np.arange(len(r))
        s.csr = q.A.tocsr(); s.single = [len(r) == 0 for r in s.R]
        for k in range(nc):
            if s.single[k]: J = s.C[k]; s.x[J] = np.where(q.c[J] > 0, q.lo[J], np.where(q.c[J] < 0, q.up[J], s.x[J])); s.val[k] = float(q.c[J] @ s.x[J])
    def solve(s, k, act):
        q = s.q
        if s.single[k]: return s.val[k], None, None
        C, R = s.C[k], s.R[k]; h = s.h[k]
        if h is None:
            A = s.csr[R][:, C].tocsr(); l = highspy.HighsLp(); l.num_col_, l.num_row_ = len(C), len(R); l.col_cost_ = q.c[C]; l.col_lower_ = q.lo[C]; l.col_upper_ = q.up[C]; l.row_lower_ = q.rl[R]; l.row_upper_ = q.ru[R]; l.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; l.a_matrix_.start_, l.a_matrix_.index_, l.a_matrix_.value_ = A.indptr, A.indices, A.data
            if not s.lpk and q.int[C].any(): l.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in q.int[C]]
            h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 1e-6); h.passModel(l); s.h[k] = h
        a = act[R]; lo = np.where(q.rl[R] > -1e20, q.rl[R] - a, -np.inf); up = np.where(q.ru[R] < 1e20, q.ru[R] - a, np.inf); h.changeRowsBounds(len(R), np.arange(len(R), dtype=np.int32), lo, up); h.setOptionValue("time_limit", h.getRunTime() + max(.1, min(10., s.t - time.time()))); h.run(); s.n += 1
        if h.getModelStatus() != OK: return np.inf, None, None
        z = h.getSolution(); return h.getInfo().objective_function_value, np.array(z.col_value), np.array(z.row_dual) if len(z.row_dual) == len(R) else np.zeros(len(R))
    def start(s):
        s.act = s.AO @ s.x[s.O]
        for k in range(s.nc):
            v, xx, pi = s.solve(k, s.act)
            if not np.isfinite(v): return np.inf
            s.val[k] = v
            if xx is not None: s.x[s.C[k]] = xx; s.pi[s.R[k]] = pi
        return s.total()
    def total(s): return float(s.q.c[s.O] @ s.x[s.O] + s.val.sum())
    def delta(s, mv):
        """手 [(外の番号, 変化)] の触れる行と動き"""
        d = {}
        for o, v in mv:
            a, b = s.AO.indptr[o], s.AO.indptr[o + 1]
            for i, w in zip(s.AO.indices[a:b].tolist(), s.AO.data[a:b].tolist()): d[i] = d.get(i, 0.) + w * v
        return {i: w for i, w in d.items() if abs(w) > 1e-12}
    def bad(s, d):
        q = s.q; return [i for i, w in d.items() if s.rc[i] < 0 and not (q.rl[i] - EPS <= s.act[i] + w <= q.ru[i] + EPS)]
    def trial(s, mv, lim=np.inf):
        d = s.delta(mv)
        if s.bad(d): return np.inf, None
        i = np.fromiter(d.keys(), int, len(d)); w = np.fromiter(d.values(), float, len(d)); s.act[i] += w; g = sum(s.q.c[s.O[o]] * v for o, v in mv); r = []
        for k in np.unique(s.rc[i]) if len(i) else []:
            if k < 0: continue
            v, xx, pi = s.solve(k, s.act); r.append((k, v, xx, pi)); g += v - s.val[k]
            if not np.isfinite(g): break
        s.act[i] -= w; return g, (i, w, r)
    def take(s, mv, inf):
        i, w, r = inf; s.act[i] += w
        for o, v in mv: s.x[s.O[o]] += v
        for k, v, xx, pi in r: s.val[k] = v; s.x[s.C[k]] = xx; s.pi[s.R[k]] = pi
def main():
    f, xf, T, name = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]; no = int(sys.argv[5]) if len(sys.argv) > 5 else 0; rng = np.random.default_rng(int(sys.argv[6]) if len(sys.argv) > 6 else 1)
    q = detect.load(f); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); names = list(h.getLp().col_names_); del h
    r = next(r for r in map(json.loads, open(Path(__file__).parent / "outer.jsonl")) if r["problem"] == name); o = r["out"][no]; 
    if len(sys.argv) > 7 or (o["kind"] == "網" and o["incont"]): o = dict(kind="連続", co=list(r["groups"]))    # 整数列を全部外に置く
    O = outer_cols(q, names, o["co"]); x0 = np.loadtxt(xf); x0[q.int] = np.round(x0[q.int]); z0 = float(q.c @ x0); t0 = time.time(); S = Inner(q, O, x0, o["kind"], t0 + T); v0 = S.start(); t1 = time.time() - t0
    out = dict(problem=name, kind=o["kind"], outer=len(O), comps=S.nc, start=z0, inner=v0, tinner=round(t1, 2))
    if not np.isfinite(v0): print(json.dumps(dict(out, err="内側が解けない"), ensure_ascii=False)); return
    cur = best = v0; xb = S.x.copy(); tb = 0.; tabu = np.zeros(len(O), int); it = tr = acc = 0; AOr = S.AO.tocsr(); cO = q.c[O]
    while time.time() - t0 < T:
        it += 1; gr = cO - S.AO.T @ np.where(S.rc >= 0, S.pi, 0); xo = S.x[O]; mv = []; cu = np.flatnonzero(xo < q.up[O] - .5); cd = np.flatnonzero(xo > q.lo[O] + .5)
        C = [(gr[j], j, 1.) for j in cu] + [(-gr[j], j, -1.) for j in cd]; C = [(e + 1e-9 * rng.random(), j, v) for e, j, v in C]; C.sort(); cand = []
        for e, j, v in C[:4000]:
            if len(cand) > 4000 or time.time() - t0 > T: break
            b = S.bad(S.delta([(j, v)]))
            if not b: cand.append((e, [(j, v)])); continue
            i = b[0]; a, bb = AOr.indptr[i], AOr.indptr[i + 1]; L = []    # 破れた行を直す 2 本目
            for j2, w in zip(AOr.indices[a:bb], AOr.data[a:bb]):
                if j2 == j: continue
                for v2 in (1., -1.):
                    if q.lo[O[j2]] - .1 <= xo[j2] + v2 <= q.up[O[j2]] + .1: L.append((v2 * gr[j2], int(j2), v2))
            L.sort(); n = 0
            for e2, j2, v2 in L[:30]:
                if not S.bad(S.delta([(j, v), (j2, v2)])): cand.append((e + e2, [(j, v), (j2, v2)])); n += 1
                if n >= 4: break
        cand.sort(key=lambda a: a[0]); bm = None; got = False
        nf = 0
        for e, m in cand:
            if nf >= 200 or time.time() - t0 > T: break
            tb_ = any(tabu[j] > it for j, _ in m); g, inf = S.trial(m); tr += 1
            if not np.isfinite(g): continue    # 実行不能な手は 200 に数えない (数えると、先頭が全部不能な問題で止まる)
            nf += 1
            if cur + g < best - 1e-7 * max(1, abs(best)): S.take(m, inf); cur += g; best = cur; xb = S.x.copy(); tb = time.time() - t0; got = True; acc += 1
            elif tb_: continue
            elif g < -1e-7 * max(1, abs(cur)): S.take(m, inf); cur += g; got = True
            elif bm is None or g < bm[0]: bm = (g, m, inf); continue
            else: continue
            for j, _ in m: tabu[j] = it + 5 + int(rng.integers(10))
            break
        if not got:
            if bm is None: 
                if not cand or all(tabu <= it): break
                continue
            g, m, inf = bm; S.take(m, inf); cur += g
            for j, _ in m: tabu[j] = it + 5 + int(rng.integers(10))
    a = q.A @ xb; vio = max(0., float(np.max(np.maximum(np.where(q.rl > -1e20, q.rl - a, 0), np.where(q.ru < 1e20, a - q.ru, 0)))), float(np.max(np.maximum(q.lo - xb, xb - q.up))), float(np.abs(xb - np.round(xb))[q.int].max()) if q.int.any() else 0.)
    print(json.dumps(dict(out, best=float(q.c @ xb), t=round(tb, 1), its=it, trials=tr, acc=acc, lps=S.n, vio=vio, wall=round(time.time() - t0, 1)), ensure_ascii=False))
main()
