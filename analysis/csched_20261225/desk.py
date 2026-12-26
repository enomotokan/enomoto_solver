"""机上: csched (累積資源 1 本・時間添字) に順序づけの推論を 1 つずつ当て、根と浅いノードで消える開始時刻と、行き止まりの検出の深さを数える。
使い方: python3 desk.py 問題 打ち切り値 [ダイブの数] [種]
推論 (どれも、仕事ごとの開始時刻の候補の集合 dom の上で動く。左の決定だけから不動点まで回す):
  row  : 元の行の境界の伝播 (z の差分の行・割り当ての行・s の行・目的の行)。GUB (仕事ごとに 1 つ) を知っている形
  tt   : z を消して足し上げた行 Σ_j r_j·[j が t に動いている] ≤ C の伝播 (time-table と同じ)
  nfl  : tt + not-first / not-last
  er   : tt + エネルギー推論 (全部の区間 [a,b)。edge finding を含む強さ)
  erx  : tt + nfl + er
  lp   : 決定と打ち切り値を入れた LP が実行不能か (消える開始時刻は被約費用でなく、根だけ全列の試し固定で数える)
"""
import sys, re, json, random
import numpy as np, highspy
P, CUT = sys.argv[1], float(sys.argv[2])
ND = int(sys.argv[3]) if len(sys.argv) > 3 else 40
SEED = int(sys.argv[4]) if len(sys.argv) > 4 else 1
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
h.readModel(f"/home/user/enomoto_solver/.miplib_cache/{P}.mps")
lp = h.getLp(); n = lp.num_col_; A = lp.a_matrix_; nm = lp.col_names_; rn = lp.row_names_
X = {}; T = 0
for j in range(n):
    m = re.fullmatch(r"x#(\d+)#(\d+)", nm[j])
    if m: X[int(m[1]), int(m[2])] = j
rows = {}
for j in range(n):
    for k in range(A.start_[j], A.start_[j + 1]): rows.setdefault(A.index_[k], []).append((j, A.value_[k]))
R, DUR, OFF = {}, {}, {}
for i, r in rows.items():
    m = re.fullmatch(r"c01_(\d+)", rn[i])
    if m:
        t = int(m[1]); T = max(T, t)
        for j, a in r:
            q = re.fullmatch(r"x#(\d+)#(\d+)", nm[j])
            if q:
                u, s = int(q[1]), int(q[2])
                if s == t: assert a < 0; R[u] = -a
                else: DUR.setdefault(u, t - s); assert DUR[u] == t - s, (rn[i], nm[j])
    m = re.fullmatch(r"c03_(\d+)", rn[i])
    if m: OFF[int(m[1])] = lp.row_lower_[i]  # 目的の列 − s_j ≥ OFF_j
N = sorted(R); C = max(lp.col_upper_[j] for j in range(n) if nm[j].startswith("z#")); MK = P == "csched008" or "mksp" in nm
for u in N: DUR.setdefault(u, int(OFF[u]) if MK else None)
H = T + 1 + max(DUR[u] for u in N if DUR[u])
r = np.array([R[u] for u in N]); d = np.array([DUR[u] for u in N]); nj = len(N)
off = np.array([OFF[u] for u in N])
base = np.zeros((nj, H), bool)
for (u, s), j in X.items(): base[N.index(u), s] = True
starts = np.arange(H)
print(P, "仕事", nj, "容量", C, "時刻", T, "要求", sorted(r.tolist()), "\n長さ", d.tolist(), "\n幅", base.sum(1).tolist(), "総エネルギー", float((r * d).sum()), "/", C * T)

cov = np.zeros((nj, H, H), bool)  # cov[j,s,t]: s に始めると t に動いている
for j in range(nj):
    for s in range(H): cov[j, s, s:min(H, s + d[j])] = True

def objcut(dom):
    """目的の打ち切り。返り値 False = 矛盾"""
    ch = False
    val = starts[None, :] + off[:, None]
    if MK: bad = dom & (val > CUT + 1e-6)
    else:
        lo = np.where(dom, np.maximum(val, 0), 1e9).min(1); bad = dom & (np.maximum(val, 0) - lo[:, None] + lo.sum() > CUT + 1e-6)
    if bad.any(): dom &= ~bad; ch = True
    return ch

def tt(dom):
    must = np.zeros((nj, H), bool)
    for j in range(nj): must[j] = cov[j][dom[j]].all(0)
    hgt = (r[:, None] * must).sum(0)
    if (hgt > C + 1e-6).any(): return None
    ch = False
    for j in range(nj):
        full = hgt - r[j] * must[j] + r[j] > C + 1e-6
        if full.any():
            bad = dom[j] & cov[j][:, full].any(1)
            if bad.any(): dom[j] &= ~bad; ch = True
    return ch

# 元の行の伝播: z の境界を持つ。1 本の行 z_t = z_{t-1} + Σ r x_{j,t} − Σ r x_{j,t−d}。仕事ごとに高々 1 つ (GUB) を使う
def rowprop(dom, z):
    ch = False; lo, up = z
    one = dom.sum(1) == 1
    for t in list(range(1, T + 1)) + list(range(T, 0, -1)):
        on = dom[:, t]; tm = t - d; off_ = np.where((tm >= 0), dom[np.arange(nj), np.maximum(tm, 0)], False)
        # 仕事 j の寄与の範囲: 候補が {t} だけなら +r、{t-d} だけなら −r、どちらもなければ 0
        others = dom.sum(1) - on - off_
        mn = np.where(off_, -r, np.where(others > 0, 0, np.where(on, r, 0))); mx = np.where(on, r, np.where(others > 0, 0, np.where(off_, -r, 0)))
        mn = np.where(off_ , -r, mn); smn, smx = mn.sum(), mx.sum()
        if t - 1 >= 0:
            a = max(lo[t], lo[t - 1] + smn); b = min(up[t], up[t - 1] + smx)
            c_ = max(lo[t - 1], a - smx); e = min(up[t - 1], b - smn)
            if a > lo[t] + 1e-6 or b < up[t] - 1e-6 or c_ > lo[t - 1] + 1e-6 or e < up[t - 1] - 1e-6: ch = True
            lo[t], up[t], lo[t - 1], up[t - 1] = a, b, c_, e
            if a > b + 1e-6 or c_ > e + 1e-6: return None
        dlo, dhi = lo[t] - up[t - 1], up[t] - lo[t - 1]
        for j in np.nonzero(on | off_)[0]:
            if on[j] and smn - mn[j] + r[j] > dhi + 1e-6: dom[j, t] = False; ch = True
            if off_[j] and smx - mx[j] - r[j] < dlo - 1e-6: dom[j, tm[j]] = False; ch = True
            if on[j] or off_[j]:
                # t にも t−d にも始めない形 (寄与 0) が許されないなら、ほかの候補を消す
                if smn - mn[j] > dhi + 1e-6 or smx - mx[j] < dlo - 1e-6:
                    keep = np.zeros(H, bool); keep[t] = True
                    if tm[j] >= 0: keep[tm[j]] = True
                    if (dom[j] & ~keep).any(): dom[j] &= keep; ch = True
            if not dom[j].any(): return None
    return ch

# 区間 [a,b) の中のエネルギー: 開始 s のとき r_j·|[s,s+d)∩[a,b)|
AB = None
def er(dom):
    ch = False
    est = np.array([starts[dom[j]].min() for j in range(nj)]); lst = np.array([starts[dom[j]].max() for j in range(nj)])
    a = np.unique(np.concatenate([est, lst, est + d, lst + d])); b = a
    aa, bb = np.meshgrid(a, b, indexing="ij"); m = bb > aa; aa, bb = aa[m], bb[m]
    tot = np.zeros(len(aa)); mine = []
    for j in range(nj):
        s = starts[dom[j]]
        ov = np.maximum(0, np.minimum(s[:, None] + d[j], bb[None]) - np.maximum(s[:, None], aa[None]))
        mn = ov.min(0); mine.append((s, ov, mn)); tot += r[j] * mn
    cap = C * (bb - aa)
    if (tot > cap + 1e-6).any(): return None
    for j in range(nj):
        s, ov, mn = mine[j]
        bad = (r[j] * (ov - mn[None]) > (cap - tot)[None] + 1e-6).any(1)
        if bad.any(): dom[j, s[bad]] = False; ch = True
    return ch

def nfl(dom):
    """累積の not-first (と、時間を裏返した not-last)"""
    ch = False
    est = np.array([starts[dom[j]].min() for j in range(nj)]); lst = np.array([starts[dom[j]].max() for j in range(nj)])
    e = r * d
    for rev in (0, 1):
        E, L = (est, lst + d) if not rev else (-(lst + d), -est)  # 開始の下限・終わりの上限
        ect = E + d; new = E.copy()
        for i in range(nj):
            for lct in np.unique(L):
                # Ω = {j≠i: L_j ≤ lct, ect_j > E_i, E_j ≥ e0}、e0 を大きい方から
                idx = np.nonzero((L <= lct) & (ect > E[i]))[0]; idx = idx[idx != i]
                if len(idx) == 0: continue
                idx = idx[np.argsort(-E[idx])]; en = 0; me = 10**9
                for k, q in enumerate(idx):
                    en += e[q]; me = min(me, ect[q])
                    if E[q] > E[i]: continue  # est_Ω ≤ est_i
                    if en + r[i] * (min(ect[i], lct) - E[q]) > C * (lct - E[q]) + 1e-6: new[i] = max(new[i], me)
        up = new > E
        for i in np.nonzero(up)[0]:
            bad = dom[i] & ((starts < new[i]) if not rev else (starts + d[i] > -new[i]))
            if bad.any(): dom[i] &= ~bad; ch = True
            if not dom[i].any(): return None
    return ch

def fix(dom0, kind):
    dom = dom0.copy(); z = (np.zeros(H), np.full(H, C))
    z[1][0] = z0up
    while True:
        ch = objcut(dom)
        if not dom.any(1).all(): return None
        fs = {"obj": [], "row": [lambda x: rowprop(x, z)], "tt": [tt], "nfl": [tt, nfl], "er": [tt, er], "erx": [tt, nfl, er]}[kind]
        for f in fs:
            q = f(dom)
            if q is None or not dom.any(1).all(): return None
            ch |= q
        if not ch: return dom

z0 = nm.index("z#0") if "z#0" in nm else None
z0up = lp.col_upper_[z0] if z0 is not None else 0.0
KINDS = ["obj", "row", "tt", "nfl", "er", "erx"]
objc = [(j, lp.col_cost_[j]) for j in range(n) if lp.col_cost_[j]]
h.relax = None
for j in range(n): h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
h.run(); print("LP の値", h.getObjectiveValue())
h.addRow(-highspy.kHighsInf, CUT, len(objc), np.array([j for j, _ in objc], np.int32), np.array([c for _, c in objc]))
def lpfeas(dom):
    """dom の外を 0 に固めた LP。(実行可能か, x)"""
    cols = np.array(list(X.values()), np.int32); up = np.array([1.0 if dom[N.index(u), s] else 0.0 for (u, s) in X])
    h.changeColsBounds(len(cols), cols, np.zeros(len(cols)), up)
    h.run(); st = h.getModelStatus()
    if st == highspy.HighsModelStatus.kInfeasible: return False, None
    return True, np.array(h.getSolution().col_value)

if __name__ == "__main__":
    out = {"problem": P, "cut": CUT, "root": {}, "dives": []}
    tot0 = int(base.sum()); D0 = {}
    for k in KINDS:
        D0[k] = fix(base, k); out["root"][k] = None if D0[k] is None else int(D0[k].sum())
    print("根: 開始時刻の候補", tot0, "→", out["root"])
    ok, x = lpfeas(D0["obj"]); print("根の LP (打ち切り値つき)", "実行可能" if ok else "実行不能")
    if ok:
        c = 0; dom = D0["obj"]
        for j in range(nj):
            for s in starts[dom[j]]:
                y = dom.copy(); y[j] = False; y[j, s] = True
                c += not lpfeas(y)[0]
        out["root"]["lp_probe_removed"] = c; print("根: LP の試し固定で消える候補", c, "/", int(dom.sum()))
    rng = random.Random(SEED)
    for q in range(ND if ok else 0):
        dec = base.copy(); fail = {}; rec = []
        for depth in range(1, nj + 1):
            dob = fix(dec, "obj")
            ok1, x = (False, None) if dob is None else lpfeas(dob)
            if not ok1: fail.setdefault("lp", depth - 1); break
            # LP の値を確率として、まだ決まっていない仕事を 1 つ選び、開始時刻を 1 つに決める
            fr = [j for j in range(nj) if dec[j].sum() > 1]
            if not fr: break
            j = rng.choice(fr); cs = starts[dec[j]]; w = [max(0.0, x[X[N[j], int(s)]]) for s in cs]
            s = rng.choices(list(cs), [v + 1e-9 for v in w])[0]
            dec[j] = False; dec[j, s] = True
            e = {}
            for k in KINDS:
                if k in fail: continue
                dm = fix(dec, k)
                if dm is None: fail[k] = depth
                else: e[k] = int(dm.sum())
            # tt・erx の候補を入れた LP も見る
            for k in ("tt", "erx"):
                if k in fail: fail.setdefault("lp+" + k, depth)
                elif "lp+" + k not in fail and not lpfeas(fix(dec, k))[0]: fail["lp+" + k] = depth
            rec.append(e)
        # lp は決定を入れた次の回で見るので、その深さに直してある
        out["dives"].append({"fail": fail, "rec": rec}); print(q, fail, flush=True)
    json.dump(out, open(f"/home/user/enomoto_solver/analysis/csched_20261225/desk_{P}_{int(CUT)}_{SEED}.json", "w"))
