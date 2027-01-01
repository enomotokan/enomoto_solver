"""数えと選び直し: python3 ana.py <置き場> [問題 ...]。4 本並べ。1 回 (書き出し 1 つ) ごとに ana.jsonl へ 1 行。済みの回は飛ばす。"""
import glob, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np, scipy.sparse as sp, highspy
from scipy.stats import spearmanr
from lib import Dump, Proj, Sel, gram
D = Path(__file__).resolve().parent; S = Path(sys.argv[1]); OUT = D / os.environ.get("OUT", "ana.jsonl"); KMAX = 5000; LPT = float(os.environ.get("LPT", "60"))
ARMS = ("raw", "par", "eff", "both", "sham")

class LP:
    def __init__(s, d, idx):
        """idx: 足す候補の番号 (必ず入れる組は d.C の nc 以降)"""
        s.d = d; h = s.h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("presolve", "off"); h.setOptionValue("solver", "simplex"); h.setOptionValue("time_limit", LPT)
        lp = highspy.HighsLp(); lp.num_col_, lp.num_row_ = d.n, d.m; lp.col_cost_, lp.col_lower_, lp.col_upper_ = d.c, d.lo, d.up; lp.row_lower_, lp.row_upper_ = d.rlo, d.rup
        lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = d.A.indptr, d.A.indices, d.A.data; h.passModel(lp)
        if len(d.basis) == d.m:
            b = highspy.HighsBasis(); B = highspy.HighsBasisStatus; isb = np.zeros(d.n + d.m, bool); isb[d.basis] = True; act = d.A @ d.x
            lowc = np.abs(d.x - d.lo) <= np.abs(d.up - d.x); lowr = np.abs(act - d.rlo) <= np.abs(d.rup - act)
            b.col_status = [B.kBasic if isb[j] else B.kLower if (lowc[j] and np.isfinite(d.lo[j])) else B.kUpper if np.isfinite(d.up[j]) else B.kZero for j in range(d.n)]
            b.row_status = [B.kBasic if isb[d.n + i] else B.kLower if (lowr[i] and np.isfinite(d.rlo[i])) else B.kUpper if np.isfinite(d.rup[i]) else B.kZero for i in range(d.m)]
            b.valid = True; h.setBasis(b)
        s.add(idx)
    def add(s, idx):
        C = s.d.C[idx]; k = len(idx)
        if k: s.h.addRows(k, np.full(k, -highspy.kHighsInf), s.d.rhs[idx], C.nnz, C.indptr[:-1].astype(np.int32), C.indices.astype(np.int32), C.data)
    def run(s):
        s.h.run()
        if s.h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return None, None
        return s.h.getInfo().objective_function_value, np.array(s.h.getSolution().col_value)

def one(pre):
    t0 = time.time(); d = Dump(pre); q = Path(pre).name; r = dict(problem=q[:-4], k=int(q[-3:]), **d.meta, n=d.n, m=d.m, m0=d.m0, neq=len(d.eq), nfix=int((~d.free).sum()), ngd=d.ngd, nfixg=int((d.glo >= d.gup).sum()), ncand=d.nc, K=len(d.chosen), obj=float(d.obj), lp0=float(d.sense * (d.obj + d.offset)))
    if d.nc > KMAX or not len(d.chosen) or d.nc < 2: return r | dict(skip="候補が多い" if d.nc > KMAX else "候補か選びがない")
    t = time.time(); P = Proj(d.A, d.eq, d.free); r["t_fac"] = time.time() - t; t = time.time(); G, pn, op1, res = gram(d, P); r["t_proj"] = time.time() - t; r["res"] = res
    s = Sel(d, eff=d.eff); C = s.C; G0 = (C @ C.T).toarray(); nn = s.nn; cos0 = np.minimum(np.abs(G0) / np.outer(nn, nn), 1); del G0
    zero = pn < 1e-7 * nn; r["zero"] = int(zero.sum()); pn = np.maximum(pn, 1e-7 * nn); cos1 = np.minimum(np.abs(G) / np.outer(pn, pn), 1); del G
    op0 = np.abs(C @ d.c) / np.maximum(nn * np.linalg.norm(d.c), 1e-300); ra = nn / pn; one_ = np.ones(d.nc); K = len(d.chosen); rng = np.random.default_rng(1)
    # 生の書き直しが実物と一致するか (本数の上限は実物のもの)
    ch0, _, q0 = s.pick(cos0, op0, one_, d.meta["max_cuts"], same=False); first = {}; canon = np.array([first.setdefault((d.rhs[i], C.indices[C.indptr[i]:C.indptr[i + 1]].tobytes(), C.data[C.indptr[i]:C.indptr[i + 1]].tobytes()), i) for i in range(d.nc)])  # 同じカットは最初の番号に寄せる
    r["ndup"] = int((canon != np.arange(d.nc)).sum()); r["match"] = sorted(canon[ch0].tolist()) == sorted(d.chosen.tolist()); r["common"] = len(set(canon[ch0].tolist()) & set(d.chosen.tolist()))
    # 数え
    iu = np.triu_indices(d.nc, 1); a, b = cos0[iu], cos1[iu]; ov = np.maximum(a, b) > 1e-9
    r |= dict(pairs=len(a), mv=int((np.abs(a - b) >= 0.1).sum()), nz=int(ov.sum()), up03=int(((a <= 0.3) & (b > 0.3)).sum()), dn03=int(((a > 0.3) & (b <= 0.3)).sum()), up05=int(((a <= 0.5) & (b > 0.5)).sum()), dn05=int(((a > 0.5) & (b <= 0.5)).sum()),
              same_p=int((b > 1 - 1e-6).sum()), same_r=int((a > 1 - 1e-6).sum()))
    c = d.chosen; iu = np.triu_indices(K, 1); a, b = cos0[np.ix_(c, c)][iu], cos1[np.ix_(c, c)][iu]; r |= dict(ch_pairs=len(a), ch_mv=int((np.abs(a - b) >= 0.1).sum()), ch_same=int((b > 1 - 1e-6).sum()), ch_same_r=int((a > 1 - 1e-6).sum()), ch_p95=int((b > 0.95).sum()))
    lim = {"fc": 0.9, "phase2": 1.0001, "highs": 0.5, "union": 0.5}.get(d.meta["mode"], 0.3); rest = np.setdiff1d(np.arange(d.nc), c); rp = rest[(cos0[np.ix_(rest, c)] > lim).any(1)]
    r |= dict(rej_par=len(rp), rej_ok=int((cos1[np.ix_(rp, c)].max(1) <= lim).sum()) if len(rp) else 0, op_mv=int((np.abs(op0 - op1) >= 0.1).sum()), op0=float(np.median(op0)), op1=float(np.median(op1)))
    r["ratio_q"] = [float(v) for v in np.quantile(ra, [0, .1, .5, .9, 1])]; _, _, q1 = s.pick(cos1, op1, ra, K); sr = lambda u, v: float(spearmanr(u, v)[0]) if len(u) > 2 and np.ptp(u) > 0 and np.ptp(v) > 0 else None
    fq = np.isfinite(q0) & np.isfinite(q1); r["rho_eff"] = sr(s.eff, s.eff * ra); r["rho_score"] = sr(q0[fq], q1[fq])
    if os.environ.get("FORCE"):  # 参考: 一致しない回も、生 = 実物の選びとして使う
        if r["match"]: return r | dict(skip="一致した回")
        r["match"] = True
    elif not r["match"]: return r | dict(secs=time.time() - t0)
    # 選び直し
    sh = rng.permutation(ra); arms = dict(raw=(cos0, op0, one_), par=(cos1, op1, one_), eff=(cos0, op0, ra), both=(cos1, op1, ra), sham=(cos0, op0, sh)); fo = np.arange(d.nc, d.C.shape[0]); mem = {}
    z0, _ = LP(d, fo).run(); r["z0"] = z0
    for arm, (co, o, rt) in arms.items():
        ch, n0, _ = s.pick(co, o, rt, K); ch = d.chosen if arm == 'raw' and os.environ.get('FORCE') else ch; r["n_" + arm] = n0; r["kc_" + arm] = len(ch); r["cm_" + arm] = len(set(ch) & set(c.tolist())); key = tuple(sorted(ch)); zs = []; L = LP(d, np.concatenate([fo, ch]).astype(int)); used = set(ch.tolist())
        z, x = mem.get(key) or L.run(); mem[key] = (z, x); zs.append(z)
        for _ in range(2):  # 続き: 残りの候補から採点し直す
            if x is None: break
            if L.h.getInfo().valid is False or L.h.getSolution().value_valid is False: L.run()
            s2 = Sel(d, x=x); ok = s2.viol > 1e-6 * (1 + np.abs(d.rhs[:d.nc])); ok[list(used)] = False
            if not ok.any(): zs.append(z); continue
            w = np.where(ok)[0]; s2.eff, s2.hs, s2.ints = s2.eff[w], s2.hs[w], s2.ints[w]; ch2, _, _ = s2.pick(co[np.ix_(w, w)], o[w], rt[w], K); ch2 = w[ch2]; used |= set(ch2.tolist()); L.add(ch2); z, x = L.run(); zs.append(z)
        r["z_" + arm] = zs
    return r | dict(secs=time.time() - t0)

def safe(pre):
    try: return one(pre)
    except Exception as e: q = Path(pre).name; return dict(problem=q[:-4], k=int(q[-3:]), skip=f"{type(e).__name__}: {e}"[:200])

if __name__ == "__main__":
    P = sys.argv[2:] or [json.loads(l)["problem"] for l in open(D / "dump.jsonl")]; done = {(j["problem"], j["k"]) for j in map(json.loads, open(OUT))} if OUT.exists() else set(); J = []
    for p in dict.fromkeys(P):
        f = sorted(glob.glob(glob.escape(str(S / p)) + "_[0-9][0-9][0-9].bin"))
        if not f: continue
        ix = sorted(set(np.linspace(0, len(f) - 1, min(5, len(f))).round().astype(int)))  # 等間隔に 5 回まで
        J += [(os.path.getsize(f[i]), f[i][:-4]) for i in ix if (p, int(f[i][-7:-4])) not in done]
    J.sort()
    with ProcessPoolExecutor(4, max_tasks_per_child=8) as ex:
        for fu in as_completed([ex.submit(safe, j) for _, j in J]):
            r = fu.result(); open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(r["problem"], r["k"], r.get("mode"), r.get("neq"), r.get("match"), r.get("skip"), [r.get("z_" + a, [None])[0] for a in ("raw", "both")], r.get("secs"), flush=True)
