"""dump.sh の書き出しから、カットの組ごとに根の LP を HiGHS (1T、LP だけ) で解く。python3 rootlp.py 置き場 問題_s種 [split] → rootlp.jsonl
fix = カットなし、pool@t = 時刻 t のプール全部、split なら最後の時刻のプールを「最初の書き出しにもあったもの (old)」と「木で新しく入ったもの (new)」に分け、締まっているものだけ (tight) も解く。境界は時刻 t の大域のもの。"""
import glob, highspy, json, re, sys, time
from pathlib import Path
import numpy as np
W, K = Path(sys.argv[1]), sys.argv[2]; split = "split" in sys.argv; OUT = Path(__file__).with_name("rootlp.jsonl")
ts = [t for t in sorted(int(re.search(r"_t(\d+)_info", f)[1]) for f in glob.glob(f"{W}/{K}_t*_info.json")) if json.load(open(f"{W}/{K}_t{t}_info.json"))["restarts"] == 0]  # 再スタートの後の書き出しは別の問題なので除く
def load(f):
    h = highspy.Highs(); h.silent(); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 600.0); h.readModel(str(f)); n = h.getNumCol(); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n)); return h
def solve(h):
    t = time.time(); h.run(); i = h.getInfo(); s = h.modelStatusToString(h.getModelStatus()); return (i.objective_function_value if s == "Optimal" else s), round(time.time() - t, 1)
def rowkeys(h, m0):
    lp = h.getLp(); a = lp.a_matrix_; m, n = h.getNumRow(), h.getNumCol(); st, ix, v = np.array(a.start_), np.array(a.index_), np.array(a.value_); up = np.array(lp.row_upper_)
    maj = np.repeat(np.arange(len(st) - 1), np.diff(st)); r, c = (ix, maj) if a.format_ == highspy.MatrixFormat.kColwise else (maj, ix); o = np.lexsort((c, r)); r, c, v = r[o], c[o], v[o]; p = np.searchsorted(r, np.arange(m + 1))
    return [(c[p[i]:p[i + 1]].tobytes(), v[p[i]:p[i + 1]].tobytes(), up[i]) for i in range(m0, m)]
def put(**d): print(d, flush=True); open(OUT, "a").write(json.dumps(d) + "\n")
keys0 = None
for t in ts:
    I = json.load(open(f"{W}/{K}_t{t}_info.json")); h = load(f"{W}/{K}_t{t}_pool.mps"); v, s = solve(h); m = h.getNumRow(); m0 = I["m"]; x = np.array(h.getSolution().row_value) if isinstance(v, float) else None
    base = {k: I[k] for k in ("t_tree", "nodes_done", "open", "tree_lb", "cutoff", "root_lb", "pool", "restarts") if k in I}
    if t == ts[0]: f = load(f"{W}/{K}_t{t}_fix.mps"); put(k=K, t=t, set="fix", lp=solve(f)[0], cuts=0, **base)
    put(k=K, t=t, set="pool", lp=v, secs=s, cuts=m - m0, **base)
    if not split: continue
    ky = rowkeys(h, m0)
    if keys0 is None: keys0 = set(ky); continue
    old = np.array([k in keys0 for k in ky]); up = np.array(h.getLp().row_upper_)[m0:]; tight = x[m0:] >= up - 1e-6 * (1 + abs(up))
    for nm, keep in (("old", old), ("new", ~old), ("tight", tight), ("tight_old", tight & old), ("tight_new", tight & ~old)):
        g = load(f"{W}/{K}_t{t}_pool.mps"); drop = np.nonzero(~keep)[0] + m0; g.deleteRows(len(drop), drop.astype(np.int32)); vv, ss = solve(g); put(k=K, t=t, set=nm, lp=vv, secs=ss, cuts=int(keep.sum()), **base)
