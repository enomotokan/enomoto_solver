"""机上: 根のカットのループの最後の LP (当方が書き出した MPS) の双対を何通りか作り、打ち切り値 U で固定できる整数列を数える。
python3 dualdesk.py 問題 dump のディレクトリ U
どの双対 y でもラグランジュ下界 L(y) は正しいので、|d_j| × 幅 > U − L(y) なら固定してよい (Σ は取らず列ごと)。
点の作り方: v 単体法の頂点 / i 内点法 (クロスオーバーなし) / z 費用 0 の内点法 (打ち切り値なしの固定) /
p 整数列の目的を乱した LP の頂点。最後に、どんな双対でも固定できる列の天井を LP で数える (引数 4 = 試す列の数、5 = 秒)。"""
import re, sys, time, glob, gzip
import numpy as np, highspy
np.seterr(all="ignore")
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); return h
def main(p, d, U):
    fs = sorted(glob.glob(f"{d}/cutlp_r*.mps"), key=lambda f: int(re.search(r"cutlp_r(\d+)", f)[1])); f = fs[-1]
    h = load(f); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    q = load(f"{d}/pre.mps").getLp(); assert q.num_col_ == n
    integ = np.array([int(x) for x in q.integrality_]) == 1  # 前処理した問題と同じ列の並び
    A = lp.a_matrix_; val = np.array(A.value_); idx = np.array(A.index_); col = np.repeat(np.arange(n), np.diff(np.array(A.start_)))
    c = np.array(lp.col_cost_); lo = np.array(lp.col_lower_); up = np.array(lp.col_upper_); rl = np.array(lp.row_lower_); ru = np.array(lp.row_upper_)
    w = up - lo; free = integ & (w > 0.5) & np.isfinite(w); off = float(q.offset_)
    def lag(y, c):
        y = np.where((y > 0) & ~np.isfinite(rl), 0.0, y); y = np.where((y < 0) & ~np.isfinite(ru), 0.0, y)
        r = c - np.bincount(col, val * y[idx], n); b = np.where(r > 0, lo, up); bad = ~np.isfinite(b) & (np.abs(r) > 1e-9)
        s = np.where(y > 0, y * np.where(np.isfinite(rl), rl, 0), y * np.where(np.isfinite(ru), ru, 0)).sum() + np.where(np.isfinite(b), r * np.where(np.isfinite(b), b, 0), 0).sum()
        return (-np.inf if bad.any() else s), r
    def solve(cc, ipm):
        h.changeColsCost(n, np.arange(n, dtype=np.int32), cc); h.clearSolver(); h.setOptionValue("solver", "ipm" if ipm else "simplex")
        h.setOptionValue("run_crossover", "off" if ipm else "on"); t = time.time(); h.run(); s = h.getSolution()
        return np.array(s.col_value), np.array(s.row_dual), h.getInfo().objective_function_value, time.time() - t
    un = np.zeros(n, bool)
    def rep(tag, y, t, c0=c, cap=None):
        L, r = lag(y, c0); g = (U - off if cap is None else cap) - L; fx = free & (np.abs(r) * w > g + 1e-6 * max(1, abs(g))) if np.isfinite(g) and g >= 0 else np.zeros(n, bool)
        new = int((fx & ~un).sum()); un[:] |= fx
        print(f"  {tag:14} L {L + (off if c0 is c else 0):.6g} ギャップ {g:.4g} 固定 {int(fx.sum())} ({100*fx.sum()/max(1,free.sum()):.1f}%) 新しい分 {new} 累計 {int(un.sum())}  {t:.1f}s", flush=True)
        return L
    print(f"{p} {f.split('/')[-1]} 行 {m} 列 {n} 自由な整数列 {int(free.sum())} U {U}")
    x, y, z, t = solve(c, False); rep("v 頂点", y, t)
    xi, y, _, t = solve(c, True); rep("i 内点法", y, t)
    _, y, _, t = solve(np.zeros(n), True); rep("z 費用 0", y, t, np.zeros(n), 0.0)
    rng = np.random.default_rng(1); g = U - off - z
    # 目的を整数列だけ乱す (幅 = 固定に要る被約費用 ギャップ/幅 の 1%・10%)。連続列を乱すと無限の境界で下界が崩れる
    for e in ((0.01, 0.1) if n < 30000 else ()):
        for k in range(3):
            _, y, _, t = solve(c + np.where(free, e * g / np.where(free, w, 1) * rng.uniform(-1, 1, n), 0), False); rep(f"p 乱れ {e:g} {k}", y, t)
    # 重ね: 固定にいちばん近い (手持ちの双対での |d| × 幅 / ギャップ が最大の) まだ固定できない列を 1 動かした LP を温めて解き、その双対で全列を見直す
    x, yv, _, _ = solve(c, False); B = h.getBasis(); base = un.copy()
    _, yi, _, _ = solve(c, True); h.setOptionValue("solver", "simplex"); h.setOptionValue("run_crossover", "on")
    atb = free & ((x <= lo + 1e-7) | (x >= up - 1e-7)); best = np.zeros(n)
    def score(y):
        L, r = lag(y, c); gg = U - off - L
        if not np.isfinite(gg) or gg <= 0: return
        best[:] = np.maximum(best, np.where(free, np.abs(r) * np.where(free, w, 0) / gg, 0))
    score(yv); score(yi); tried = np.zeros(n, bool); fx = best > 1 + 1e-6; k0 = int(fx.sum()); t = time.time(); its = 0; line = [f"始め {k0}"]; K = 0; miss = 0
    marks = {1, 3, 10, 30, 100, 300, 1000}
    while K < KM and time.time() - t < TL:
        r = np.where(atb & ~fx & ~tried, best, -1); j = int(r.argmax())
        if r[j] < 0: line.append("候補なし"); break
        tried[j] = True; low = x[j] <= lo[j] + 1e-7
        h.changeColBounds(j, lo[j] + 1, up[j]) if low else h.changeColBounds(j, lo[j], up[j] - 1)
        h.setBasis(B); h.run(); its += h.getInfo().simplex_iteration_count; K += 1
        if h.modelStatusToString(h.getModelStatus()) == "Optimal": score(np.array(h.getSolution().row_dual))
        else: best[j] = 2.0  # 実行不能なら固定できる
        h.changeColBounds(j, lo[j], up[j]); fx = best > 1 + 1e-6; miss += not fx[j]
        if K in marks: line.append(f"{K} 本 {int(fx.sum())} ({its} 反復 {time.time()-t:.1f}s)")
    print(f"  重ね: {' → '.join(line)} → 終わり {K} 本 {int(fx.sum())} ({100*fx.sum()/max(1,free.sum()):.1f}%)、固定できなかった列 {miss}、{its} 反復 {time.time()-t:.1f}s", flush=True)
    # 天井: 列 j を今の境界から 1 動かした LP の値が U を越えるなら、固定できる双対が必ずある (越えなければ、どの双対でも固定できない)
    h.setOptionValue("solver", "simplex"); cand = np.where(free & ((x <= lo + 1e-7) | (x >= up - 1e-7)))[0]; inside = int(free.sum()) - len(cand)
    smp = rng.permutation(cand) if len(cand) <= NC else rng.choice(cand, NC, replace=False); t = time.time(); ok = 0; done = 0; unk = 0; it = []; chk = [0, 0]
    h.setOptionValue("objective_bound", U - off + 1e-6 * max(1, abs(U))); h.setOptionValue("time_limit", 1e9)
    un2 = un.copy()
    for j in smp:
        if time.time() - t > TL: break
        done += 1
        if x[j] <= lo[j] + 1e-7: h.changeColBounds(int(j), lo[j] + 1, up[j])
        else: h.changeColBounds(int(j), lo[j], up[j] - 1)
        h.setBasis(B); h.run(); st = h.modelStatusToString(h.getModelStatus()); it.append(h.getInfo().simplex_iteration_count)
        if "ound on objective" in st or "nfeasible" in st or (st == "Optimal" and h.getInfo().objective_function_value > U - off + 1e-6 * max(1, abs(U))): ok += 1
        elif st != "Optimal": unk += 1
        if ok and "ound on objective" in st and chk[0] < 200:   # 上限なしで解き直して確かめる (200 列まで)
            h.setOptionValue("objective_bound", float("inf")); h.run(); chk[0] += 1; chk[1] += h.modelStatusToString(h.getModelStatus()) != "Infeasible" and h.getInfo().objective_function_value <= U - off - 1e-6 * max(1, abs(U)); h.setOptionValue("objective_bound", U - off + 1e-6 * max(1, abs(U)))
        h.changeColBounds(int(j), lo[j], up[j])
    k = max(1, done); print(f"  天井: 境界にいる整数列 {len(cand)} (内側 {inside}) のうち {done} 列を試し {ok} 列が固定できる (不明 {unk}、解き直しの確かめ {chk[0]} 列中の外れ {chk[1]}) → 全体の見積もり {ok/k*len(cand):.0f} 列 = {100*ok/k*len(cand)/max(1,free.sum()):.1f}%  (LP 1 本 {np.mean(it) if it else 0:.0f} 反復、{time.time()-t:.0f}s)", flush=True)
NC = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9; TL = float(sys.argv[5]) if len(sys.argv) > 5 else 300
KM = int(sys.argv[6]) if len(sys.argv) > 6 else 2000
main(sys.argv[1], sys.argv[2], float(sys.argv[3]))
