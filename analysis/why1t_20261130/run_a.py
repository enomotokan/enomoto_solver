"""why1t 10 節 (利用者の判断 (a)): pg5_34 の def と R (RESTORE_MAP=0 + HL2_D2=0) を種 4〜10 で (1 スレッド、600 秒、ログつき)。
分担の分け方 (利用者の判断 (c)): 同じ種・問題の全部の構成を同じ機械で回す (`run.py` の JOBS[K::N] は構成と機械がそろった)。
ここでは全部を 1 台 (GGo5) で、3 本ずつ同時に回す。比べるのはノード数と ticks (道筋は決定的)。
使い方: python run_a.py [並列数]  → res_a.jsonl、logs/pg5_34_{cfg}_s{seed}.log.gz"""
import gzip, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OFF = {"def": {}, "R": {"ENOMOTO_MIP_RESTORE_MAP": "0", "ENOMOTO_MIP_HL2_D2": "0"}}
JOBS = [("pg5_34", c, s) for s in range(4, 11) for c in ("def", "R")]
OUT = D / "res_a.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
TL = 600
def one(job):
    p, c, s = job
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TREE_RESTART_LOG": "1", **OFF[c]})
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        err = pr.stderr
    except subprocess.TimeoutExpired:
        result, err = {"status": "hang"}, ""
    (D / "logs").mkdir(exist_ok=True)
    with gzip.open(D / "logs" / f"{p}_{c}_s{s}.log.gz", "wt") as f:
        f.write(err)
    row = {"problem": p, "cfg": c, "seed": s, "wall": round(time.time() - t0, 1), "result": result}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, c, s, result.get("status"), result.get("time"), result.get("nodes"), flush=True)
n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
with ThreadPoolExecutor(n) as ex:
    list(ex.map(one, [j for j in JOBS if j not in done]))
