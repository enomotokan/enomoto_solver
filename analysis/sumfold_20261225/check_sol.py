"""既知の最良解を代入して、P6 で戻した行が切らないかを見る。

python check_sol.py 元のファイル.mps.gz 解.sol.gz 土台.mps [戻した行を足した.mps ...]
  解は名前で元のファイルの列に当て、列の番号で 土台 (ENOMOTO が書いた .o / .p) に移す。土台そのものを満たさない解は、
  その前処理 (双対の縮小など) が落とした解なので、戻した行を破っても誤りとは言えない (そのときは印を出す)。
  破れは行ごとに (ずれ / (1 + |右辺| + max|a x|))。
"""
import gzip, json, sys
import numpy as np, highspy
from pullback import read


def viol(h, x, lo=0):
    lp = h.getLp(); m = h.getNumRow(); A = lp.a_matrix_
    st, ix, v = np.array(A.start_), np.array(A.index_), np.array(A.value_)
    ax, big = np.zeros(m), np.zeros(m)
    if A.format_ == highspy.MatrixFormat.kColwise:
        t = v * np.repeat(x, np.diff(st)); r = ix
    else:
        t = v * x[ix]; r = np.repeat(np.arange(m), np.diff(st))
    np.add.at(ax, r, t); np.maximum.at(big, r, np.abs(t))
    L, U = np.array(lp.row_lower_), np.array(lp.row_upper_); d = np.maximum(np.maximum(L - ax, ax - U), 0.0)
    ref = np.where(L - ax > ax - U, L, U); ref = np.where(np.isfinite(ref), np.abs(ref), 0.0); q = (d / (1 + ref + big))[lo:]
    slack = np.minimum(np.where(np.isfinite(L), ax - L, np.inf), np.where(np.isfinite(U), U - ax, np.inf))[lo:]
    return {'rows': len(q), 'max_rel': float(q.max(initial=0)), 'viol>1e-6': int((q > 1e-6).sum()), 'min_slack': float(slack.min(initial=np.inf)), 'tight': int((np.abs(slack) < 1e-6).sum())}


if __name__ == '__main__':
    forig, fsol, fbase, *plus = sys.argv[1:]
    O = read(forig); val = {}
    for l in gzip.open(fsol, 'rt'):
        t = l.split()
        if len(t) >= 2 and t[0] != '=obj=': val[t[0]] = float(t[1])
    lp = O.getLp(); names = list(lp.col_names_); miss = set(val) - set(names); assert not miss, list(miss)[:3]
    x = np.array([val.get(n, 0.0) for n in names]); it = np.array([t == highspy.HighsVarType.kInteger for t in lp.integrality_]); x[it] = np.round(x[it])
    r = {'obj': float(np.dot(lp.col_cost_, x) + lp.offset_), 'orig': viol(O, x)}
    B = read(fbase); b = B.getLp(); assert B.getNumCol() == len(x), (B.getNumCol(), len(x))
    bl, bu = np.array(b.col_lower_), np.array(b.col_upper_); m = B.getNumRow()
    r['base_obj'] = float(np.dot(b.col_cost_, x) + b.offset_); r['base'] = viol(B, x); r['base_bound_viol'] = int((np.maximum(bl - x, x - bu) > 1e-6).sum())
    for f in plus: r[f.split('/')[-1]] = viol(read(f), x, m)
    print(json.dumps(r))
