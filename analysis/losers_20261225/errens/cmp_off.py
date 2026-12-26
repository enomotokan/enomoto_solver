"""試作 ERRENS・SUBSTOP を切ったときに既定の道筋が変わらないかの確かめ (check_default の代わり): python3 cmp_off.py → res_cmp_off.jsonl (続きから)。
試作の前 (作業木 ../es_tip、版 4d8d16c70a。TABSKIP の前だが TABSKIP は道筋を変えない) と今の版 (この作業木の python/、試作は切) で、下の問題を 1 スレッド・種 1・上限 200 秒で交互に解き、
状態・ノード数・目的値・秒を残す。切った試作は道筋を変えないはずなので、状態・ノード数・目的値は全部同じになるはず。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = ["air03", "neos8", "exp-1-500-5-5", "qnet1", "mik-250-20-75-4", "markshare_4_0", "eil33-2", "irp", "mas76", "drayage-25-23"]
ARMS = {"before": Path("/home/user/es_tip"), "after": MAIN}
OUT = D / "res_cmp_off.jsonl"
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat FVQq errens cmp_off\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    for i, p in enumerate(P):
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        for arm in (["before", "after"] if i % 2 == 0 else ["after", "before"]):
            if (p, arm) in done: continue
            wt = ARMS[arm]
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
            out = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "200", "--threads", "1"],
                                 cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
            res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "arm": arm, "status": res["status"], "nodes": res["nodes"], "objective": res["objective"], "time": res["time"]}) + "\n")
            print(p, arm, res["status"], res["nodes"], res["objective"], round(res["time"], 1), flush=True)
finally:
    MARK.unlink(missing_ok=True)
