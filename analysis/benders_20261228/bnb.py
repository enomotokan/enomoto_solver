#!/usr/bin/env python3
"""小さい分枝限定で、同じ LP の秒の下での下界の伸びを比べる。python3 bnb.py <MPS> <full|r の数> <最適値 (打ち切りに使う)> <LP の秒> [整数の名前を取る MPS] → 1 行の JSON
- full: 元の LP。r の数: 親の LP + 各ノードで式の追加を r 周まで (r = 0 なら整数の点だけで部品を確かめる)。整数の点では、どちらも着くまで式を足す。
- loose: 整数の点で部品が満たされないのに式が作れなかった回数 + LP が解けずに捨てたノードの数。1 以上なら「証明」と数えない。
- 環境変数 BD_PERM = 列と行の並べ替えの種 (0 = なし)。
- 分枝: 擬似費用の積 (観測のない側は全体の平均、それもなければ 1)。ノードの選び: 下界の小さい順。暫定解探しはしない。式は根の箱で作るので木全体で正しい。
- 秒 = HiGHS の求解の秒の合計 (Python の手間は入れない)。根の LP と式作りの秒も含む。壁の上限は秒の 4 倍。"""
import heapq, json, sys, time
from pathlib import Path
import numpy as np
import bdlib as b, benders as B
f, how, opt, T = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]); P = b.read(f, b.int_names(sys.argv[5]) if len(sys.argv) > 5 else None)
ix = np.flatnonzero(P["int"]); nx = len(ix); L0, U0 = P["lo"][ix].copy(), P["up"][ix].copy(); w0 = time.perf_counter(); cut = opt - 1e-6 * max(1, abs(opt)) if np.isfinite(opt) else np.inf; OPT = B.OPT; tfull = 0.0
hs, ts = B.full(P, solver="simplex"); lp = hs.getInfo().objective_function_value + P["off"]
if np.isfinite(opt) and opt < lp - 1e-6 * max(1, abs(lp)): opt = -opt; cut = opt - 1e-6 * max(1, abs(opt))  # 最大化の問題 (前処理の後は最小化の形)
rend, rs = "", ts; loose = False; nloose = 0
if how == "full": h = hs; tfull = ts; h.setOptionValue("presolve", "off"); cols = ix.astype(np.int32)
else: M = B.Master(P, "std"); rend = M.loop(lp, True, T)[2]; h = M.h; cols = np.arange(nx, dtype=np.int32)
clock = lambda: tfull if how == "full" else M.t + M.t_low + sum(q.t for q in M.subs)


def sub_round(x, th):
    global loose
    cs, loose = [], False
    for k, q in enumerate(M.subs):
        c, v = q.sep(x, th[k])
        if c is not None and c[0] * th[k] + c[1] @ x < c[2] - B.EPS: cs.append((k, c))
        elif v is None or v > th[k] + 1e-5 * max(1.0, abs(v)): loose = True  # 部品が満たされないのに式が作れない
    return M.add(cs)


def node(lo, up):
    """下界と整数の列の値 (実行不能なら None)"""
    global tfull, nloose
    h.changeColsBounds(nx, cols, lo, up)
    if how == "full":
        tfull += b.run(h)
        if h.getModelStatus() not in (OPT, B.INFEAS): h.clearSolver(); tfull += b.run(h)
        if h.getModelStatus() != OPT: nloose += h.getModelStatus() != B.INFEAS; return None
        return (h.getInfo().objective_function_value + P["off"], np.array(h.getSolution().col_value)[ix])
    r = 0
    while True:
        z = M.solve()
        if z is None: nloose += h.getModelStatus() != B.INFEAS; return None
        x, th = z; ip = np.abs(x - np.round(x)).max() <= 1e-6
        if M.obj >= cut or (not ip and r >= int(how)): return M.obj, x
        if not sub_round(x, th): nloose += bool(ip and loose); return M.obj, x
        r += 1


if how != "full": rs = clock()
z = node(L0, U0); H = [(z[0], 0, L0, U0, z[1], None)]; n, c = 1, 0; S = np.zeros((2, nx)); N = np.zeros((2, nx)); tr = [(round(clock(), 2), 1, z[0])]; best = np.inf; nxt = clock()
while H and clock() < T and time.perf_counter() - w0 < 4 * T:
    v, _, lo, up, x, _ = heapq.heappop(H)
    if v >= cut: H = [(v, 0, lo, up, x, None)]; break
    if clock() > nxt: tr.append((round(clock(), 2), n, v)); nxt = clock() + T / 25
    fr = x - np.floor(x); F = np.flatnonzero(np.minimum(fr, 1 - fr) > 1e-6)
    if not len(F): best = min(best, v); continue
    av = [S[s].sum() / N[s].sum() if N[s].sum() else 1.0 for s in (0, 1)]; pc = [np.where(N[s] > 0, S[s] / np.maximum(N[s], 1), av[s]) for s in (0, 1)]
    sc = np.maximum(pc[0][F] * fr[F], 1e-6) * np.maximum(pc[1][F] * (1 - fr[F]), 1e-6); j = F[np.argmax(sc)]
    for s in (0, 1):
        l, u = lo.copy(), up.copy()
        if s: l[j] = np.ceil(x[j])
        else: u[j] = np.floor(x[j])
        r = node(l, u); n += 1; c += 1
        if r is None: continue
        S[s, j] += max(r[0] - v, 0) / (fr[j] if s == 0 else 1 - fr[j]); N[s, j] += 1
        if r[0] < cut: heapq.heappush(H, (max(r[0], v), c, l, u, r[1], None))
bd = min(H[0][0] if H else np.inf, best, opt)
print(json.dumps(dict(root_end=rend, root_secs=rs, root_bound=z[0], problem=Path(f).name.split(".mps")[0], how=how, lp=lp, opt=opt, bound=bd, closed=(bd - lp) / (opt - lp) if np.isfinite(opt) and opt > lp + 1e-9 else None, loose=int(nloose), done=bool(not H or H[0][0] >= cut) and not nloose, nodes=n, secs=clock(), wall=time.perf_counter() - w0, cuts=0 if how == "full" else M.ncut, trace=tr), default=float))
