"""木とノードの処理の内訳の計測 (analysis/effaudit_20261204/tree.md)。
python prof.py 問題 [秒] → prof/<問題>.ours.log (ENOMOTO_MIP_XPROF の区間計時) と prof/<問題>.json (自分と HiGHS 1.15.1 のノード数・時間)。
1 スレッド、1 つずつ順に解く (自分 → HiGHS)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
name = sys.argv[1]; tl = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
mps = WT / ".miplib_cache" / f"{name}.mps"
(D / "prof").mkdir(exist_ok=True)
ours_code = f"""
import sys, json, time
sys.path.insert(0, {str(WT / 'scripts')!r})
import run_miplib_benchmark as rb
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = rb._read_our_model_compat(bh, Path({str(mps)!r}))
t = time.perf_counter()
r = m.solve(None, False, {tl}, None, None, 1)
r = dict(r)
print("RESULT " + json.dumps({{k: r.get(k) for k in ("status", "objective", "bound", "nodes", "lp_iterations", "root_lp_time", "time")}} | {{"wall": time.perf_counter() - t}}))
"""
env = dict(os.environ, ENOMOTO_MIP_XPROF="1")
p = subprocess.run([sys.executable, "-c", ours_code], env=env, capture_output=True, text=True, timeout=tl + 300)
(D / "prof" / f"{name}.ours.log").write_text(p.stdout + p.stderr)
ours = next((json.loads(l[7:]) for l in p.stdout.splitlines() if l.startswith("RESULT ")), None)
hc = [sys.executable, str(WT / "scripts" / "run_miplib_benchmark.py"), "--worker-highs", str(mps), "--time-limit", str(tl), "--threads", "1"]
h = subprocess.run(hc, capture_output=True, text=True, timeout=tl + 300)
hi = json.loads(h.stdout.strip().splitlines()[-1]) if h.stdout.strip() else None
out = {"problem": name, "tl": tl, "ours": ours, "highs": hi}
(D / "prof" / f"{name}.json").write_text(json.dumps(out) + "\n")
print(json.dumps(out))
