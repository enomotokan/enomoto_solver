#!/usr/bin/env python3
"""CLAUSELEN の 1T だけの既定の下書き (draft_1t.patch) の道筋の確かめ。
python3 cmp_cl.py <出力.jsonl> : 腕ごと (作業木, 旗, スレッド数) に、問題・種を解いて 状態・ノード数・目的値・CLAUSELEN の行の数 を残す。再開できる。
"""
import json, os, subprocess, sys, time, re
sys.path.insert(0, "/home/user/es_cl/scripts")
import run_miplib_benchmark as rb
OUT = sys.argv[1]
TIP, CL = "/home/user/es_tip", "/home/user/es_cl"
# (名前, 作業木, ENOMOTO_MIP_CLAUSELEN の値 (None = 付けない), スレッド数)
ARMS = [("tip_none", TIP, None, 1), ("tip_lt", TIP, "lt", 1), ("cl_none", CL, None, 1), ("cl_0", CL, "0", 1), ("cl_off", CL, "off", 1),
        ("tip_none4", TIP, None, 4), ("cl_none4", CL, None, 4), ("cl_0_4", CL, "0", 4), ("cl_lt4", CL, "lt", 4)]
PROBS1 = ["noswot", "mas76", "neos5", "pk1", "mik-250-20-75-4", "markshare_4_0"]
PROBS4 = ["noswot", "mas76", "mik-250-20-75-4"]
TL = 120
done = set()
if os.path.exists(OUT):
    for l in open(OUT):
        r = json.loads(l); done.add((r["arm"], r["problem"], r["seed"]))
for name, wt, flag, th in ARMS:
    for p in (PROBS1 if th == 1 else PROBS4):
        for seed in (1, 2):
            if (name, p, seed) in done: continue
            mps = rb.fetch(p, __import__("pathlib").Path("/home/user/es_ta/.miplib_cache"))
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            if flag is not None: env["ENOMOTO_MIP_CLAUSELEN"] = flag
            env.update({"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": wt + "/python", "ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1"})
            t0 = time.time()
            pr = subprocess.run([sys.executable, wt + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)], cwd=wt, env=env, capture_output=True, text=True)
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash", "rc": pr.returncode}
            ncl = sum(1 for l in pr.stderr.splitlines() if "CLAUSELEN" in l)
            rec = {"arm": name, "problem": p, "seed": seed, "threads": th, "status": res.get("status"), "nodes": res.get("nodes"), "objective": res.get("objective"), "time": res.get("time"), "clauselen_lines": ncl, "wall": round(time.time() - t0, 1)}
            with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
            print(json.dumps(rec), flush=True)
print("ALLDONE")
