"""根の VI の締めを入れた問題 (<問題>.vi.mps) と入れない問題 (<問題>.base.mps) を、作業木のソルバーで 1 スレッド・逐次に解き比べる。
python3 vi_solve.py 置き場所 作業木 種の数 秒 問題... → vi_solve.jsonl"""
import json, os, subprocess, sys, time
from pathlib import Path
D, WT, K, TL = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
for p in sys.argv[5:]:
    for s in range(1, K + 1):
        for a in (("base", "vi") if s % 2 else ("vi", "base")):
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1"); t = time.time()
            r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{D}/{p}.{a}.mps", "--time-limit", TL, "--threads", "1"], env=env, cwd=WT, capture_output=True, text=True, timeout=float(TL) * 2 + 300)
            q = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"err": r.stderr[-200:]}); d = dict(p=p, arm=a, seed=s, wall=round(time.time() - t, 2), **{k: v for k, v in q.items() if not isinstance(v, (list, dict))})
            open(Path(__file__).with_name("vi_solve.jsonl"), "a").write(json.dumps(d) + "\n"); print({k: d.get(k) for k in ("p", "arm", "seed", "wall", "status", "objective", "bound", "nodes")}, flush=True)
