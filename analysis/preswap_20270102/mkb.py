"""腕 b を作る: HiGHS 1.16.1 の前処理 (既定) の後の問題を MPS に書く。python3 mkb.py <出す所> <並列> [問題 ...] → mkb.jsonl
1 問 1 プロセス (1 スレッド)。暗黙の整数と印の付いた列は整数で書く (それも前処理の成果なので。presgap の lib.py と同じ)。
目的の定数・向きは MPS に入る。書いた MPS を HiGHS で読み直し、大きさ・定数・向きが同じかも見る。
order = 残った列 (行) が元の順のままか (名前で照合。True なら腕 c「元の順に近く並べる」は b と同じ)。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"
if sys.argv[1] == "--one":
    sys.path.insert(0, str(D.parent / "presgap_20270102/tools")); import highspy, lib
    p, out = sys.argv[2], sys.argv[3]; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 300.0)
    h.readModel(str(C / f"{p}.mps")); o = h.getLp(); r = dict(p=p, m=o.num_row_, n=o.num_col_, nz=len(o.a_matrix_.value_)); on = {s: i for i, s in enumerate(o.col_names_)}; orn = {s: i for i, s in enumerate(o.row_names_)}
    t = time.time(); h.presolve(); r["pre_s"] = round(time.time() - t, 2); r["st"] = h.modelStatusToString(h.getModelStatus()); r["pst"] = str(h.getModelPresolveStatus()).split(".")[-1]
    q = h.getPresolvedLp(); r |= dict(hm=q.num_row_, hn=q.num_col_, hnz=len(q.a_matrix_.value_), off=q.offset_, sense=str(q.sense_).split(".")[-1], impl=sum(int(x) == 4 for x in q.integrality_))
    if q.num_col_ and r["pst"] in ("kReduced", "kNotReduced", "kReducedToEmpty"):
        mono = lambda names, d: all(s in d for s in names) and (lambda v: all(a < b for a, b in zip(v, v[1:])))([d[s] for s in names])
        r["order"] = [mono(list(q.col_names_), on), mono(list(q.row_names_), orn)]
        f = f"{out}/{p}__hp.mps"; m = lib.froml(q); lib.write(m, f); k = lib.read(f)
        r["rt"] = bool(k["A"].shape == m["A"].shape and k["A"].nnz == m["A"].nnz and abs(k["off"] - m["off"]) <= 1e-9 * max(1, abs(m["off"])) and k["sense"] == m["sense"] and (k["I"] == m["I"]).all())
    print(json.dumps(r)); sys.exit()
out, k = sys.argv[1], int(sys.argv[2]); J = D / "mkb.jsonl"
done = {json.loads(l)["p"] for l in open(J)} if J.exists() else set()
P = sys.argv[3:] or sorted(f.stem for f in C.glob("*.mps") if "__" not in f.stem)
def one(p):
    t = time.time()
    try:
        q = subprocess.run([sys.executable, __file__, "--one", p, out], capture_output=True, text=True, timeout=500, env=os.environ | dict(OPENBLAS_NUM_THREADS="1")); r = json.loads(q.stdout.splitlines()[-1]) if q.returncode == 0 and q.stdout else dict(p=p, err=f"rc {q.returncode} " + q.stderr[-200:])
    except subprocess.TimeoutExpired: r = dict(p=p, err="timeout")
    open(J, "a").write(json.dumps(r) + "\n"); print(p, round(time.time() - t, 1), r.get("err", ""), flush=True)
with ThreadPoolExecutor(k) as ex: list(ex.map(one, [p for p in P if p not in done]))
