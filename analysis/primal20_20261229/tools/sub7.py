"""部分問題: sub.py 問題 近傍 割合 種 秒 [参照の .x]  (1T)。整数列の一部を参照の値に固定し、固定した列を行列から抜いて当方で解く。1 行の JSON を subres.jsonl に足す
近傍: rand = 無作為に固定 / graph = 列と行のグラフを無作為の列から幅優先でたどって (1-割合) を自由にする / lpok = 根の LP の値が参照と同じ整数列だけ固定 (割合は無視)"""
import sys, os, time, json, tempfile, numpy as np, scipy.sparse as sp
sys.path.insert(0, "/home/user/p20/e7src/python")
import highspy
from pathlib import Path
p, nb, f, seed, tl = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
ref = sys.argv[6] if len(sys.argv) > 6 else f"/home/user/p20/sol/{p}.x"
R = "/home/user/p20"
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/mps/{p}.mps.gz"); lp = h.getLp()
a = lp.a_matrix_; A = (sp.csc_matrix if a.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(lp.num_row_, lp.num_col_)).tocsc()
n = lp.num_col_; I = np.array([t != highspy.HighsVarType.kContinuous for t in lp.integrality_]); lo = np.array(lp.col_lower_); up = np.array(lp.col_upper_); c = np.array(lp.col_cost_)
x = np.loadtxt(ref); rl = np.array(lp.row_lower_); ru = np.array(lp.row_upper_); off = lp.offset_; mx = lp.sense_ == highspy.ObjSense.kMaximize
rng = np.random.default_rng(seed); ii = np.flatnonzero(I); fix = np.zeros(n, bool)
if nb == "rand": fix[rng.permutation(ii)[: int(f * len(ii))]] = True
elif nb == "graph":
    want = len(ii) - int(f * len(ii)); fre = np.zeros(n, bool); Ar = A.tocsr(); rs = np.zeros(A.shape[0], bool); got = 0
    rl_ = np.diff(Ar.indptr)
    while got < want:
        s = rng.choice(ii[~fre[ii]]); fre[s] = True; got += 1; Q = [s]; k = 0
        while Q and k < len(Q) and got < want:
            j = Q[k]; k += 1
            rows = A.indices[A.indptr[j]:A.indptr[j + 1]]; rows = rows[~rs[rows]]; rows = rows[np.argsort(rl_[rows], kind="stable")]
            for r in rows:
                rs[r] = True; cs = Ar.indices[Ar.indptr[r]:Ar.indptr[r + 1]]; cs = cs[~fre[cs]]; rng.shuffle(cs)
                for q in cs:
                    if got >= want: break
                    fre[q] = True; Q.append(q); got += bool(I[q])
                if got >= want: break
    fix = I & ~fre
elif nb == "rins":  # 根の LP と参照 (暫定解) が一致する整数列を、無作為の順で割合 f まで固定
    z = np.load(f"{R}/lp/{p}.npz")["x"]; ok = rng.permutation(np.flatnonzero(I & (np.abs(z - x) < 1e-6))); fix[ok[: int(f * len(ii))]] = True
elif nb.startswith("cross"):  # cross:<解1>,<解2>: 参照と食い違う整数列を先に外す (足りない分は無作為)。ALNS-CP の crossover と同じ形
    o_ = [np.loadtxt(v if "/" in v else f"{R}/logs/{v}.x") for v in nb.split(":", 1)[1].split(",")]; df = sum((np.abs(y - x) > 0.5).astype(float) for y in o_) > 0
    v = ii[np.lexsort((rng.random(len(ii)), ~df[ii]))]; fix[v[len(ii) - int(f * len(ii)):]] = True; nb = "cross" + str(len(o_))
elif nb == "rinsd":  # ALNS-CP の rins と同じ形: LP と違う列を先に外し、足りない分は無作為
    z = np.load(f"{R}/lp/{p}.npz")["x"]; df = np.abs(z - x) > 1e-6; v = ii[np.lexsort((rng.random(len(ii)), ~df[ii]))]; fix[v[len(ii) - int(f * len(ii)):]] = True
elif nb == "rens":  # 根の LP で整数の列を LP の値に固定 (参照は使わない)
    z = np.load(f"{R}/lp/{p}.npz")["x"]; ok = rng.permutation(np.flatnonzero(I & (np.abs(z - np.round(z)) < 1e-6))); ok = ok[: int(f * len(ii))]; fix[ok] = True; x = x.copy(); x[ok] = np.round(z[ok])
elif nb == "lpok":
    z = np.load(f"{R}/lp/{p}.npz")["x"]; fix = I & (np.abs(z - x) < 1e-6)
k = ~fix; b = A[:, fix] @ x[fix]; S = A[:, k].tocsr(); keep = np.diff(S.indptr) > 0; S = S[keep]
rl2, ru2 = (rl - b)[keep], (ru - b)[keep]; e = np.abs(np.where(np.isfinite(b), b, 0))[keep] * 1e-12 + 1e-9  # 引き算の丸めの分だけ緩める
eq = rl == ru
rl2 = np.where(eq[keep], np.round(rl2, 9), rl2 - e); ru2 = np.where(eq[keep], np.round(ru2, 9), ru2 + e)
q = highspy.HighsLp(); q.num_col_ = int(k.sum()); q.num_row_ = int(keep.sum()); q.col_cost_ = c[k]; q.offset_ = float(off + c[fix] @ x[fix]); q.sense_ = lp.sense_
q.col_lower_ = lo[k]; q.col_upper_ = up[k]; q.row_lower_ = rl2; q.row_upper_ = ru2
S = S.tocsc(); q.a_matrix_.format_ = highspy.MatrixFormat.kColwise; q.a_matrix_.start_ = S.indptr; q.a_matrix_.index_ = S.indices; q.a_matrix_.value_ = S.data
q.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in I[k]]
h2 = highspy.Highs(); h2.setOptionValue("output_flag", False); h2.passModel(q); d = tempfile.mkdtemp(dir=f"{R}/tmp"); mps = f"{d}/s.mps"; h2.writeModel(mps); del h, h2
if len(sys.argv) > 6 and nb != "rens":  # 暫定解を部分問題の開始解に渡す
    sf = f"{d}/start"; open(sf, "w").write("\n".join(repr(float(v)) for v in x[k])); z0 = float(c @ x + off); os.environ["ENOMOTO_MIP_CUTOFF"] = repr(z0 - 1e-7 * max(1.0, abs(z0))); os.environ["ENOMOTO_MIP_CUTOFF_USER_TREE"] = "1"
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(mps)); os.unlink(mps)
nm = f"sub_{p}_{nb}_{f}_{seed}" + ("_" + os.path.basename(ref)[:-2] if len(sys.argv) > 6 else "")
fd = os.open(f"{R}/logs/{nm}.log", os.O_WRONLY | os.O_CREAT | os.O_TRUNC); os.dup2(fd, 2)
t = time.perf_counter(); r = m.solve(None, False, tl, 1e-4, None, 1); t = time.perf_counter() - t
import shutil; shutil.rmtree(d)
inc = [l.split() for l in open(f"{R}/logs/{nm}.log", errors="replace") if l.startswith("MIP-INC")]
o = dict(p=p, nb=nb, f=f, seed=seed, ref=os.path.basename(ref), fixed=int(fix.sum()), nint=int(I.sum()), rows=int(keep.sum()), free=int(k.sum()), status=r["status"], obj=r["objective"], bound=r["best_bound"], nodes=r["nodes"], t=round(t, 1),
         rootlp=r.get("root_lp_time"), first=r.get("first_solution_time"), last=float(inc[-1][1]) if inc else None, refobj=float(c @ x + off))
open(f"{R}/subres.jsonl", "a").write(json.dumps(o) + "\n"); print(json.dumps(o))
