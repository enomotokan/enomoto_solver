"""0.3.4 (腕 "vE") と 0.3.5 の束 (腕 "v5") を箱詰めで比べる。4T、直列、同じ (問題, 種) の腕を続けて、順は交互。続きから回る。
python3 bpab.py 出力.jsonl vE の python の置き場 v5 の python の置き場 秒 mps の置き場 種の一覧 (求解) 問題..."""
import json, os, subprocess, sys
out, V, tl, D, seeds, P = sys.argv[1], {"vE": sys.argv[2], "v5": sys.argv[3]}, sys.argv[4], sys.argv[5], sys.argv[6].split(","), sys.argv[7:]
W = "/home/user/enomoto_solver/scripts/run_miplib_benchmark.py"
done = {(r["name"], r["seed"], r["arm"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set(); i = 0
for p in P:
    for s in seeds:
        i += 1
        for a in (("vE", "v5"), ("v5", "vE"))[i % 2]:
            if (p, int(s), a) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=V[a], OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_T_MIP_SEED=s)
            pr = subprocess.run([sys.executable, W, "--worker-ours", f"{D}/{p}.mps", "--time-limit", tl, "--threads", "4"], env=env, capture_output=True, text=True)
            d = next((json.loads(l) for l in pr.stdout.splitlines() if l.startswith("{")), None)
            r = {"name": p, "seed": int(s), "arm": a, "rc": pr.returncode, **({k: d.get(k) for k in ("status", "objective", "bound", "time", "nodes")} if d else {"status": "crash", "err": pr.stderr[-400:]})}
            open(out, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
