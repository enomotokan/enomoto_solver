"""cost266-UUE で直し後が遅く見えた (eff2.py) のが本物かの確かめ。同じバイナリで札だけ切り替える腕を足し、3 回ずつ順を回して 1 本ずつ解く。
上限は 250 秒のまま (道筋を変えないため)、LP の反復数が 150000 を越えたら自分の子を止める。反復数 K に着いた壁時計 (前後の進みの行から内挿) で比べる。
python3 eff3.py → res_eff3.jsonl (続きから)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; P = "cost266-UUE"; K = [20000, 50000, 100000, 145000]
OFF = {"ENOMOTO_MIP_LCGSEEN": "0", "ENOMOTO_MIP_LBSCAN_SKIP": "0"}
ARMS = {"before": ("/home/user/es_b", {}), "after": ("/home/user/es_a", {}), "seen0": ("/home/user/es_a", {"ENOMOTO_MIP_LCGSEEN": "0"}), "off2": ("/home/user/es_a", OFF)}
OUT = D / "res_eff3.jsonl"; done = {(r["arm"], r["rep"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat waste2 eff3\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    A = list(ARMS)
    for rep in (1, 2, 3):
        for a in (A if rep == 1 else A[::-1] if rep == 2 else A[2:] + A[:2]):
            if (a, rep) in done: continue
            wt, ex = ARMS[a]; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", **ex); t0 = time.time()
            pr = subprocess.Popen([sys.executable, wt + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(MAIN / ".miplib_cache" / f"{P}.mps"), "--time-limit", "250", "--threads", "1"], cwd="/", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
            pts = []; inc = []
            for l in pr.stderr:
                t = time.time() - t0
                if m := re.search(r"nodes +(\d+) open.*lp_iters (\d+)", l): pts.append((int(m[2]), t, int(m[1])))
                if m := re.match(r"MIP: new incumbent (\S+) at node (\d+)", l): inc.append((m[2], m[1], round(t, 2)))
                if pts and pts[-1][0] > 150000: break
            pr.kill(); pr.wait(); at = {}
            for k in K:
                i = next((i for i, x in enumerate(pts) if x[0] >= k), None)
                if i: (x0, t1, _), (x1, t2, _) = pts[i - 1], pts[i]; at[k] = round(t1 + (t2 - t1) * (k - x0) / (x1 - x0), 1)
            with open(OUT, "a") as f: f.write(json.dumps({"problem": P, "arm": a, "rep": rep, "at": at, "last": pts[-1] if pts else None, "inc": inc}) + "\n")
            print(rep, a, at, flush=True)
finally: MARK.unlink(missing_ok=True)
