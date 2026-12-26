"""影の計算 (道筋は変えない): 根の終わり (木の 100 ノードごとの所で初めて) と、木の時間が根の段の 1 倍・2 倍になったところで、プールのカットを全部戻した根の LP の値を出す。
python3 shadow.py 作業木 置き場 種 問題... → shadow.jsonl。根の段の秒は書き出しの t − t_tree。書き出しは細かく (0,5,10,20,40,80,160) 取り、1 倍・2 倍に一番近い時点を後で選ぶ"""
import json, os, re, subprocess, sys, glob, time
from pathlib import Path
import highspy, numpy as np
D = Path(__file__).resolve().parent; R = D.parents[1]; WT, W, SD = sys.argv[1], Path(sys.argv[2]), sys.argv[3]; W.mkdir(exist_ok=True, parents=True)
def lp(f, tl=300.0):
    h = highspy.Highs(); h.silent(); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", tl); h.readModel(str(f)); n = h.getNumCol(); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n))
    t = time.time(); h.run(); s = h.modelStatusToString(h.getModelStatus()); return (h.getInfo().objective_function_value if s == "Optimal" else s), round(time.time() - t, 2)
for pb in sys.argv[4:]:
    f = glob.glob(f"{R}/.miplib_cache/{pb}.mps*")
    if not f: print("なし", pb); continue
    for q in glob.glob(f"{W}/*"): os.remove(q)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=SD, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DIAG_RECUTDUMP=f"{W}/d", ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT="0,5,10,20,40,80,160")
    p = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f[0], "--time-limit", "240", "--threads", "1"], env=env, capture_output=True, text=True, errors="replace")
    loop = re.findall(r"cut loop done: .*pool (\d+) cuts.*obj (\S+) -> (\S+)", p.stderr); inf = {}
    for g in glob.glob(f"{W}/d_t*_info.json"):
        d = json.load(open(g)); inf[int(re.search(r"_t(\d+)_info", g)[1])] = d
    first = [t for t in sorted(inf) if inf[t].get("restarts", 0) == 0]
    if not first: rec = dict(p=pb, s=int(SD), note="木の書き出しなし", loop=loop[:1]); print(rec, flush=True); open(D / "shadow.jsonl", "a").write(json.dumps(rec) + "\n"); continue
    root = inf[first[0]]["t"] - inf[first[0]]["t_tree"]
    want = {"0": first[0]}
    for k in (1, 2):
        c = [t for t in first if inf[t]["t_tree"] >= 0.7 * k * root]
        if c and c[0] not in want.values(): want[str(k)] = c[0]
    for k, t in want.items():
        I = inf[t]; v, s = lp(W / f"d_t{t}_pool.mps"); rec = dict(p=pb, s=int(SD), k=k, root_sec=round(root, 1), loop_root=float(loop[0][2]) if loop else None, pool_lp=v, lp_sec=s, **{x: I.get(x) for x in ("t_tree", "nodes_done", "open", "pool", "tree_lb", "cutoff", "root_lb")})
        print(rec, flush=True); open(D / "shadow.jsonl", "a").write(json.dumps(rec) + "\n")
