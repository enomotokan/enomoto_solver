"""長い木の問題で、関数ごとの秒 (perf の cpu-clock) と命令数・キャッシュの外れ (cachegrind) を採る。
python3 collect.py <path|perf|cg> <出力の場所> <版> <並列> <問題:節点の上限,..> <x1,q1,..> [回,..]
- 版は /home/user/es_ab/<版>/python (行番号・フレームポインタつき)。1T・種 1。時間の上限は置かず (1e5 秒)、節点の上限 (`ENOMOTO_MIP_NODE_LIMIT`) で止める。
- q<k> は行と列の並べ替え (../frac_20261226/permute_mps.py の種 k)。
- cg は時計を 1/60 にする (秒で切る所を動かさないため。slowclk.c)。L1 48 KB・L2 2 MB は ../locality_20261227/cg.sh と同じ。
- path は普段の速さで秒とノード・LP 反復・手間だけを残す。perf と cg の道筋が同じかは res.jsonl のノード・目的値・lp_iters で見る。"""
import glob, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
K, O, V, P, PR, VAR = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), [x.split(":") for x in sys.argv[5].split(",")], sys.argv[6].split(",")
REP = sys.argv[7].split(",") if len(sys.argv) > 7 else [""]  # perf は回を分けて採る (回ごとに問題を一巡)
R = "/home/user/enomoto_solver"; os.makedirs(O, exist_ok=True); PERF = sorted(glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
def path(p, v):
    f = next(x for x in (f"{R}/.miplib_cache/{p}.mps", f"/home/user/miplib_dl/{p}.mps") if os.path.exists(x))
    if v == "x1": return f
    g = f"/home/user/miplib_perm/{p}__v{v[1:]}.mps"
    if not os.path.exists(g): subprocess.run([sys.executable, "-I", f"{R}/analysis/frac_20261226/permute_mps.py", f, g, v[1:]], check=True)
    return g
def one(j):
    (p, n), v, r0 = j; tag = f"{K}.{V}.{p}.{v}" + (f".r{r0}" if r0 else "")
    if os.path.exists(f"{O}/{tag}.json"): return
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=f"/home/user/es_ab/{V}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=n)
    if K != "perf": env["ENOMOTO_MIP_DYNCOUNT"] = "lp"
    pre = []
    if K == "perf": pre = [PERF, "record", "-F", "999", "-o", f"{O}/{tag}.data", "--"]
    if K == "cg":
        env.update(LD_PRELOAD="/home/user/es_ab/slowclk.so", SLOWCLK="60", PYTHONMALLOC="malloc")
        pre = ["valgrind", "--tool=cachegrind", "--cache-sim=yes", "--I1=32768,8,64", "--D1=49152,12,64", "--LL=2097152,16,64", f"--cachegrind-out-file={O}/{tag}.cg"]
    t = time.time()
    r = subprocess.run([*pre, sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", path(p, v), "--time-limit", "100000", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-500:]})
    dc = next((json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("DYNCOUNT {")), {})
    d = dict(kind=K, ver=V, p=p, var=v, limit=n, status=d.get("status"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), time=d.get("time"), lp_iters=dc.get("lp_iters"), wall=round(time.time() - t, 1), err=d.get("err"))
    json.dump(d, open(f"{O}/{tag}.json", "w")); print(json.dumps(d), flush=True)
    if K == "perf":
        o = subprocess.run([PERF, "report", "--no-children", "--no-inline", "-F", "sample,symbol,dso", "-t", "\t", "--stdio", "-i", f"{O}/{tag}.data"], capture_output=True, text=True).stdout; open(f"{O}/{tag}.txt", "w").write(o); os.remove(f"{O}/{tag}.data")
    if K == "cg": open(f"{O}/{tag}.txt", "w").write(subprocess.run(["cg_annotate", f"{O}/{tag}.cg"], capture_output=True, text=True).stdout)
with ThreadPoolExecutor(P) as ex: list(ex.map(one, [(p, v, r) for r in REP for p in PR for v in VAR]))
print("COLLECTDONE", K)
