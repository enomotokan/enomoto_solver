"""NODEPROF での計測: python prof2.py 問題 [秒 [スレッド [名札 環境変数=値 ...]]] → prof/<問題>.np.log (名札があれば prof/<問題>.<名札>.np.log) (ENOMOTO_MIP_NODEPROF の区間計時と回数、最後の行が RESULT)。
自分のソルバーだけ、1 スレッド (HiGHS の数は prof.py の prof/<問題>.json)。"""
import os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
name = sys.argv[1]; tl = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
th = int(sys.argv[3]) if len(sys.argv) > 3 else 1
tag = sys.argv[4] if len(sys.argv) > 4 else None
extra = dict(a.split("=", 1) for a in sys.argv[5:])
mps = WT / ".miplib_cache" / f"{name}.mps"
code = f"""
import sys, json, time
sys.path.insert(0, {str(WT / 'scripts')!r})
import run_miplib_benchmark as rb
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = rb._read_our_model_compat(bh, Path({str(mps)!r}))
t = time.perf_counter()
r = dict(m.solve(None, False, {tl}, None, None, {th}))
print("RESULT " + json.dumps({{k: r.get(k) for k in ("status", "objective", "nodes", "lp_iterations")}} | {{"wall": time.perf_counter() - t}}), flush=True)
"""
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"ENOMOTO_MIP_NODEPROF": "1"} | extra
p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=tl + 300)
(D / "prof" / (f"{name}.{tag}.np.log" if tag else f"{name}.np.log")).write_text(p.stderr + p.stdout)
print(name, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else "no result")
