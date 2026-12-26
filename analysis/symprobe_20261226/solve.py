"""プロービングの中のオービトープの固定を外す (ORBPP_REPROBE=r) と変わる 2 問の解く比べ。直列・300 秒。python3 solve.py → solve.jsonl (続きから回る)"""
import atexit, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
M = W / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat symprobe\n"); atexit.register(lambda: M.unlink(missing_ok=True))
O = D / "solve.jsonl"; done = {tuple(json.loads(l)[k] for k in ("p", "s", "th", "a")) for l in open(O)} if O.exists() else set()
for th in (1, 4):
    for s in (1, 2, 3):
        for p in ("misc07", "graph20-20-1rand"):
            for a in (("0", "r") if s % 2 else ("r", "0")):
                if (p, s, th, a) in done: continue
                e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(s)}
                if a == "r": e["ENOMOTO_MIP_ORBPP_REPROBE"] = "r"
                t = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", "300", "--threads", str(th)], env=e, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
                x = json.loads([l for l in t.splitlines() if l.startswith("{")][-1])
                open(O, "a").write(json.dumps({"p": p, "s": s, "th": th, "a": a, "at": time.strftime("%m-%d %H:%M"), "result": x}) + "\n")
                print(p, s, f"{th}T", a, x["status"], round(x["time"], 1), x["nodes"], x["objective"], x["bound"], flush=True)
