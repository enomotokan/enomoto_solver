"""ALNS-CP を 1 つの腕につき 11 回より多く呼ぶ問題 (= `ENOMOTO_MIP_ALNSROT` で選び方が変わりうる問題) を数える。既定、1T、種 1。
PKG=<置き場> J=2 python3 count.py count.jsonl。P58 は 300 秒、benchmark 240 問の残りは 120 秒。続きから回る。
「ALNS-CP summary」の calls (求解の終わりの腕ごとの回数) を残す。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; OUT = Path(sys.argv[1]); LK = threading.Lock()
P58 = [j[0] for j in json.load(open(D / "jobs_path_base.json"))]
A = json.load(open(D.parent / "rel240f_20261223/problems.json"))["all"]
L = [(p, 300) for p in P58] + [(p, 120) for p in A if p not in set(P58)]
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ["PKG"], ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
def one(j):
    p, tl = j
    if p in done: return
    f = next((str(x) for x in (R / f".miplib_cache/{p}.mps", Path(f"/home/user/mps_bench/{p}.mps")) if x.exists()), None)
    if f is None: print("なし", p, flush=True); return
    try: pr = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", f, "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, timeout=tl * 2 + 300, cwd="/")
    except subprocess.TimeoutExpired: return
    er = pr.stderr.decode(errors="replace"); m = re.findall(r"ALNS-CP summary: calls \[([\d, ]*)\]", er)
    res = next((json.loads(l) for l in reversed(pr.stdout.decode(errors="replace").strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    row = {"problem": p, "tl": tl, "calls": [int(x) for x in m[-1].split(",")] if m else None, "nsum": len(m), **{k: res.get(k) for k in ("status", "objective", "nodes", "time")}}
    with LK, open(OUT, "a") as g: g.write(json.dumps(row) + "\n")
with ThreadPoolExecutor(int(os.environ.get("J", "2"))) as ex: list(ex.map(one, L))
print("COUNTDONE")
