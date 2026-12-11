"""段 2: ログ付きで 1 回解く: python analysis/primal4t_20261211/s2/logrun.py 問題 腕 種 [秒] [ENV=値 ...]
- 腕: v021 (`<repo>/.v021env`) か def (pip install -e . した版)。4 スレッド。
- ENOMOTO_MIP_LOG=1 (と def は ENOMOTO_MIP_TRACE_INC=1) で、標準エラーを LOGDIR/問題_腕_s種[_印].log に書く (リポジトリには入れない。大きい)。
- 終わりに、`MIP: new incumbent 値 at node N (秒) [部品]` の行を抜き出して表示する。ENV=値 で既定オフの印を足せる (印はファイル名に付く)。"""
import os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGDIR = Path(os.environ.get("LOGDIR", "/tmp/claude-0/-home-user-enomoto-solver/2958d286-7684-596b-ba47-dea5ade0c837/scratchpad/p4logs"))
LOGDIR.mkdir(parents=True, exist_ok=True)
p, arm, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
tl = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 600
extra = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
tag = "_".join(f"{k.replace('ENOMOTO_MIP_', '').replace('ENOMOTO_T_MIP_', 'T')}={v.rsplit('/', 1)[-1]}" for k, v in extra.items())
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_T_MIP_SEED=str(seed), OPENBLAS_NUM_THREADS="1")
if arm == "def": env["ENOMOTO_MIP_TRACE_INC"] = "1"
else: env.pop("PYTHONPATH", None)
env.update(extra)
py = str(WT / ".v021env/bin/python") if arm == "v021" else sys.executable
mps = rb.fetch(p, WT / ".miplib_cache")
log = LOGDIR / f"{p}_{arm}_s{seed}{'_' + tag if tag else ''}.log"
t0 = time.time()
with open(log, "w") as ef:
    r = subprocess.run([py, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "4"],
                       cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
print(p, arm, seed, tag, f"{time.time() - t0:.0f}s", [l for l in r.stdout.splitlines() if l.startswith("{")][-1:])
for l in open(log, errors="replace"):
    if re.match(r"MIP: new incumbent", l): print("  ", l.strip()[:160])
