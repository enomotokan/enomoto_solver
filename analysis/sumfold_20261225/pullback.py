"""子 (畳んだ問題) の根の最後の LP で効いているカットを、元の変数の和に戻して元の問題の行に足す (P6 の診断)。

python pullback.py 元.mps 畳み.mps 畳み.map 子のカットのLP.mps 出力.mps [順の上位の本数]
  子の LP は畳み.mps を解き、ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=ディレクトリ で書き出した最後の回のもの (列の番号は前処理でも変わらない)。
  子の前処理は切る (ENOMOTO_MIP_NO_PRESOLVE=1) か、「どの解も失わない」ものだけにする (timeline.py の ND と ENOMOTO_DISABLE_PARALLELCOLS=1。
  平行列の併合は残る列の意味を変えるので切る)。前処理で強めた行と、効いている締まった境界も、カットと同じく和に戻して足す。
  LP は HiGHS で解く。子の LP の境界は暫定解などで締まっていることがあるので、畳み.mps の境界に戻した値も出す。
  確かめ: 元の LP + 戻した行 の値 >= 子の LP の値 (暫定解で締めた境界を戻すと、暫定解より良い解だけの下界になる点に注意)。最後に 1 行の JSON を出す。
"""
import json, sys, time
import numpy as np, highspy
INF = 1e30


def read(f):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1)
    assert h.readModel(f) != highspy.HighsStatus.kError, f
    return h


def relax(h):
    n = h.getNumCol(); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n)); return h


def solve(h):
    t = time.perf_counter(); h.run(); i = h.getInfo()
    return i.objective_function_value, i.simplex_iteration_count, round(time.perf_counter() - t, 2), h.modelStatusToString(h.getModelStatus())


def row(h, i):
    _, ix, v = h.getRowEntries(i); return ix, v


if __name__ == '__main__':
    fo, ff, fm, fl, out = sys.argv[1:6]; top = int(sys.argv[6]) if len(sys.argv) > 6 else None
    F = relax(read(ff)); L = relax(read(fl)); nf, mf = F.getNumCol(), F.getNumRow(); r = {}
    assert L.getNumCol() == nf, (L.getNumCol(), nf)
    lp = F.getLp(); L.changeObjectiveOffset(lp.offset_)
    r['child_lp_dumped'] = solve(L); LB = L.getLp(); blo, bup = np.array(LB.col_lower_), np.array(LB.col_upper_)
    cd, x = np.array(L.getSolution().col_dual), np.array(L.getSolution().col_value); d0 = np.array(L.getSolution().row_dual)
    # 効いている、畳み.mps より締まった境界 (被約費用が 0 でない列)
    bnd = [(j, blo[j] if cd[j] > 0 else -INF, bup[j] if cd[j] < 0 else INF) for j in range(nf)
           if cd[j] > 1e-9 and blo[j] > lp.col_lower_[j] + 1e-9 or cd[j] < -1e-9 and bup[j] < lp.col_upper_[j] - 1e-9]
    r['bounds'] = len(bnd); L.changeColsBounds(nf, np.arange(nf, dtype=np.int32), np.array(lp.col_lower_), np.array(lp.col_upper_))
    z = solve(L); r['child_lp'] = z
    r['child_root'] = solve(F)[0]
    LL = L.getLp(); d = d0; m = L.getNumRow()
    # カットの行 = 畳み.mps の行にないもの (子は行を並べ替え・削りうるので中身で見分ける)
    key = lambda h, q, i: (tuple(sorted((int(j), round(float(v), 9)) for j, v in zip(*row(h, i)))), round(max(q.row_lower_[i], -INF), 7), round(min(q.row_upper_[i], INF), 7))
    base = {key(F, lp, i) for i in range(mf)}
    cut = [i for i in range(m) if key(L, LL, i) not in base]
    act = sorted((i for i in cut if abs(d[i]) > 1e-9), key=lambda i: -abs(d[i])); r['cuts'], r['active'] = len(cut), len(act)
    if top: act = act[:top]
    mp = {}
    for l in open(fm):
        t = l.split(); mp[int(t[0])] = (float(t[1]), [(int(a), float(b), float(c)) for a, b, c in (x.split(':') for x in t[2:])])
    O = read(fo); nz = []
    R = relax(read(fo)); r['orig_lp'] = solve(R)
    rows = [(*row(L, i), LL.row_lower_[i], LL.row_upper_[i]) for i in act] + [([j], [1.0], a, b) for j, a, b in bnd]
    for idx, val, lo, up in rows:
        g = {}; sh = 0.0
        for q, v in zip(idx, val):
            s, mem = mp[int(q)]
            for w, lam, off in mem: g[w] = g.get(w, 0.0) + v * s * lam; sh += v * s * lam * off
        ix = np.array(sorted(g), dtype=np.int32); v = np.array([g[j] for j in ix]); lo, up = (lo + sh if lo > -INF else -highspy.kHighsInf), (up + sh if up < INF else highspy.kHighsInf); nz.append(len(ix))
        for h in (O, R): h.addRow(lo, up, len(ix), ix, v)
    r['pull_rows'], r['pull_nnz'], r['pull_nnz_max'], r['orig_nnz'] = len(nz), int(sum(nz)), max(nz, default=0), int(O.getNumNz() - sum(nz))
    r['orig_plus'] = solve(R); r['guarantee'] = bool(top) or r['orig_plus'][0] >= r['child_lp_dumped'][0] - 1e-6 * (1 + abs(z[0]))
    O.writeModel(out); print(json.dumps(r))
