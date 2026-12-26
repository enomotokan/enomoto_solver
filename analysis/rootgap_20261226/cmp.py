"""base_rhs_noise の直しの前後を 1 スレッド・種 1 で交互に解き、状態・ノード数・目的値・秒を残す (道筋は変わらないはず)。python3 cmp.py 前の作業木 後の作業木 [問題,...] [秒] → res_cmp.jsonl (続きから)"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb
P = sys.argv[3].split(",") if len(sys.argv) > 3 else ["supportcase7", "supportcase7", "supportcase7", "air03", "neos8", "exp-1-500-5-5", "qnet1", "mik-250-20-75-4", "ns1116954", "binkar10_1", "neos17", "piperout-08", "irp", "bnatt400", "pg", "neos-957323",
     "physiciansched6-2", "30n20b8", "n5-3", "neos-1445765", "air05", "mas76", "nursesched-sprint02", "piperout-27", "neos-860300", "mc11", "h80x6320d", "p200x1188c", "roll3000"]
TL = sys.argv[4] if len(sys.argv) > 4 else "300"; ARMS = {"before": Path(sys.argv[1]), "after": Path(sys.argv[2])}; OUT = D / "res_cmp.jsonl"
done = {(r["i"], r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat CONFLEVELS rootgap cmp\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    for i, p in enumerate(P):
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        for arm in (["before", "after"] if i % 2 == 0 else ["after", "before"]):
            if (i, p, arm) in done: continue
            wt = ARMS[arm]; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
            out = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", "1"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
            r = json.loads([l for l in out.splitlines() if l.startswith("{")][-1]); d = {"i": i, "problem": p, "arm": arm, **{k: r.get(k) for k in ("status", "nodes", "objective", "bound", "lp_iterations", "time")}}
            open(OUT, "a").write(json.dumps(d) + "\n"); print(i, p, arm, d["status"], d["nodes"], d["objective"], d["lp_iterations"], round(d["time"], 1), flush=True)
finally: MARK.unlink(missing_ok=True)
