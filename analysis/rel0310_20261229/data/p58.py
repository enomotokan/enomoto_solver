"""2 つの版を P58 で直列・交互に解く: python3 p58.py 作業の置き場 スレッド 問題の一覧 出力.jsonl 版A 版B [秒 60]。問題ごとに順を入れ替え、終わった組は飛ばす"""
import json, os, subprocess, sys, time
S, th, lst, out, A, B = sys.argv[1:7]; tl = sys.argv[7] if len(sys.argv) > 7 else "60"; R = "/home/user/enomoto_solver"
done = {tuple(json.loads(l)[:2]) for l in open(out)} if os.path.exists(out) else set()
with open(out, "a") as f:
    for i, n in enumerate(sorted(set(open(lst).read().split()))):
        for a in (A, B) if i % 2 else (B, A):
            if (n, a) in done: continue
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{a}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=th); t = time.time()
            r = subprocess.run([sys.executable, R + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{S}/miplib/{n}.mps", "--time-limit", tl, "--threads", th], env=e, capture_output=True, text=True, errors="replace", cwd="/")
            q = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {}); f.write(json.dumps([n, a, q.get("status"), q.get("time"), q.get("objective"), q.get("nodes"), round(time.time() - t, 2)]) + "\n"); f.flush()
