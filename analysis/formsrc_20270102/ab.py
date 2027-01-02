"""切と入の秒の比べ (直列、同じ台): python3 ab.py <MPS の置き場> <秒> <スレッド> <種,種,..> <腕=文字,..> 問題 ... → ab.jsonl
種は 1・2・… か q1 (行・列を混ぜた MPS。全部の腕で ENOMOTO_MIP_REORDER=0)。腕の文字 0 は切 (d0・d1 のように 2 回置ける)。組ごとに腕の順を回す。計測中の印を置く。終わった組は飛ばす。stop という名のファイルを置くと、今の走が終わった所で止まる"""
import atexit, gzip, json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; O = D / "ab.jsonl"; (D / "logs").mkdir(exist_ok=True)
M, TL, T, SEEDS, ARMS = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4].split(","), [a.split("=") for a in sys.argv[5].split(",")]
MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MK.write_text(f"pid {os.getpid()}\nwhat formsrc ab\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
SO = str(int(os.stat(next((W / "python/enomoto_solver").glob("_core*.so"))).st_mtime))
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1")
done = {(r["p"], r["seed"], r["arm"], r["T"], r["tl"], r["so"]) for r in map(json.loads, open(O))} if O.exists() else set()


def perm(p, k):
    """行と列を混ぜた MPS (種 k)。1 度だけ作る"""
    f = M / f"{p}.q{k}.mps"
    if not f.exists():
        import highspy, numpy as np
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(M / f"{p}.mps.gz")); m = h.getLp(); r = np.random.default_rng(1000 + k)
        import scipy.sparse as sp
        A = m.a_matrix_; S = (sp.csc_matrix if A.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(m.num_row_, m.num_col_)).tocsr()
        R, C = r.permutation(m.num_row_), r.permutation(m.num_col_); S = S[R][:, C].tocsc()
        m.col_cost_, m.col_lower_, m.col_upper_ = [np.array(v)[C] for v in (m.col_cost_, m.col_lower_, m.col_upper_)]; m.row_lower_, m.row_upper_ = [np.array(v)[R] for v in (m.row_lower_, m.row_upper_)]
        if len(m.integrality_): m.integrality_ = [m.integrality_[j] for j in C]
        m.a_matrix_.format_ = highspy.MatrixFormat.kColwise; m.a_matrix_.start_, m.a_matrix_.index_, m.a_matrix_.value_ = S.indptr, S.indices, S.data; m.col_names_ = []; m.row_names_ = []
        h.clearModel(); h.passModel(m); h.writeModel(str(f))
    return f


n = 0
for p in sys.argv[6:]:
    for s in SEEDS:
        f = perm(p, int(s[1:])) if s[0] == "q" else M / f"{p}.mps.gz"; k = n % len(ARMS); n += 1
        for a, v in ARMS[k:] + ARMS[:k]:
            if (p, s, a, T, TL, SO) in done: continue
            if (D / "stop").exists(): sys.exit("止めの印で終わる")
            e = base | dict(ENOMOTO_T_MIP_SEED="1" if s[0] == "q" else s) | ({"ENOMOTO_MIP_REORDER": "0"} if s[0] == "q" else {}) | ({} if v == "0" else dict(ENOMOTO_MIP_FORMUP=v))
            q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(f.resolve()), TL, T, "1e-4"], env=e, capture_output=True, text=True, errors="replace", cwd="/")
            r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", rc=q.returncode, err=q.stderr[-300:]))
            gzip.open(D / "logs" / f"{p}_{s}_{a}_t{T}.log.gz", "wt").write(q.stdout + q.stderr)
            fu = [l.strip() for l in q.stderr.splitlines() if "FORMUP" in l][:3]
            open(O, "a").write(json.dumps(dict(p=p, seed=s, arm=a, v=v, T=T, tl=TL, so=SO, formup=fu, result=r)) + "\n"); print(p, s, a, r["status"], r.get("objective"), r.get("bound"), r.get("nodes"), round(r.get("time", 0), 1), flush=True)
