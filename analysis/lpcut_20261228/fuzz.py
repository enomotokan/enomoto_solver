"""LPCUT の専用 fuzz: python fuzz.py <版> <スレッド> <件数> <始めの種> <腕>。始めの種が偶数なら前処理などを切る。HiGHS と状態・目的値を照合する。
0-1 の列に大 M・ナップサック・衝突・被覆の行と、連続列が打ち消し合う等式の鎖 (在庫) を混ぜ、2 本以上の行をまたぐ矛盾が出やすい形にする"""
import os, sys

ver, T, N, S0, ARM = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
for k in [k for k in os.environ if k.startswith("ENOMOTO_")]:
    del os.environ[k]
# 前処理・根の前の LCG・早い解探しで解けてしまわないように切り、根のカットのループまで必ず通す
OFF = dict(ENOMOTO_MIP_NO_PRESOLVE="1", ENOMOTO_MIP_PRELCG="0", ENOMOTO_MIP_ROOTLCG="0", ENOMOTO_MIP_NO_FJ="1", ENOMOTO_MIP_NO_TRIVIAL="1", ENOMOTO_MIP_NO_LP_PROBE="1", ENOMOTO_MIP_NO_ROOT_OBJ_PROBE="1") if S0 % 2 == 0 else {}
if "a" in ARM:
    OFF["ENOMOTO_T_MIP_CUT_ROUNDS"] = "1"  # `a` は周の上限で止まった後を通す
os.environ.update(OFF, ENOMOTO_MIP_THREADS=T, ENOMOTO_MIP_LPCUT=ARM, ENOMOTO_MIP_REL_GAP="1e-9", OPENBLAS_NUM_THREADS="1")
sys.path.insert(0, ver)
import numpy as np
import highspy
from enomoto_solver import Model

INF = float("inf")


def make(s):
    r = np.random.default_rng(s)
    nb, nt = int(r.integers(12, 41)), int(r.integers(2, 9))
    ng = int(r.integers(0, 3))
    n = nb + 2 * nt + ng  # 0-1、流れ f・在庫 s、一般の整数
    c = np.zeros(n)
    c[:nb] = r.integers(-9, 20, nb)
    c[nb:nb + nt] = r.integers(-3, 4, nt)
    c[nb + nt:nb + 2 * nt] = r.integers(0, 3, nt)
    c[nb + 2 * nt:] = r.integers(-4, 5, ng)
    lo, up = np.zeros(n), np.ones(n)
    up[nb:nb + 2 * nt] = r.integers(5, 40, 2 * nt)
    up[nb + 2 * nt:] = r.integers(2, 6, ng)
    if r.random() < 0.3:
        lo[nb:nb + nt] = -up[nb:nb + nt]  # 打ち消し合う符号
    A, l, u = [], [], []

    def row(t, a, b):
        v = np.zeros(n)
        for j, w in t:
            v[j] += w
        A.append(v)
        l.append(a)
        u.append(b)

    for t in range(nt):  # 在庫の等式 s_{t-1} + f_t − s_t = 需要、f_t ≤ M y_t
        d = float(r.integers(0, 12))
        e = [(nb + t, 1.0), (nb + nt + t, -1.0)] + ([(nb + nt + t - 1, 1.0)] if t else [])
        row(e, d, d)
        k = r.choice(nb, int(r.integers(1, 4)), replace=False)
        row([(nb + t, 1.0)] + [(int(j), -float(r.integers(3, 25))) for j in k], -INF, 0.0)
    for _ in range(int(r.integers(4, 22))):
        k = r.choice(nb, int(r.integers(2, min(nb, 9))), replace=False)
        w = r.integers(1, 15, len(k)).astype(float)
        q = r.random()
        if q < 0.35:
            row(list(zip(k, w)), -INF, float(int(w.sum() * r.uniform(0.3, 0.8))))
        elif q < 0.55:
            row(list(zip(k, w)), float(int(w.sum() * r.uniform(0.2, 0.6))), INF)
        elif q < 0.75:
            row([(j, 1.0) for j in k], -INF, 1.0)
        elif q < 0.9:
            row([(j, 1.0) for j in k[:-1]] + [(k[-1], -1.0)], 0.0, INF)
        else:
            row(list(zip(k, w * r.choice([-1, 1], len(k)))) + [(nb + nt + int(r.integers(nt)), 1.0)], -INF, float(r.integers(3, 20)))
    for g in range(ng):
        k = r.choice(nb, 3, replace=False)
        row([(nb + 2 * nt + g, float(r.integers(1, 5)))] + [(int(j), float(r.integers(-6, 7))) for j in k], -INF, float(r.integers(2, 12)))
    integ = np.r_[np.ones(nb), np.zeros(2 * nt), np.ones(ng)]
    return c, np.array(A), np.array(l), np.array(u), lo, up, integ


def highs(c, A, l, u, lo, up, it):
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("mip_abs_gap", 1e-9)
    for j in range(len(c)):
        h.addVar(float(lo[j]), float(up[j]))
        h.changeColCost(j, float(c[j]))
        if it[j]:
            h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for a, x, y in zip(A, l, u):
        k = np.flatnonzero(a)
        h.addRow(float(x), float(y), len(k), k.astype(np.int32), a[k])
    h.run()
    return h.getModelStatus() == highspy.HighsModelStatus.kOptimal, h.getInfo().objective_function_value


bad = opt = 0
for s in range(S0, S0 + N):
    c, A, l, u, lo, up, it = make(s)
    ok, z = highs(c, A, l, u, lo, up, it)
    m = Model()
    v = [m.add_variable(int if it[j] else float, float(lo[j]), float(up[j])) for j in range(len(c))]
    m.set_objective(sum((float(a) * x for a, x in zip(c, v)), 0.0 * v[0]))
    for a, x, y in zip(A, l, u):
        e = sum(float(a[j]) * v[j] for j in np.flatnonzero(a))
        m.add_constraint(e == float(x) if x == y else e <= float(y) if y < INF else e >= float(x))
    r = m.solve(mip_rel_gap=1e-9, threads=int(T))
    good, f = r.status == "optimal", r.objective
    opt += ok
    if good != ok or ok and abs(f - z) > 1e-5 * (1 + abs(z)):
        bad += 1
        print("bad", s, ok, z, r.status, f, flush=True)
print(f"終わり 件数 {N} 最適 {opt} 誤り {bad}")
