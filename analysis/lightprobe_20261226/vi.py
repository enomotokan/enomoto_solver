"""arXiv 2607.04313 (VI-aware な行の伝播) の数え。python3 vi.py 前処理の後の置き場所 vi.so 秒 問題... → vi.jsonl に 1 行ずつ
当方の前処理の終わりの行・衝突の表・含意 (既存の診断で書き出したもの) の上で、
 根: 元の伝播 (行 + 表 + 含意 + 目的の打ち切りの行) の不動点の後に、腕がさらに締める境界
 ノード: LP の値に寄せた無作為なダイブの各節点で同じこと。腕の結果はダイブに使わない (同じ節点で比べるため)。dv = そのダイブの中で初めて締めた境界
腕: rows = 論文 (元の行だけ)、obj = 論文 (目的の打ち切りの行も)、clq = obj + 活動度の下限を行の中のクリークの分けで強める版
打ち切りの値は HiGHS を 60 秒回した解の値 (その解を腕の境界が切らないことを確かめる)"""
import ctypes, json, os, random, sys, time
from pathlib import Path
import highspy, numpy as np
PD, SO, TB = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]); lib = ctypes.CDLL(SO); ROOT, GAIN = os.environ.get("VI_ROOT"), os.environ.get("VI_GAIN"); ARMS = {"rows": 1, "obj": 2, "clq": 3}
di = np.dtypes.Int32DType; pi = np.ctypeslib.ndpointer(np.int32, flags="C"); pd_ = np.ctypeslib.ndpointer(np.float64, flags="C"); pc = np.ctypeslib.ndpointer(np.int8, flags="C"); pl = np.ctypeslib.ndpointer(np.int64, flags="C")
lib.init.argtypes = [ctypes.c_int, ctypes.c_int, pi, pi, pd_, pd_, pc, ctypes.c_longlong, pi, ctypes.c_longlong, pi, pd_, pd_, pd_]; lib.init.restype = None
lib.run.argtypes = [pd_, pd_, ctypes.c_int, pi, ctypes.c_int, ctypes.c_longlong, pl]
def one(P):  # VI_ROOT=1: 根だけを詳しく (vi_root.jsonl)、VI_NOCUT=1: 打ち切りの行なし
    T0 = time.time(); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(str(PD / f"{P}.pre3.mps")); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    A = lp.a_matrix_; st, ix, va = map(np.array, (A.start_, A.index_, A.value_)); cc = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((cc, ix)); C, V = cc[o], va[o]; S = np.searchsorted(ix[o], np.arange(m + 1))
    I = np.array([int(int(t) == 1) for t in lp.integrality_], np.int8) if len(lp.integrality_) else np.zeros(n, np.int8); l0, u0 = (np.clip(np.array(q, float), -1e20, 1e20) for q in (lp.col_lower_, lp.col_upper_)); c = np.array(lp.col_cost_, float)
    h.setOptionValue("time_limit", 60.0); h.run(); xs = None
    if h.getInfo().primal_solution_status == 2: xs = np.array(h.getSolution().col_value); xs[I == 1] = np.round(xs[I == 1])
    z = float(c @ xs) if xs is not None else 1e20; z += 1e-6 * max(1, abs(z)) if z < 1e20 else 0
    ss, cl, vl, rhs = [0], [], [], []
    for i, (a, b) in enumerate(zip(lp.row_lower_, lp.row_upper_)):
        q = slice(S[i], S[i + 1])
        if b < 1e20: cl.append(C[q]); vl.append(V[q]); rhs.append(b); ss.append(ss[-1] + S[i + 1] - S[i])
        if a > -1e20: cl.append(C[q]); vl.append(-V[q]); rhs.append(-a); ss.append(ss[-1] + S[i + 1] - S[i])
    if os.environ.get("VI_NOCUT"): z = 1e20
    j = np.flatnonzero(c); cl.append(j); vl.append(c[j]); rhs.append(z); ss.append(ss[-1] + len(j))
    E, IB, skip, head = [], [], 0, ""; ef = PD / f"{P}.edges"
    for t in (l.split() for l in open(ef)) if ef.exists() else ():
        if t[0] == "E": E.append((int(t[1]), int(t[2])))
        elif t[0] == "I": IB.append((int(t[3]), 2 * int(t[1]) + 1 - int(t[2]), int(t[4]), float(t[5])))
        elif t[0] == "X" and t[1] == "edges_skipped": skip = 1
        elif t[0] == "H": head = t[1]
    if head == "mismatch": E, IB = [], []
    if skip or head != "reduced":  # 表が書き出されていない分は、行から直に組を作る (1 行 5 万組、全部で 300 万組まで)
        B = (I == 1) & (l0 == 0) & (u0 == 1); nr = 0
        for k in range(len(rhs) - 1):
            a, v = cl[k], vl[k]; x = np.where(v > 0, l0[a], u0[a])
            if np.any(np.abs(x) >= 1e20): continue
            sl = rhs[k] - float(v @ x) + 1e-6 * max(1, abs(rhs[k])); g = B[a]; w = np.abs(v[g]); L = 2 * a[g] + (v[g] < 0); o = np.argsort(-w); w, L = w[o], L[o]
            q = np.searchsorted(-w, w - sl, side="left") if len(w) else []; cnt = 0  # w[i] + w[k] > sl
            for i in range(len(w)):
                e = int(q[i])
                if e <= i + 1 or cnt > 50000 or nr > 3000000: break
                E.extend((int(L[i]), int(y)) for y in L[i + 1:e]); cnt += e - i - 1; nr += e - i - 1
    ea = np.array(E, np.int32).reshape(-1, 2); ij = np.array([q[:3] for q in IB], np.int32).reshape(-1, 3); ib = np.array([q[3] for q in IB], float)
    # 片側が負のときの向きは C++ 側で |係数| と符号から取る。表の文字は 1 = (x=0)
    lib.init(n, len(rhs), np.array(ss, np.int32), np.concatenate(cl).astype(np.int32), np.concatenate(vl).astype(float), np.array(rhs, float), I, len(ea), np.ascontiguousarray(ea), len(ib), np.ascontiguousarray(ij), ib, l0, u0)
    def run(l, u, seed, how):
        l, u = l.copy(), u.copy(); out = np.zeros(4, np.int64); return bool(lib.run(l, u, len(seed), np.array(seed, np.int32), how, 4 * 10**8, out)), l, u, out
    INT = I == 1; B0 = INT & (l0 == 0) & (u0 == 1); none = np.zeros(0, int); ok, L, U, out = run(l0, u0, none, 0); R = dict(p=P, n=n, m=m, nnz=len(C), nbin=int(B0.sum()), edges=len(ea), impl=len(ib), table="一部" if skip or head != "reduced" else "全部", sol=xs is not None, root_ok=ok, root_work=int(out[0]))
    def diff(a, b, l, u): d1, d2 = a > l + 1e-6 * np.maximum(1, np.abs(l)), b < u - 1e-6 * np.maximum(1, np.abs(u)); return d1, d2
    if not ok: R["note"] = "根で矛盾 (打ち切り)"; return R
    cutsol = {}; RT = {}
    for k, w in ARMS.items():
        g, a, b, o2 = run(L, U, none, w); RT[k] = (a, b) if g else (L, U); d1, d2 = diff(a, b, L, U); R["root_" + k] = dict(ok=g, bin=int((d1 | d2)[B0].sum()), other=int(d1[~B0].sum() + d2[~B0].sum()), work=int(o2[0]), vi=int(o2[1]))
        if xs is not None: cutsol[k] = int(((xs < a - 1e-5 * np.maximum(1, np.abs(a))) | (xs > b + 1e-5 * np.maximum(1, np.abs(b)))).sum()) + (not g)
    R["cuts_solution"] = cutsol
    if ROOT:  # 根だけ: 腕の後の LP の値と、同じ新しい境界を 1 列のプロービング (元の伝播だけ、全 0-1 列) が出すか
        h2 = highspy.Highs(); h2.setOptionValue("output_flag", False); h2.setOptionValue("threads", 1); lp.integrality_ = []; h2.passModel(lp); idx = np.arange(n, dtype=np.int32); h2.setOptionValue("solve_relaxation", True); R["zcut"] = z
        def val(l, u): h2.changeColsBounds(n, idx, np.where(l <= -1e20, -highspy.kHighsInf, l), np.where(u >= 1e20, highspy.kHighsInf, u)); h2.setOptionValue("time_limit", h2.getRunTime() + 60.0); h2.run(); return h2.getInfo().objective_function_value if h2.getModelStatus() == highspy.HighsModelStatus.kOptimal else None
        R["lp"] = {"base": val(L, U), **{k: val(*RT[k]) for k in ARMS}}; pl_, pu_ = L.copy(), U.copy(); t1 = time.time(); w = 0; np_ = 0
        for q in np.flatnonzero(B0 & (L < U)):
            if time.time() - t1 > TB: break
            np_ += 1; r = []
            for v in (0.0, 1.0):
                a, b = L.copy(), U.copy(); a[q] = b[q] = v; g, a, b, o2 = run(a, b, [q], 0); w += int(o2[0]); r.append((a, b) if g else None)
            if r[0] and r[1]: pl_ = np.maximum(pl_, np.minimum(r[0][0], r[1][0])); pu_ = np.minimum(pu_, np.maximum(r[0][1], r[1][1]))
            elif r[0] or r[1]: a, b = r[0] or r[1]; pl_ = np.maximum(pl_, a); pu_ = np.minimum(pu_, b)
        d1, d2 = diff(pl_, pu_, L, U); R["probe"] = dict(probed=np_, of=int((B0 & (L < U)).sum()), work=w, bin=int((d1 | d2)[B0].sum()), other=int(d1[~B0].sum() + d2[~B0].sum())); R["lp"]["probe"] = val(pl_, pu_) if (pl_ <= pu_ + 1e-6).all() else None
        for k in ARMS: d1, d2 = diff(*RT[k], pl_, pu_); R["root_" + k].update(notprobe_bin=int((d1 | d2)[B0].sum()), notprobe_other=int(d1[~B0].sum() + d2[~B0].sum()))
        return R
    # ダイブ
    h2 = highspy.Highs(); h2.setOptionValue("output_flag", False); h2.setOptionValue("threads", 1); lp.integrality_ = []; h2.passModel(lp); idx = np.arange(n, dtype=np.int32)
    if os.environ.get("VI_CUT"):  # ノードの LP だけを、根のカット入り (cutlp.py) に差し替える。伝播と腕は元の行のまま
        hc = highspy.Highs(); hc.setOptionValue("output_flag", False); hc.readModel(str(PD / f"{P}.cut.mps")); q = hc.getLp(); q.integrality_ = []
        assert q.num_col_ == n and np.allclose(np.array(q.col_cost_), c); R["cut_rows"] = q.num_row_; h2.passModel(q)
    if z < 1e20 and len(j): h2.addRow(-1e30, z, len(j), j.astype(np.int32), c[j])
    h2.setOptionValue("time_limit", 1e30)
    def lps(l, u):
        h2.changeColsBounds(n, idx, np.where(l <= -1e20, -highspy.kHighsInf, l), np.where(u >= 1e20, highspy.kHighsInf, u)); h2.setOptionValue("time_limit", h2.getRunTime() + 20.0); h2.run(); s = h2.getModelStatus()
        return "ok" if s == highspy.HighsModelStatus.kOptimal else "inf" if s == highspy.HighsModelStatus.kInfeasible else "?", np.array(h2.getSolution().col_value)
    rng = random.Random(1); bs = dict(nodes=0, dives=0, dead_prop=0, dead_lp=0, work=0); res = {k: dict(nodes=0, bin=0, other=0, dead=0, dead_early=0, xcut=0, dvbin=0, dvother=0, vi=0) for k in ARMS}; t1 = time.time(); s0, x0 = lps(L, U); nd = 0
    while s0 == "ok" and time.time() - t1 < TB and nd < 30:
        nd += 1; l, u, x = L.copy(), U.copy(), x0; seen = {k: (RT[k][0].copy(), RT[k][1].copy()) for k in ARMS}; bs["dives"] += 1
        while time.time() - t1 < TB:
            f = np.flatnonzero(INT & (u - l > 0.5) & (np.abs(x - np.round(x)) > 1e-6))
            if not len(f): break
            jj = int(rng.choice(f)); fr = x[jj] - np.floor(x[jj]); up = rng.random() < fr; l1, u1 = l.copy(), u.copy()
            if up: l1[jj] = np.ceil(x[jj])
            else: u1[jj] = np.floor(x[jj])
            ok, l, u, o1 = run(l1, u1, [jj], 0); bs["nodes"] += 1; bs["work"] += int(o1[0])
            if not ok: bs["dead_prop"] += 1; break
            tt = time.time(); s, x = lps(l, u); bs["lp_secs"] = bs.get("lp_secs", 0) + time.time() - tt
            if s == "?": break
            for k, w in ARMS.items():
                tt = time.time(); g, a, b, o2 = run(l, u, none, w); q = res[k]; q["secs"] = q.get("secs", 0) + time.time() - tt; q["vi"] += int(o2[1])
                if not g: q["dead"] += 1; q["dead_early"] += s == "ok"; continue
                d1, d2 = diff(a, b, np.maximum(l, RT[k][0]), np.minimum(u, RT[k][1])); q["nodes"] += bool(d1.any() or d2.any()); q["bin"] += int((d1 | d2)[B0].sum()); q["other"] += int(d1[~B0].sum() + d2[~B0].sum())
                sl, su = seen[k]; e1, e2 = diff(a, b, np.maximum(l, sl), np.minimum(u, su)); q["dvbin"] += int((e1 | e2)[B0].sum()); q["dvother"] += int(e1[~B0].sum() + e2[~B0].sum()); np.maximum(sl, a, out=sl); np.minimum(su, b, out=su)
                if s == "ok":
                    t = 1e-6 * np.maximum(1, np.abs(x)); xc = bool((((x < a - t) & d1) | ((x > b + t) & d2)).any()); q["xcut"] += xc
                    if GAIN and k == "obj":  # LP の値が打ち切りまでの隙間のうち何割上がるか (不能・打ち切り越えは 1)
                        bs.setdefault("gain", []); o0 = float(c @ x)
                        if xc: s2, x2 = lps(a, b); bs["gain"].append(1.0 if s2 == "inf" else 0.0 if s2 != "ok" else min(1.0, (float(c @ x2) - o0) / max(1e-9, z - o0)))
            if s != "ok": bs["dead_lp"] += 1; break
    R.update(base=bs, **res, secs=round(time.time() - T0, 1)); return R
for p in sys.argv[4:]:
    if not (PD / f"{p}.pre3.mps").exists(): print(p, "書き出しなし", flush=True); continue
    try: d = one(p)
    except Exception as e: print(p, "失敗", repr(e)[:200], flush=True); continue
    open(Path(__file__).with_name("vi_root.jsonl" if ROOT else "vi_cut.jsonl" if os.environ.get("VI_CUT") else "vi_gain.jsonl" if GAIN else "vi.jsonl"), "a").write(json.dumps(d, ensure_ascii=False, default=float) + "\n"); print(json.dumps(d, ensure_ascii=False, default=float), flush=True)
