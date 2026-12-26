"""案 1 (r: ENOMOTO_MIP_CLQROWSEP=1、行から始める分離) と案 2 (s: ENOMOTO_MIP_CLQSTART=1、始点 500 個の上限なし) を既定 (0) と比べる。直列。
python3 run.py solve 腕,腕 スレッド数 種,種 [問題 ...] : 300 秒の解く比べ → res.jsonl。問題の既定は P58。
python3 run.py root 腕,腕 1 種 [問題 ...] : 根のカットの終わり (CUTSTOP の最初の行) で止める → root.jsonl。続きから回る。TL=秒 で上限を変える。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; TL = int(os.environ.get("TL", 300))
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
P58 = json.load(open(W / "analysis/lcggain_20261208/p58.json")); K = {"r": "ENOMOTO_MIP_CLQROWSEP", "s": "ENOMOTO_MIP_CLQSTART"}
SRC = subprocess.run(["git", "-C", str(W), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
M = W / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat clqrowsep\n"); atexit.register(lambda: M.unlink(missing_ok=True))
mode, arms, th, seeds = sys.argv[1], sys.argv[2].split(","), sys.argv[3], [int(x) for x in sys.argv[4].split(",")]
OUT = D / ("res.jsonl" if mode == "solve" else "root.jsonl"); key = lambda r: (r["p"], r["s"], r["th"], r["a"], r["tl"])
done = {key(json.loads(l)) for l in open(OUT)} if OUT.exists() else set()
def run(p, s, a):
    r = {"p": p, "s": s, "th": int(th), "a": a, "tl": TL}
    if key(r) in done: return
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_CUTSTOP_LOG": "1"} | {K[c]: "1" for c in a if c in K}
    c = [sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", str(TL), "--threads", th]
    t0 = time.time(); L = []; end = None
    q = subprocess.Popen(c, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    for l in q.stdout:
        if re.match(r"MIP: (CLQSTART|CLQROWSEP):|CUTSTOP \{\"reason|\{\"status", l): L.append(l)
        if l.startswith('CUTSTOP {"reason') and end is None:
            end = json.loads(l[8:])
            if mode == "root": q.kill(); break
    q.wait(); t = "".join(L)
    x = next((json.loads(l) for l in reversed(L) if l.startswith('{"status')), None)
    n = [int(v) for v in re.findall(r"from (\d+) starts", t)]; rs = [(int(u), float(v)) for u, v in re.findall(r"CLQROWSEP: (\d+) new.*\(([\d.]+)s\)", t)]
    r |= {"src": SRC, "at": time.strftime("%m-%d %H:%M"), "wall": round(time.time() - t0, 1), "root": end, "over500": sum(v > 500 for v in n), "calls": len(rs) or len(n), "newcuts": sum(u for u, _ in rs), "sepsecs": round(sum(v for _, v in rs), 3), "stopped": t.count("(stopped by work)"), "result": x or ({"status": "crash"} if mode == "solve" else None)}
    open(OUT, "a").write(json.dumps(r) + "\n")
    print(p, s, th + "T", a, *(([x and x["status"], x and x.get("time"), x and x.get("nodes"), x and x.get("objective"), x and x.get("bound")] if mode == "solve" else [r["wall"], end and (end["obj0"], end["obj1"], end["rounds"], end["t_loop"])])), "新", r["newcuts"], "500超", r["over500"], flush=True)
for s in seeds:
    for i, p in enumerate(sys.argv[5:] or P58):
        k = (i + s) % len(arms)
        for a in arms[k:] + arms[:k]: run(p, s, a)
print("全部終わり")
