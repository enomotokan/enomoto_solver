"""成分に分かれる中くらいの MIP (4T の検査用) を作る: cxgen.py 置き場 個数 [HiGHS の秒]
midfuzz の gen.py の部品 (cfls・cfl・bpo・bpi・mkp・fcnf・gapu・bpc、各 14 個) を HiGHS (gap 0) で解き、解けたものから 2〜3 個を後ろへずらして並べる。
真の値は部品の最適値の和 (true.json)。FWcm が誤答を見つけた cx_100 = cfls_11 + bpc_10 + bpo_11 と、bpc_4 (真値 42) も入れる"""
import json, os, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor as T
from pathlib import Path
import highspy, numpy as np
D = Path(sys.argv[1]); N = int(sys.argv[2]); TL = float(sys.argv[3]) if len(sys.argv) > 3 else 20.0
TY = ["cfls", "cfl", "bpo", "bpi", "mkp", "fcnf", "gapu", "bpc"]; P = D / "parts"; G = "/home/user/es_mg/analysis/midfuzz_20261225/gen.py"
if not P.exists():
    for t in TY: subprocess.run([sys.executable, G, str(P), t, "0", "14"], check=True)
SOL = "import highspy,sys\nh=highspy.Highs()\nfor o,v in (('output_flag',False),('mip_rel_gap',0.0),('mip_abs_gap',0.0),('threads',1),('time_limit',float(sys.argv[2]))): h.setOptionValue(o,v)\nh.readModel(sys.argv[1]);h.run();print(h.modelStatusToString(h.getModelStatus()),h.getObjectiveValue(),sep='|')"
tf = D / "ptrue.json"; Z = json.load(open(tf)) if tf.exists() else {}
def sv(f): return f.stem, subprocess.run([sys.executable, "-c", SOL, str(f), str(TL if f.stem not in ("cfls_11", "bpc_10", "bpo_11") else 600)], capture_output=True, text=True).stdout.strip().split("|")
with T(3) as ex:
    for n, r in ex.map(sv, [f for f in sorted(P.glob("*.mps")) if f.stem not in Z]): Z[n] = r
json.dump(Z, open(tf, "w")); ok = {n: float(r[1]) for n, r in Z.items() if r[0] == "Optimal"}; print("解けた部品", len(ok), "/", len(Z), flush=True)
def cat(names, out):
    L = []
    for n in names:
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(P / f"{n}.mps")); lp = h.getLp(); h.ensureColwise() if hasattr(h, "ensureColwise") else None; L.append(h.getLp())
    q = highspy.HighsLp(); q.num_col_ = sum(l.num_col_ for l in L); q.num_row_ = sum(l.num_row_ for l in L); c = lambda a: np.concatenate([np.array(getattr(l, a)) for l in L])
    for a in ("col_cost_", "col_lower_", "col_upper_", "row_lower_", "row_upper_"): setattr(q, a, c(a))
    q.offset_ = sum(l.offset_ for l in L); q.integrality_ = [t for l in L for t in l.integrality_]; st, ix, v, r = [0], [], [], 0
    for l in L:
        A = l.a_matrix_; assert A.format_ == highspy.MatrixFormat.kColwise
        b = st[-1]; st += [b + s for s in list(A.start_)[1:l.num_col_ + 1]]; ix += [i + r for i in A.index_]; v += list(A.value_); r += l.num_row_
    M = q.a_matrix_; M.format_ = highspy.MatrixFormat.kColwise; M.num_col_, M.num_row_ = q.num_col_, q.num_row_; M.start_, M.index_, M.value_ = st, ix, v
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.passModel(q); h.writeModel(str(out))
g = random.Random(35); K = sorted(ok); E = {}
sets = [("cx_100", ["cfls_11", "bpc_10", "bpo_11"])] + [(f"c_{i}", g.sample(K, g.choice([2, 2, 3]))) for i in range(N)]
for n, s in sets:
    if any(x not in ok for x in s): print("真の値がない", n, s, [Z.get(x) for x in s]); continue
    cat(s, D / f"{n}.mps"); E[n] = [sum(ok[x] for x in s), s]
import shutil; shutil.copy(P / "bpc_4.mps", D / "bpc_4.mps"); E["bpc_4"] = [42.0, ["bpc_4"]]; json.dump(E, open(D / "true.json", "w")); print("問題", len(E), E.get("cx_100"))
