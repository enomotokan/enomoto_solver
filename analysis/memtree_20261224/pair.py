"""2 つの版の通しの秒と道筋の比べ (直列・交互)。python3 pair.py <出力 jsonl> <前,後> <秒> <回の並び 例 ABBA> <問題,…>
1T・種 1。計測中の印を置く。続きから回る (問題 × 回)。まとめは pairsum.py。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; OUT = Path(sys.argv[1]); ARM = dict(zip("AB", sys.argv[2].split(","))); TL, ORD = sys.argv[3], sys.argv[4]
M = WT / ".git" / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat memtree pair\nstart {time.strftime('%F %T')}\n"); atexit.register(lambda: M.unlink(missing_ok=True))
done = {(r["problem"], r["i"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
for i, x in enumerate(ORD):
    for p in sys.argv[5].split(","):
        if (p, i) in done: continue
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", "1"], env=dict(env0, PYTHONPATH=f"/home/user/es_ab/{ARM[x]}/python"), capture_output=True, text=True, cwd="/")
        r = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
        tk = re.findall(r"MIP: TICKS cpu.*?total (\d+)", pr.stderr); it = re.findall(r"MIP: +[0-9.]+s nodes.*?lp_iters (\d+)", pr.stderr)
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "i": i, "arm": ARM[x], "status": r["status"], "nodes": r.get("nodes"), "objective": r.get("objective"), "time": r.get("time"), "ticks": tk[-1] if tk else None, "lp_iters": it[-1] if it else None}) + "\n")
