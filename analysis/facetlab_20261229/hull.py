"""塊の凸包のカット (塊の全部の列に持ち上げたもの) を LP に足し続けて、根の下界がどれだけ上がるかを測る。
python3 hull.py 置き場 出力.jsonl 秒 段,段.. 問題...   段: r1・r1a・r2a・r3a・r4a (scan.py と同じ)
閉 = (足した後の LP の値 − 既定の根のカットの後の値) ÷ (最適値 − 既定の根のカットの後の値)"""
import sys, json, time, random, multiprocessing as mp
from blk import *
from scan import grow
HERE = os.path.dirname(os.path.abspath(__file__))
def solu():
    d = {}
    for l in open(HERE + "/../../scripts/miplib2017-v31.solu"):
        t = l.split()
        if len(t) == 3 and t[0] in ("=opt=", "=best="): d[t[1]] = float(t[2])
    return d
def lift(b, pi, p0, tl=1e9, rc=None):
    """面の上の式を、固定した 0-1 列に 1 本ずつ持ち上げる。戻り: {列: 係数}, 右辺。塊の行 + 緩めた行だけで有効"""
    s = b.s; t0 = time.time(); own = np.unique(np.concatenate([s.R[i][0] for i in b.rows])); F = own[s.fx[own]]; F = F if rc is None else F[np.argsort(np.abs(rc[F]), kind='stable')]; J = np.concatenate([b.J, F]); k = len(J)
    S = np.zeros(s.a["n"], bool); S[J] = True; id = {int(j): t for t, j in enumerate(J)}; free = False   # free=False: 外の列は固定値でなく境界で緩める
    # 行: 塊の行はそのまま、ほかの行は塊の列に落とした緩め
    L = [s.proj(i, S, free) for i in b.rows]; seen = set(b.rows); al = []
    if b.auxon:
        cnt = {}
        for j in J.tolist():
            for i in b.s.CA[j]:
                if i not in seen: cnt[i] = cnt.get(i, 0) + 1
        for i, q in sorted(cnt.items(), key=lambda t: -t[1])[:1500]:
            if q < 2: break
            c, v, l, u = s.proj(i, S, free); lo = np.where(v > 0, v * s.lb[c], v * s.ub[c]).sum(); hi = np.where(v > 0, v * s.ub[c], v * s.lb[c]).sum()
            if (u < INF and hi > u + 1e-9) or (l > -INF and lo < l - 1e-9): L.append((c, v, l, u))
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 1e-9); h.setOptionValue("time_limit", 5.0)
    lp = highspy.HighsLp(); lp.num_col_ = k; lp.num_row_ = len(L); lo, up = s.lb[J].copy(), s.ub[J].copy(); lo[:b.k] = b.lo0; up[:b.k] = b.up0; lo[b.k:] = up[b.k:] = s.fix[F]; lp.col_lower_ = lo; lp.col_upper_ = up; lp.sense_ = highspy.ObjSense.kMaximize
    pi = pi / np.abs(pi).max(); pi = np.where(np.abs(pi) < 1e-7, 0, pi); p0 = -INF; a = np.zeros(k); a[:b.k] = pi; lp.col_cost_ = a; lp.row_lower_ = np.array([r[2] for r in L]); lp.row_upper_ = np.array([r[3] for r in L]); lp.integrality_ = [highspy.HighsVarType.kInteger if s.isint[j] else highspy.HighsVarType.kContinuous for j in J]
    lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; lp.a_matrix_.start_ = np.cumsum([0] + [len(r[0]) for r in L]); lp.a_matrix_.index_ = np.array([id[int(j)] for r in L for j in r[0]], np.int32); lp.a_matrix_.value_ = np.array([float(v) for r in L for v in r[1]]); h.passModel(lp)
    U0 = np.where(s.bin[J], 1.0, up); L0 = np.where(s.bin[J], 0.0, lo)
    def ub(q): z = np.flatnonzero(a[:q]); return float(np.where(a[z] > 0, a[z] * np.where(a[z] > 0, U0[z], 0), a[z] * np.where(a[z] < 0, L0[z], 0)).sum())   # π x の粗い上限
    for t in range(b.k - 1, k):  # t = b.k−1: 緩めた行での右辺の取り直し
        if time.time() - t0 > tl:
            if t < b.k: return None
            v0 = lo[t]; mx = ub(t)
            if not abs(mx) < 1e15: return None
            # 時間切れの後は、最適化の代わりに粗い上限で係数を決める (弱いが有効)
            if v0 == 0: a[t] = min(0.0, p0 - mx)
            else: a[t] = max(0.0, mx - p0); p0 = p0 + a[t]
            continue
        if t >= b.k: v0 = lo[t]; h.changeColBounds(t, 1 - v0, 1 - v0)
        h.clearSolver(); h.run(); st = h.getModelStatus(); assert st != highspy.HighsModelStatus.kNotset
        if t < b.k:
            if st == highspy.HighsModelStatus.kInfeasible or st in (highspy.HighsModelStatus.kUnbounded, highspy.HighsModelStatus.kUnboundedOrInfeasible): return None
            p0 = max(p0, h.getInfo().mip_dual_bound if s.isint[J].any() else h.getInfo().objective_function_value); 
            if not abs(p0) < 1e15: return None
            continue
        if st != highspy.HighsModelStatus.kInfeasible:
            mx = h.getInfo().mip_dual_bound
            if not abs(mx) < 1e15: return None
            if v0 == 0: a[t] = p0 - mx          # x_j = 1 のとき π x + α ≤ π0
            else: a[t] = mx - p0; p0 = mx        # x_j = 0 のとき π x ≤ π0 + α
            h.changeColCost(t, float(a[t]))
        h.changeColBounds(t, 0, 1)
    for t in range(b.k, k):   # 小さい係数を捨てる分は右辺に足す
        if 0 < abs(a[t]) < 1e-7: p0 += max(0.0, -a[t]); a[t] = 0
    return ({int(j): float(a[t]) for t, j in enumerate(J) if a[t] != 0}, float(p0)) if abs(p0) < 1e12 else None
def run(arg):
    root, name, st, tl = arg; r = dict(p=name, st=st); opt = solu().get(name)
    try: s = Inst(root, name)
    except Exception as e: return dict(r, err=repr(e)[:150])
    s.CA = [[] for _ in range(s.a["n"])]
    for i, (c, v) in enumerate(s.R):
        for j in c.tolist(): s.CA[j].append(i)
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(s.pre + "_lp.mps"); off = s.h.getLp().offset_; h.setOptionValue("time_limit", 120.0); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return dict(r, err="LP " + str(h.getModelStatus()))
    ref = np.loadtxt(s.pre + "_ref.txt", ndmin=1) if os.path.exists(s.pre + "_ref.txt") else None; bad = []
    z0 = h.getInfo().objective_function_value + off; k = int(st[1]); aux = st.endswith("a"); rnd = random.Random(1); t0 = time.time(); z = z0; nc = 0; rounds = 0; hist = []; full = True
    if opt is not None and opt < z0 - 1e-6 * max(1, abs(opt)) and -opt > z0 - 1e-6 * max(1, abs(opt)): opt = -opt   # 最大化の問題は符号を替えて書き出される
    while time.time() - t0 < tl:
        s.x = np.clip(np.array(h.getSolution().col_value), s.lb, s.ub); s.fx = s.bin & ((s.x < 1e-7) | (s.x > 1 - 1e-7)); s.fix = np.round(s.x); s.fr = ~s.fx & (s.lb < s.ub); s.C = [[] for _ in range(s.a["n"])]
        for i, (c, v) in enumerate(s.R):
            for j in c[s.fr[c]].tolist(): s.C[j].append(i)
        KD = os.environ.get("KIND", "").split(",") if os.environ.get("KIND") else None
        A = [i for i, (c, v) in enumerate(s.R) if s.kind[i] not in ("one", "vub") + (("clq",) if k == 1 else ()) and s.fr[c].any() and (KD is None or s.kind[i] in KD)]; rnd.shuffle(A); act = {i: float(s.R[i][1] @ s.x[s.R[i][0]]) for i in A}
        A.sort(key=lambda i: min(abs(s.ru[i] - act[i]), abs(act[i] - s.rl[i])) > 1e-6 * max(1, np.abs(s.R[i][1]).max())); seen = set(); add = 0; full = True
        rc = np.array(h.getSolution().col_dual)
        for i in A:
            if time.time() - t0 > tl: full = False; break
            R = grow(s, i, k, rnd); key = tuple(sorted(R))
            if len(R) < k or key in seen: continue
            seen.add(key); b = Block(s, R, aux); b.auxon = aux
            if b.k == 0 or b.k > 150: continue
            q = b.dist(tl=3.0)
            if q[1] < 1e-4: continue
            u = lift(b, q[2], q[3], 1.0, rc)
            if u is None: continue
            c = np.array(list(u[0]), np.int32); v = np.array(list(u[0].values())); w = float(v @ s.x[c]) - u[1]
            if ref is not None and float(v @ ref[c]) > u[1] + 1e-6 * max(1, abs(u[1])): bad.append([R, float(v @ ref[c]) - u[1], u[1], b.k]); continue
            if w > 1e-5: h.addRow(-INF, u[1] + 1e-9, len(c), c, v); add += 1
        if not add: break
        h.run(); nc += add; rounds += 1
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: r["end"] = str(h.getModelStatus()); break
        z = h.getInfo().objective_function_value + off; hist.append([round(time.time() - t0, 1), nc, z])
    g = None if opt is None or abs(opt - z0) < 1e-6 * max(1, abs(opt)) else round((z - z0) / (opt - z0), 4)
    return dict(r, z0=z0, z=z, opt=opt, closed=g, cuts=nc, ref=ref is not None, bad=len(bad), badex=bad[:3], rounds=rounds, conv=full and rounds >= 0 and time.time() - t0 < tl, t=round(time.time() - t0, 1), hist=hist[:3] + hist[-1:])
def safe(a):
    try: return run(a)
    except Exception as e: return dict(p=a[1], st=a[2], err=repr(e)[:200])
if __name__ == "__main__":
    root, of, tl, sts = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4].split(","); done = {(q["p"], q["st"]) for q in map(json.loads, open(of))} if os.path.exists(of) else set()
    with mp.Pool(int(os.environ.get("PAR", 3)), maxtasksperchild=1) as P, open(of, "a") as f:
        for r in P.imap_unordered(safe, [(root, p, t, tl) for p in sys.argv[5:] for t in sts if (p, t) not in done]):
            f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush(); print({k: v for k, v in r.items() if k != "hist"}, flush=True)
