"""受け取るときの研磨の LP のうち、前に捨てた点と同じもの (ENOMOTO_MIP_POLISH_MEMO=1 で省けるもの) の割合を数える。
python3 memocount.py <秒> <並列> <問題,...> → memocount.jsonl (1T・種 1、作業木 es_d)。need: 研磨が要った解、hit: 省けた数、lps・secs: 実際に解いた温めた研磨の LP の数と秒"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path("/home/user/es_d"); OUT = D / "memocount.jsonl"; tl = sys.argv[1]
done = {r["problem"] for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(p):
    mps = D.parents[1] / ".miplib_cache" / f"{p}.mps"
    if p in done or not mps.exists(): return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_POLISH_MEMO="1")
    try: r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/", timeout=float(tl) * 4 + 120)
    except subprocess.TimeoutExpired: return
    j = [l for l in r.stdout.splitlines() if l.startswith("{")]; res = json.loads(j[-1]) if j else {}
    a = re.findall(r"POLISH_NEED\) (\d+) \(remembered, not resolved (\d+)\)", r.stderr); b = re.findall(r"POLISH_WARM: LPs (\d+) .*?, ([\d.]+)s, (\d+) iters", r.stderr)
    js = {"problem": p, "tl": tl, "status": res.get("status"), "nodes": res.get("nodes"), "time": res.get("time"), "need": int(a[-1][0]) if a else None, "hit": int(a[-1][1]) if a else None, "lps": int(b[-1][0]) if b else None, "secs": float(b[-1][1]) if b else None}
    open(OUT, "a").write(json.dumps(js) + "\n"); print(js, flush=True)
with ThreadPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(one, sys.argv[3].split(",")))
