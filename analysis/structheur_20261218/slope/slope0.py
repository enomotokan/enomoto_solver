"""structheur 7 の段 0: slope scaling が効くかを highspy で確かめる (試作の前の見積もり)。

使い方: python3 slope.py 問題.mps 秒 [最大反復の安全網]
1. 変数上限の行 Σ a_j x_j − b y ≤ 0 (右辺 0、y は 2 値で目的の係数 f > 0、x は下限 0) から固定費の組 y → {x} を作る。
2. y の費用を 0 にし、組の x の費用に f ÷ (前回の組の流量の和) を足した LP を解く (始めは f ÷ (組の容量の和))。
   流量 0 の組は前の傾きのまま。y の開け閉めが前に出た形と同じになったら止める。
3. 流量 0 の組の y を 0 に固定し、残りを MIP として時間を区切って解き、目的値を出す。
"""
import sys, time
import highspy
import numpy as np

path, secs = sys.argv[1], float(sys.argv[2])
mode = sys.argv[3] if len(sys.argv) > 3 else "close"
cap_iter = 200

h = highspy.Highs()
h.setOptionValue("output_flag", False)
h.readModel(path)
lp = h.getLp()
n, m = lp.num_col_, lp.num_row_
cost = np.array(lp.col_cost_)
lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_)
integ = list(lp.integrality_) if len(lp.integrality_) else [highspy.HighsVarType.kContinuous] * n
isint = np.array([v != highspy.HighsVarType.kContinuous for v in integ])
isbin = isint & (lo == 0) & (up == 1)
sense = 1.0 if lp.sense_ == highspy.ObjSense.kMinimize else -1.0
A = lp.a_matrix_
start, idx, val = np.array(A.start_), np.array(A.index_), np.array(A.value_)
rlo, rup = np.array(lp.row_lower_), np.array(lp.row_upper_)
rows = [[] for _ in range(m)]
for j in range(n):
    for k in range(start[j], start[j + 1]):
        rows[idx[k]].append((j, val[k]))
# 目的が列 1 本 z で、z を定める等式の行 z − Σ c_j x_j = 0 があれば、費用をその行から読み替える (germanrr の形)
cost_eff = cost.copy()
nz = np.nonzero(cost)[0]
if len(nz) == 1:
    z = nz[0]
    for i in range(m):
        if rlo[i] == rup[i] == 0 and any(j == z for j, _ in rows[i]):
            az = dict(rows[i])[z]
            cost_eff = np.zeros(n)
            for j, a in rows[i]:
                if j != z:
                    cost_eff[j] = -a / az * cost[z]
            print(f"  目的の列 {z} を行 {i} で読み替え (費用のある列 {np.count_nonzero(cost_eff)})", flush=True)
            break

# 固定費の組: 行を ≤ 0 の形 (右辺 0) に向け、2 値 1 本が負の係数、ほかは正の係数で下限 0 の列
grp = {}  # y -> {x: 容量 (b / a)}
for i in range(m):
    for sgn, rhs_ok in ((1.0, rup[i] == 0 and np.isfinite(rup[i])), (-1.0, rlo[i] == 0 and np.isfinite(rlo[i]))):
        if not rhs_ok:
            continue
        neg = [(j, a * sgn) for j, a in rows[i] if a * sgn < 0]
        pos = [(j, a * sgn) for j, a in rows[i] if a * sgn > 0]
        if len(neg) != 1 or not pos:
            continue
        y, b = neg[0][0], -neg[0][1]
        if not isbin[y] or sense * cost_eff[y] <= 0:
            continue
        if any(lo[j] != 0 for j, _ in pos):
            continue
        d = grp.setdefault(y, {})
        for j, a in pos:
            d[j] = min(d.get(j, np.inf), b / a)
ys = sorted(grp)
xs = sorted(set().union(*[set(d) for d in grp.values()])) if grp else []
print(f"{path.split('/')[-1]}: n {n} m {m} int {isint.sum()} bin {isbin.sum()}; 固定費の組 y {len(ys)} x {len(xs)} (x のうち整数 {int(isint[xs].sum()) if xs else 0})", flush=True)
if not ys:
    sys.exit(0)

t0 = time.time()
# 傾き: 組ごとに f ÷ 流量の和 (始めは容量の和。容量が無限なら上限、それもなければ 1)
def capsum(y):
    s = 0.0
    for j, c in grp[y].items():
        u = min(c, up[j])
        s += u if np.isfinite(u) else 1.0
    return s
slope = {y: sense * cost_eff[y] / max(capsum(y), 1e-9) for y in ys}
h.setOptionValue("solve_relaxation", True)
base = cost_eff.copy()
seen = set()
it = 0
pat = None
while it < cap_iter:
    it += 1
    c = base.copy()
    for y in ys:
        c[y] = 0.0
    for y in ys:
        for j in grp[y]:
            c[j] += sense * slope[y]
    h.changeColsCost(n, np.arange(n, dtype=np.int32), c)
    h.run()
    st = h.getModelStatus()
    if st != highspy.HighsModelStatus.kOptimal:
        print(f"  反復 {it}: LP {h.modelStatusToString(st)}", flush=True)
        break
    x = np.array(h.getSolution().col_value)
    flow = {y: sum(x[j] for j in grp[y]) for y in ys}
    pat = tuple(int(flow[y] > 1e-9) for y in ys)
    true_obj = float(np.dot(base, np.where(np.isin(np.arange(n), ys), 0, x))) + sum(base[y] for y, o in zip(ys, pat) if o)
    print(f"  反復 {it}: 開く y {sum(pat)}/{len(ys)}、(連続のまま) 真の費用 {true_obj:.6g} ({time.time() - t0:.1f}s)", flush=True)
    if pat in seen:
        break
    seen.add(pat)
    for y in ys:
        if flow[y] > 1e-9:
            slope[y] = sense * cost_eff[y] / flow[y]

# 流量 0 の y を 0 に固定して、元の費用で MIP を解く
h.setOptionValue("solve_relaxation", False)
h.changeColsCost(n, np.arange(n, dtype=np.int32), cost)
closed = [y for y, o in zip(ys, pat) if not o]
opened = [y for y, o in zip(ys, pat) if o]
if mode in ("close", "both"):
    h.changeColsBounds(len(closed), np.array(closed, dtype=np.int32), np.zeros(len(closed)), np.zeros(len(closed)))
if mode in ("open", "both"):
    h.changeColsBounds(len(opened), np.array(opened, dtype=np.int32), np.ones(len(opened)), np.ones(len(opened)))
h.setOptionValue("time_limit", secs)
h.setOptionValue("output_flag", False)
t1 = time.time()
h.run()
info = h.getInfo()
print(f"  {mode} (閉じた y {len(closed)}・開いた y {len(opened)}) を固定した MIP: {h.modelStatusToString(h.getModelStatus())}、目的 {info.objective_function_value:.6g}、"
      f"下界 {info.mip_dual_bound:.6g}、{time.time() - t1:.1f}s (slope {t1 - t0:.1f}s)", flush=True)
