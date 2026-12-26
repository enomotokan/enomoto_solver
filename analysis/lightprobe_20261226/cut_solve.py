"""打ち切り値つきのプロービングの既存の札 (OBJUB の p) と、成果型の止めを外した形の、解く時間を逐次に比べる。python3 cut_solve.py 作業木 秒 問題... → cut_solve.jsonl"""
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "/home/user/enomoto_solver/scripts"); import run_miplib_benchmark as rb
WT, TL = sys.argv[1], sys.argv[2]; A = ["既定", "g なし", "kcpn", "acpn"]; ENV = {"既定": {}, "g なし": {"ENOMOTO_MIP_PREMARG": "rdcvsp"}, "kcpn": {"ENOMOTO_MIP_OBJUB": "kcpn"}, "acpn": {"ENOMOTO_MIP_OBJUB": "acpn"}}
for p in sys.argv[3:]:
    f = str(rb.fetch(p, Path("/home/user/enomoto_solver/.miplib_cache")))
    for th in ("1",):
        for s in range(1, 4):
            for a in A[s - 1:] + A[:s - 1]:
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS=th, **ENV[a]); t = time.time()
                r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", TL, "--threads", th], env=env, cwd=WT, capture_output=True, text=True, timeout=float(TL) * 2 + 300)
                q = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"err": r.stderr[-200:]}); d = dict(p=p, th=th, arm=a, seed=s, wall=round(time.time() - t, 2), **{k: v for k, v in q.items() if not isinstance(v, (list, dict))})
                open(Path(__file__).with_name("cut_solve.jsonl"), "a").write(json.dumps(d) + "\n"); print({k: d.get(k) for k in ("p", "th", "arm", "seed", "wall", "status", "objective", "nodes", "err")}, flush=True)
