"""python3 ab.py <出力> <スレッド> <問題,...> [上限の秒 300]: 元 (pb2) と、索引の直し + PURGE (pp2) を続けて回し、始める側を入れ替える (種は SEEDS、既定 1〜3、1 本ずつ)。続きから回る"""
import json, os, subprocess, sys
V = "/home/user/es_v/"; C = "/home/user/enomoto_solver/.miplib_cache/"
O, T, P = sys.argv[1], int(sys.argv[2]), sys.argv[3].split(","); TL = sys.argv[4] if len(sys.argv) > 4 else "300"
# 版は同じ src から作ったものを使う (BASE・PURGE で変える。base1・pidx の組は src が違っていた)
A = {"base": (os.environ.get("BASE", "pb2"), {}), "purge": (os.environ.get("PURGE", "pp2"), {"ENOMOTO_MIP_PROOFIDX_PURGE": "1"})}
done = {tuple(json.loads(l)["key"]) for l in open(O)} if os.path.exists(O) else set()
k = 0
for s in map(int, os.environ.get("SEEDS", "1,2,3").split(",")):
    for p in P:
        k += 1
        for a in (("base", "purge") if k % 2 else ("purge", "base")):
            key = [p, s, T, a]
            if tuple(key) in done: continue
            v, x = A[a]; v = V + v
            e = {q: w for q, w in os.environ.items() if not q.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=v + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS=str(T), **x)
            o = subprocess.run([sys.executable, v + "/scripts/run_miplib_benchmark.py", "--worker-ours", C + p + ".mps", "--time-limit", TL, "--threads", str(T)], env=e, capture_output=True, text=True, cwd="/").stdout
            L = [l for l in o.splitlines() if l.startswith("{")]
            r = json.loads(L[-1]) if L else {"status": "crash"}
            open(O, "a").write(json.dumps(dict(key=key, **{q: r.get(q) for q in ("status", "time", "nodes", "objective", "best_bound", "lp_iterations", "ticks")})) + "\n")
