"""影の計算 2 (道筋は変えない): 根のループの最後の LP に、その解が破っているプールのカットだけを足して解き直すのを、破れがなくなるか伸びが止まるまで繰り返す (HiGHS の LP、1T)。
python3 shadow2.py 作業木 置き場 種 腕 (def,h3 = 後半の平行度の上限を 0.3 に戻す) 問題... → shadow2.jsonl。プールは根の後に初めて根まで戻った所 (100 ノードごと) のもの"""
import json, os, re, subprocess, sys, glob, time, threading
from pathlib import Path
import highspy, numpy as np
D = Path(__file__).resolve().parent; R = D.parents[1]; WT, W, SD, ARMS = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4].split(","); W.mkdir(exist_ok=True, parents=True)
def load(f):
    h = highspy.Highs(); h.silent(); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 300.0); h.readModel(str(f)); n = h.getNumCol(); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n)); return h
def rows(h):
    lp = h.getLp(); a = lp.a_matrix_; m = h.getNumRow(); st, ix, v = np.array(a.start_), np.array(a.index_), np.array(a.value_); maj = np.repeat(np.arange(len(st) - 1), np.diff(st)); r, c = (ix, maj) if a.format_ == highspy.MatrixFormat.kColwise else (maj, ix); o = np.lexsort((c, r)); r, c, v = r[o], c[o], v[o]; return np.searchsorted(r, np.arange(m + 1)), c, v, np.array(lp.row_upper_), m
rn = lambda f: int(re.search(r"_r(\d+)", str(f))[1])
def one(pb, f, arm):
    for q in glob.glob(f"{W}/*"): os.remove(q)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=SD, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=str(W), ENOMOTO_MIP_DIAG_RECUTDUMP=f"{W}/d", ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT="0")
    if arm == "h3": env["ENOMOTO_T_MIP_CUT_PHASE2_MAXPAR"] = "0.3"
    p = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "240", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    rec = dict(p=pb, s=int(SD), arm=arm); done = 0; restart = 0
    threading.Timer(300, p.kill).start()
    for l in p.stdout:
        if re.search(r"cut round \d+: \d+ cuts \(of", l) and not done:
            c = sorted(glob.glob(f"{W}/cutlp_r*.mps"), key=rn)
            for q in c[:-1]:
                for e in (".mps", ".bas"): Path(q[:-4] + e).unlink(missing_ok=True)
        if m := re.search(r"cut round (\d+): \d+ cuts \(of.*\(([\d.]+)s\)$", l):
            if not done: rec.update(rounds=int(m[1]) + 1, loop_sec=float(m[2]))
        if m := re.search(r"cut loop phase 2", l):
            if not done: rec["ph2"] = True
        if m := re.search(r"cut loop done: .*, (\d+) in LP, pool (\d+).*obj (\S+) -> (\S+)", l):
            done += 1; keep = sorted(glob.glob(f"{W}/cutlp_r*_Optimal.mps"), key=rn)
            rec.update(inlp=int(m[1]), pool=int(m[2]), lp0=float(m[3]), root=float(m[4]))
            if keep and done >= 1: os.replace(keep[-1], f"{W}/last.mps"); [os.remove(q) for q in glob.glob(f"{W}/cutlp_*")]
        if "RECUTDUMP: wrote" in l: break
    p.kill(); p.wait(); g = f"{W}/d_t0_info.json"
    if not (os.path.exists(g) and os.path.exists(f"{W}/last.mps")): return dict(rec, note="書き出しなし")
    I = json.load(open(g)); rec.update(cutoff=I["cutoff"], tree_lb=I["tree_lb"], loops=done, root_sec=round(I["t"] - I["t_tree"], 1)); m0 = I["m"]
    L, P = load(f"{W}/last.mps"), load(f"{W}/d_t0_pool.mps")
    if L.getNumCol() != P.getNumCol() or P.getNumRow() == m0: return dict(rec, note="列の数が違う (前処理のやり直し) かプールが空")
    pp, cP, vP, uP, mP = rows(P); nrm = np.array([np.linalg.norm(vP[pp[i]:pp[i + 1]]) for i in range(m0, mP)]); seq = []; added = np.zeros(mP - m0, bool)
    for k in range(50):
        t = time.time(); L.run(); s = L.modelStatusToString(L.getModelStatus())
        if s != "Optimal": rec["note"] = s; break
        z = L.getInfo().objective_function_value; x = np.array(L.getSolution().col_value); act = np.add.reduceat(np.append(vP * x[cP], 0.0), pp[m0:mP]); vi = act - uP[m0:mP]; bad = np.nonzero((vi > 1e-6 * (1 + abs(uP[m0:mP]))) & (vi / nrm > 1e-4) & ~added)[0]
        seq.append([round(z, 6), int(len(bad)), int(L.getInfo().simplex_iteration_count), round(time.time() - t, 2)])
        if not len(bad) or (k >= 1 and z - seq[-2][0] <= 1e-6 * max(1, abs(z))): break
        added[bad] = True
        for i in bad: j = i + m0; L.addRow(-1e30, float(uP[j]), int(pp[j + 1] - pp[j]), cP[pp[j]:pp[j + 1]].astype(np.int32), vP[pp[j]:pp[j + 1]])
    return dict(rec, seq=seq, added=int(added.sum()))
for pb in sys.argv[5:]:
    f = glob.glob(f"{R}/.miplib_cache/{pb}.mps*")
    for arm in ARMS if f else []:
        r = one(pb, f[0], arm); print(r, flush=True); open(D / "shadow2.jsonl", "a").write(json.dumps(r) + "\n")
