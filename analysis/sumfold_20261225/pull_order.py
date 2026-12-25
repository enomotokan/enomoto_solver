"""P6 で戻した行を、効いている順 (子の双対値の大きい順) に倍々の束で足し、値の伸びと LP の手間を見る。

python pull_order.py 土台.mps 戻した行を足した.mps [d|v] [出力.mps]
  d: 子の双対値の順 (pullback.py が並べた順)。v: 毎回、今の LP 点が破る行だけを (順位の代わりに) 破れ × 双対値の近似 = 破れ / ノルム の大きい順に。
  LP は HiGHS (1 本) の温かい双対単体法。手間 = 反復 × 非零 (秒は揺れるので両方出す)。
  止め方の案: 束の「値の伸び ÷ 今までの伸び」が「手間の増え ÷ 今までの手間 (元の LP を含む)」を下回ったら止める。出力.mps はそこまでの行だけの問題。
"""
import json, sys, time
import numpy as np, highspy
from pullback import read, relax, row, solve

fb, fp = sys.argv[1:3]; mode = sys.argv[3] if len(sys.argv) > 3 else 'd'; out = sys.argv[4] if len(sys.argv) > 4 else None
R, P = relax(read(fb)), read(fp); m, k = R.getNumRow(), P.getNumRow(); lp = P.getLp()
rows = [(np.array(a, dtype=np.int32), np.array(v), lp.row_lower_[i], lp.row_upper_[i]) for i in range(m, k) for a, v in [row(P, i)]]
z0, it, sec, st = solve(R); nz = R.getNumNz(); work = it * nz; z = z0; left = list(range(len(rows))); used = []; b = 1; stop = None
print(json.dumps(dict(k=0, z=z0, it=it, sec=sec, nnz=nz, st=st)))
while left:
    x = np.array(R.getSolution().col_value)
    if mode == 'v':
        def eff(i):
            a, v, lo, up = rows[i]; t = float(v @ x[a]); return max(lo - t, t - up, 0.0) / float(np.linalg.norm(v))
        e = {i: eff(i) for i in left}; pick = sorted((i for i in left if e[i] > 1e-7), key=lambda i: -e[i])[:b]
        if not pick: break
    else: pick = left[:b]
    s = set(pick); left = [i for i in left if i not in s]; used += pick
    for i in pick:
        a, v, lo, up = rows[i]; R.addRow(lo, up, len(a), a, v)
    z1, it, sec, st = solve(R); nz = R.getNumNz(); dw = it * nz
    ratio = ((z1 - z) / max(z - z0, 1e-12)) / max(dw / max(work, 1), 1e-12) if z > z0 else float('inf')
    if stop is None and b > 1 and z > z0 and ratio < 1: stop = len(used) - len(pick); keep = used[:stop]
    print(json.dumps(dict(k=len(used), z=z1, it=it, sec=sec, nnz=nz, st=st, ratio=round(min(ratio, 1e9), 3)))); z = z1; work += dw; b *= 2
print(json.dumps(dict(stop=stop, rows=len(rows), left=len(left))))
if out and stop:
    B = read(fb)
    for i in keep:
        a, v, lo, up = rows[i]; B.addRow(lo, up, len(a), a, v)
    B.writeModel(out)
