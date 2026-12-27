"""命令数とキャッシュミスの比べ (この台は perf の命令数の計数器が使えないので、valgrind の cachegrind で数える。台の揺れに影響されない)。
python3 icount.py <問題> <ノード数の上限> <腕,...> [並列] → res_icount.jsonl と $PERFDIR/cg_<問題>_<ノード>_<腕>.out (cg_annotate で関数別に見られる)
どの腕も同じノード数で止める。秒の上限で道筋が変わらないように slowclk.c の時計で経過を 1/SLOWCLK に見せる。ノード数・反復数が腕どうしで同じことを確かめてから比べる。
D1 は 48 KB・12 way、LL には 1 コアの L2 の 2 MB・16 way を入れる (L3 は 260 MB で共有なので見ない)。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; PD = os.environ.get("PERFDIR", "/home/user/perf_w2"); SO = os.environ["SLOWCLK_SO"]
A, B, C = "/home/user/es_a", "/home/user/es_b", "/home/user/es_c"
ARMS = {"dnew": ("/home/user/es_e", {}), "dnosig": ("/home/user/es_vsA", {}), "hbase": ("/home/user/es_vsA", {}), "hnew": ("/home/user/es_e", {}), "hseen0": ("/home/user/es_vsA", {"ENOMOTO_MIP_LCGSEEN": "0"}), "colmag": (C, {}), "before": (B, {}), "after": (A, {}), "seen0": (A, {"ENOMOTO_MIP_LCGSEEN": "0"}), "skip0": (A, {"ENOMOTO_MIP_LBSCAN_SKIP": "0"})}
P, N = sys.argv[1], sys.argv[2]; LK = threading.Lock()
def one(a):
    wt, ex = ARMS[a]; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; out = f"{PD}/cg_{P}_{N}_{a}.out"
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT=N, LD_PRELOAD=SO, SLOWCLK=os.environ.get("SLOWCLK", "50"), PYTHONMALLOC="malloc", **ex)
    r = subprocess.run(["valgrind", "--tool=cachegrind", "--cache-sim=yes", "--D1=49152,12,64", "--LL=2097152,16,64", f"--cachegrind-out-file={out}", sys.executable, wt + "/scripts/run_miplib_benchmark.py", "--worker-ours",
                        str(MAIN / ".miplib_cache" / f"{P}.mps"), "--time-limit", "250", "--threads", "1"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    open(out + ".log", "w").write(r.stderr + "\n" + r.stdout)
    v = {k: int(m[1].replace(",", "")) if (m := re.search(re.escape(n) + r":\s+([\d,]+)", r.stderr)) else None for k, n in (("ins", "I refs"), ("drefs", "D refs"), ("d1miss", "D1  misses"), ("llmiss", "LLd misses"))}
    res = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {}); it = re.findall(r"lp_iters (\d+)", r.stderr)
    js = {"problem": P, "limit": N, "arm": a, **v, "nodes": res.get("nodes"), "status": res.get("status"), "objective": res.get("objective"), "lp_iters": it[-1] if it else None, "secs_seen": res.get("time"), "rc": r.returncode}
    with LK, open(D / "res_icount.jsonl", "a") as f: f.write(json.dumps(js) + "\n")
    print(js, flush=True)
with ThreadPoolExecutor(int(sys.argv[4]) if len(sys.argv) > 4 else 4) as ex: list(ex.map(one, sys.argv[3].split(",")))
