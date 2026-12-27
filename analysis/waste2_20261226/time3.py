"""解ける問題の秒を、2 つの腕で交互に 3 回ずつ、1 本ずつ測る。python3 time3.py <出力.jsonl> <上限の秒> <問題,...> <種,...> <回数> <腕0=作業木[,環境変数=値]> <腕1=…> (続きから)"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = Path(sys.argv[1]); TL = sys.argv[2]
ARMS = [(a.split("=", 1)[0], a.split("=", 1)[1].split(",")) for a in sys.argv[6:8]]
done = {(r["problem"], r["seed"], r["arm"], r["rep"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat waste2 time3\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    for p in sys.argv[3].split(","):
        for s in sys.argv[4].split(","):
            for rep in range(1, int(sys.argv[5]) + 1):
                for nm, (wt, *ex) in (ARMS if (rep + int(s)) % 2 == 0 else ARMS[::-1]):
                    if (p, s, nm, rep) in done: continue
                    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_LOG="1", **dict(x.split("=", 1) for x in ex))
                    r = subprocess.run([sys.executable, wt + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
                    res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
                    keep = [l[:300] for l in r.stderr.splitlines() if any(k in l for k in ("PRBENUM b:", "PRBENUM:", "POLISH_WARM: LPs", "POLISH_NEED", "new incumbent")) or "root LP" in l and "iters" in l][-14:]
                    with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "seed": s, "arm": nm, "rep": rep, **{k: res[k] for k in ("status", "nodes", "objective", "bound", "time")}, "log": keep}) + "\n")
                    print(p, s, nm, rep, res["status"], res["nodes"], res["objective"], res["bound"], round(res["time"], 1), flush=True)
finally: MARK.unlink(missing_ok=True)
