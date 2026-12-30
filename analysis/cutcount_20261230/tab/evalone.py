"""1 問・1 点の数え: python evalone.py <接頭辞> <a|b> [LP の秒] → JSON 1 行。腕の LP の値は HiGHS の双対単体法 (元の基底から)。"""
import sys, os, glob, json, time
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np, scipy.sparse as sp, highspy
from pathlib import Path
import tabcut
pre, pt = sys.argv[1], sys.argv[2]; TL = float(sys.argv[3]) if len(sys.argv) > 3 else 25
R = Path(__file__).resolve().parents[3]; name = os.path.basename(pre)[:-1]
bs = sorted(glob.glob(pre + "_b*.bin"), key=lambda p: int(p[:-4].rsplit("_b", 1)[1])); path = pre + "_a.bin" if pt == "a" else bs[-1]
rs = 0 if pt == "a" else int(path[:-4].rsplit("_b", 1)[1]); d = tabcut.load(path); n, m = d["n"], d["m"]; out = dict(p=name, pt=pt, restarts=rs, n=n, m=m, m0=d["m0"], nnz=int(d["A"].nnz), ncont=int((~d["cut_int"]).sum()))

def zstar():
    v = json.load(open(R / "analysis/rel240c_20261204/solu.json")); v = v.get(name)
    if isinstance(v, (int, float)): return float(v)
    for l in open(R / "scripts/miplib2017-v31.solu"):
        t = l.split()
        if len(t) > 2 and t[1] == name and t[0] in ("=opt=", "=best="): return float(t[2])
def lpmodel():
    A = d["A"]; h = highspy.Highs()
    for k, v in dict(output_flag=False, threads=1, presolve="off", solver="simplex", time_limit=TL).items(): h.setOptionValue(k, v)
    lp = highspy.HighsLp(); lp.num_col_, lp.num_row_ = n, m; lp.col_cost_ = d["cost"]; lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_ = d["lo"], d["up"], d["rlo"], d["rup"]
    lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = A.indptr, A.indices, A.data; h.passModel(lp); return h
S = highspy.HighsBasisStatus; h = lpmodel(); inb = np.zeros(n + m, bool); inb[d["basis"]] = True; z = np.concatenate([d["x"], d["A"] @ d["x"]]); lo = np.concatenate([d["lo"], d["rlo"]]); up = np.concatenate([d["up"], d["rup"]])
stt = [S.kBasic if b else (S.kZero if l < -1e20 and u > 1e20 else S.kLower if abs(v - l) <= abs(u - v) else S.kUpper) for b, v, l, u in zip(inb, z, lo, up)]
hb = highspy.HighsBasis(); hb.col_status, hb.row_status, hb.valid = stt[:n], stt[n:], True
if len(d["basis"]) != m: print(json.dumps({**out, "err": "基底なし"})); sys.exit()
h.setBasis(hb); h.run(); z0 = h.getInfo().objective_function_value; out["z0"], out["z0_dump"] = z0, float(d["obj"]); B0 = h.getBasis(); s = h.getSolution(); dj = np.concatenate([s.col_dual, s.row_dual])
da = d if pt == "a" else tabcut.load(pre + "_a.bin"); zs = zstar(); base = float(da["obj"]); zi = None if zs is None else zs * d["sense"] - d["offset"] * (1 if d["sense"] > 0 else 1) ; out["zstar"] = zs; out["base"] = base; out["off"], out["sense"], out["off_a"] = float(d["offset"]), float(d["sense"]), float(da["offset"])
t0 = time.perf_counter(); cuts, st, t = tabcut.generate(d, dj); out["gen"] = time.perf_counter() - t0; out["st"] = st
def mat(c): return (sp.csr_matrix((np.concatenate([x[1] for x in c]), np.concatenate([x[0] for x in c]), np.concatenate([[0], np.cumsum([len(x[0]) for x in c])])), shape=(len(c), n)), np.array([x[2] for x in c])) if c else (sp.csr_matrix((0, n)), np.zeros(0))
P = {k: mat(c) for k, c in cuts.items()}; P["C"] = (d["C"], d["crhs"]); out["nC"], out["nnzC"] = d["C"].shape[0], float(d["C"].nnz / max(1, d["C"].shape[0]))
# 検査: 前処理の後の問題の実行可能解で、その点の LP の境界の中のもの。(b) の境界は暫定解の値で締まっている (それより悪い解は入らない) ので、
# はじめの解が LP の外なら、列の境界をその点のものに置き換えて解き直す。それでも外なら検査なし (viol を書かない) とする
def refsol(tight, tl):
    g = highspy.Highs()
    for k, v in dict(output_flag=False, threads=1, time_limit=tl, mip_feasibility_tolerance=1e-9, mip_rel_gap=1e-3).items(): g.setOptionValue(k, v)
    g.readModel(f"{pre}_pre{rs}.mps")
    if tight: g.changeColsBounds(n, np.arange(n, dtype=np.int32), d["lo"], d["up"])
    g.run(); x = np.array(g.getSolution().col_value) if g.getInfo().primal_solution_status == 2 else None
    if x is None: return None, None
    q = d["is_int"]; x[q] = np.rint(x[q]); ac = d["A"] @ x; return x, max(0, float(np.max(np.concatenate([d["lo"] - x, x - d["up"], d["rlo"] - ac, ac - d["rup"]]))))
rt = float(os.environ.get("REFT", 30)); x, vl = refsol(False, rt)
if x is None or vl > 1e-6:
    x2, v2 = refsol(True, 1.5 * rt)
    if x2 is not None: x, vl = x2, v2; out["ref_tight"] = True
if x is not None: out["ref_obj"], out["ref_lpviol"] = float(d["cost"] @ x), vl
if x is not None and vl <= 1e-6:
    out["viol"] = {}; X_REF = x.copy()
    for k, (A, b) in P.items():
        if len(b): nr = np.sqrt(np.asarray(A.multiply(A).sum(1)).ravel()); v = (A @ x - b) / np.maximum(nr, 1e-12); out["viol"][k] = [int((v > 1e-6).sum()), float(v.max())]
def arm(ks):
    t1 = time.perf_counter(); r = {}; h.setBasis(B0)
    for k in ks:
        A, b = P[k]
        if len(b): h.addRows(len(b), np.full(len(b), -highspy.kHighsInf), b, A.nnz, A.indptr[:-1].astype(np.int32), A.indices.astype(np.int32), A.data)
    N = h.getNumRow() - m
    if N == 0: return dict(z=z0, ok=True, n=0)
    hb2 = highspy.HighsBasis(); hb2.col_status, hb2.row_status, hb2.valid = list(B0.col_status), list(B0.row_status) + [S.kBasic] * N, True
    h.setBasis(hb2); h.setOptionValue("time_limit", h.getRunTime() + TL); h.run(); i = h.getInfo(); ms = h.modelStatusToString(h.getModelStatus()); z = i.objective_function_value if ms in ("Optimal", "Time limit reached") else None
    r = dict(z=z, ok=ms == "Optimal", st=ms, n=N, it=i.simplex_iteration_count, sec=time.perf_counter() - t1); h.deleteRows(N, np.arange(m, m + N, dtype=np.int32)); h.setBasis(B0); return r
out["arm"] = {"+".join(ks): arm(ks) for ks in (("C",), ("C", "G"), ("C", "G", "L"), ("C", "G", "R"), ("C", "G", "R", "RL"), ("C", "G", "L", "R", "RL"), ("G",), ("G", "L"), ("G", "R"))}
if os.environ.get("CTRL"):
    # 対照 G2: C+G を足して解き直した LP の単体表から GMI をもう 1 回作る (今の種類のカットを 1 ラウンド増やしただけの伸び)
    t1 = time.perf_counter(); A2 = sp.vstack([P["C"][0], P["G"][0]]).tocsr(); b2 = np.concatenate([P["C"][1], P["G"][1]]); N = len(b2)
    h.addRows(N, np.full(N, -highspy.kHighsInf), b2, A2.nnz, A2.indptr[:-1].astype(np.int32), A2.indices.astype(np.int32), A2.data)
    hb2 = highspy.HighsBasis(); hb2.col_status, hb2.row_status, hb2.valid = list(B0.col_status), list(B0.row_status) + [S.kBasic] * N, True
    h.setBasis(hb2); h.setOptionValue("time_limit", h.getRunTime() + TL); h.run(); ok2 = h.modelStatusToString(h.getModelStatus()) == "Optimal"; x = np.array(h.getSolution().col_value); bs2 = h.getBasis(); rs2 = np.array([v == S.kBasic for v in bs2.row_status]); h.deleteRows(N, np.arange(m, m + N, dtype=np.int32)); h.setBasis(B0)
    if ok2:
        keep = np.concatenate([np.ones(m, bool), ~rs2[m:]]); K = keep[m:]; d2 = dict(d); d2["A"] = sp.vstack([d["A"], A2[K]]).tocsr(); d2["m"] = m + int(K.sum()); d2["rlo"] = np.concatenate([d["rlo"], np.full(K.sum(), -np.inf)]); d2["rup"] = np.concatenate([d["rup"], b2[K]]); d2["x"] = x
        col = np.array([v == S.kBasic for v in bs2.col_status]); d2["basis"] = np.concatenate([np.flatnonzero(col), n + np.flatnonzero(rs2[keep])]); c2, s2, _ = tabcut.generate(d2, None, budget=(8, 0, 0, 0)); P["G2"] = mat(c2["G"]); out["st"]["G2"] = {**s2["G"], "sec_all": time.perf_counter() - t1}
        if "viol" in out and c2["G"]: v = P["G2"][0] @ X_REF - P["G2"][1]; out["viol"]["G2"] = [int((v > 1e-6).sum()), float(v.max())]
        out["arm"]["C+G+G2"], out["arm"]["C+G+G2+L"], out["arm"]["C+G+G2+L+R+RL"] = arm(("C", "G", "G2")), arm(("C", "G", "G2", "L")), arm(("C", "G", "G2", "L", "R", "RL"))
print(json.dumps(out, ensure_ascii=False))
