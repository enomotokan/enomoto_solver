"""根のサブ MIP を書き出し、同じ小問題を当方と HiGHS に解かせる。
python3 sub.py <版の置き場> <書き出しの置き場> <問題> <種...>
当方は根のサブ MIP と同じ形 (ENOMOTO_MIP_DEBUG_AS_SUBMIP=1)、両者 1 スレッド・ノード上限 500 (両者のサブ MIP の上限) で、打ち切り値の有無 2 通り。
結果は sub.jsonl に足す (秒・ノード・見つけた値)"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; V, W, p, *SD = sys.argv[1:]; W = Path(W); W.mkdir(exist_ok=True)
def go(who, mps, tl, extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1"); env.update(extra)
    r = subprocess.run([sys.executable, "-u", str(M / "scripts/run_miplib_benchmark.py"), f"--worker-{who}", str(mps), "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    return next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{") and '"status"' in l), {"status": "crash"}), r.stdout + r.stderr
for sd in SD:
    pre = W / f"{p}_s{sd}_"
    _, log = go("ours", M / f".miplib_cache/{p}.mps", 600, dict(ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_SUBMIP_DUMP=str(pre), ENOMOTO_MIP_NODE_LIMIT="1"))
    for f, rows, nf, ni, cut in re.findall(r"sub-MIP dump (\S+): rows (\d+), free integer columns (\d+) of (\d+) \(cutoff ([-\d.e+]+)", log):
        for who in ("ours", "highs"):
            for c in (None, cut):
                for s in "123":
                    if who == "ours": e = dict(ENOMOTO_MIP_DEBUG_AS_SUBMIP="1", ENOMOTO_MIP_NODE_LIMIT="500", ENOMOTO_T_MIP_SEED=s, **({"ENOMOTO_MIP_CUTOFF": c} if c else {}))
                    else: e = dict(ENOMOTO_BENCH_HIGHS_OPT=f"random_seed={s},mip_max_nodes=500" + (f",objective_bound={c}" if c else ""))
                    r, _ = go(who, f, 60, e)
                    q = dict(problem=p, dump_seed=int(sd), dump=Path(f).name, rows=int(rows), free_int=int(nf), who=who, cutoff=c and float(c), seed=int(s), **{k: r.get(k) for k in ("status", "objective", "bound", "nodes", "time")})
                    open(D / "sub.jsonl", "a").write(json.dumps(q) + "\n"); print(*q.values(), flush=True)
