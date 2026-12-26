"""直しの効きの測り直し (合わせた後の先端): 直した先端 (after)・直し 4 つと ../lbskip_20261226 を外した版 (before)・lbskip だけ残した版 (lb) を、
1T・種 1・250 秒で交互に 2 回ずつ、1 本ずつ解く。python3 eff2.py → res_eff2.jsonl (続きから)、ログは $PERFDIR/eff2_<問題>_<腕>_<回>.log.gz
秒は eff2_ana.py が、ログの反復数・ノード数まで同じ行どうしで、前処理も含む壁時計 (標準エラーに着いた時刻) で比べる。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
P = ["cost266-UUE", "neos-3555904-turama", "eilA101-2", "supportcase12", "neos-5188808-nattai"]
ARMS = {"before": "/home/user/es_b", "lb": "/home/user/es_c", "after": "/home/user/es_a"}
OUT = D / "res_eff2.jsonl"; PD = os.environ.get("PERFDIR", "/home/user/perf_w2")
done = {(r["problem"], r["arm"], r["rep"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat waste2 eff2\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    for p in P:
        for rep in (1, 2):
            for a in (["before", "lb", "after"] if rep == 1 else ["after", "lb", "before"]):
                if a == "lb" and p not in ("supportcase12", "neos-3555904-turama"): continue
                if (p, a, rep) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ARMS[a] + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
                t0 = time.time()
                pr = subprocess.Popen([sys.executable, ARMS[a] + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", "250", "--threads", "1"],
                                      cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
                with gzip.open(f"{PD}/eff2_{p}_{a}_{rep}.log.gz", "wt") as f:
                    for l in pr.stderr: f.write(f"{time.time() - t0:.2f}\t{l}")
                res = json.loads([l for l in pr.stdout.read().splitlines() if l.startswith("{")][-1]); pr.wait()
                with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": a, "rep": rep, "status": res["status"], "nodes": res["nodes"], "objective": res["objective"], "bound": res["bound"], "time": res["time"]}) + "\n")
                print(p, a, rep, res["status"], res["nodes"], res["objective"], flush=True)
finally: MARK.unlink(missing_ok=True)
