"""PACKALNS の計測。PKG=<enomoto_solver/ を持つ置き場> [J=並列数] python3 run.py jobs.json res.jsonl
jobs.json は [[問題, 種, 時間の上限, スレッド, 札, {環境変数}], ...]。続きから回る (札・問題・種・スレッド)。札 highs は HiGHS 1.16.1。
問題は bp* が /home/user/bp_mps (gen.py)、ほかは .miplib_cache。packdp の 呼んだ回数/改善/手間 と、最後の暫定解の出どころ・秒も残す。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; REPO = D.parents[1]; PKG = os.environ.get("PKG", "/home/user/pkg_pack2"); OUT = Path(sys.argv[2]); lock = threading.Lock()
key = lambda r: (r["tag"], r["problem"], r["seed"], r["nt"])
done = {key(r) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PKG)
def one(j):
    p, seed, tl, nt, tag, ex = j
    if (tag, p, seed, nt) in done: return
    mps = f"/home/user/bp_mps/{p}.mps" if p.startswith("bp") and p[2:].isdigit() else next((str(f) for f in (REPO / f".miplib_cache/{p}.mps", Path(f"/home/user/mps_bench/{p}.mps")) if f.exists()), p)
    hi = tag == "highs"; env = {**env0} if hi else {**env0, "ENOMOTO_MIP_THREADS": str(nt), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": str(seed), **ex}
    pr = subprocess.run([sys.executable, str(REPO / "scripts/run_miplib_benchmark.py"), "--worker-highs" if hi else "--worker-ours", mps, "--time-limit", str(tl), "--threads", str(nt)], env=env, capture_output=True, text=True, timeout=tl * 2 + 200, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-300:]})
    pk = re.findall(r"packdp (\d+/\d+/[\d.]+)", pr.stderr); inc = re.findall(r"new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*?)\]", pr.stderr)
    row = {"tag": tag, "problem": p, "seed": seed, "nt": nt, "tl": tl, "env": ex, "packdp": pk[-1:] , "last_inc": inc[-1:], "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "rc", "err") if res.get(k) is not None}}
    with lock:
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(tag, p, seed, nt, res.get("status"), res.get("objective"), res.get("nodes"), round(res.get("time") or 0, 2), pk[-1:], flush=True)
with ThreadPoolExecutor(int(os.environ.get("J", "1"))) as ex: list(ex.map(one, json.load(open(sys.argv[1]))))
