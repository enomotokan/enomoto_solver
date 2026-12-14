"""satellites2-40 1T 種 1 の、根のヒューリスティクスの前の LCG (LCGBANK) の葉の LP の確かめ (HEAD5 の依頼 2026-12-12)。

腕: def (既定)・fm (`ENOMOTO_MIP_FMELIM=1`、fmelim_20261211 7.1 節で 82 秒の確かめが出た腕)。
どちらも `ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_LCGTK_DIAG=1` (LCG の 1 回ごとの壁時計・生の数)・`ENOMOTO_MIP_LCGLEAF_DIAG=1`
(葉の数・LP の秒・結果)。診断は道を変えない。上限 300 秒。使い方: run.py 腕... (並べる本数 = 腕の数)
"""
import os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
D = Path(__file__).parent
LOG = D / "logs"; LOG.mkdir(exist_ok=True)
TL = int(os.environ.get("TL", "300"))
ARMS = {"def": {}, "fm": {"ENOMOTO_MIP_FMELIM": "1"}}


def run(arm):
    mps = rb.fetch("satellites2-40", WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    th = os.environ.get("TH", "1")
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1",
               ENOMOTO_MIP_LCGTK_DIAG="1", ENOMOTO_MIP_LCGLEAF_DIAG="1", **ARMS[arm])
    lf = LOG / f"{arm}_{os.environ.get('TAG', 'tip')}.log"
    t0 = time.time()
    with open(lf, "w") as f:
        subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                       cwd=WT, env=env, stdout=f, stderr=subprocess.STDOUT, text=True, timeout=TL + 300)
    print(arm, round(time.time() - t0, 1), flush=True)


arms = sys.argv[1:] or ["def", "fm"]
with ThreadPoolExecutor(len(arms)) as ex:
    list(ex.map(run, arms))
