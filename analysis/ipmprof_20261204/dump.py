"""根の LP (MIP の前処理・LP プロービングの後、カットの前、整数性なし) を mps/<問題>.mps に書き出す
(既存の診断 ENOMOTO_MIP_ROOTLP_BOTH_DIAG + ENOMOTO_MIP_ROOTLP_DUMP、analysis/rootlp_ipm_fail_20261105)。
書き出しが済んだら子を止める (書き出しの後の内点法はここでは使わない)。
使い方: python dump.py 時間の上限 問題..."""
import os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
WT = HERE.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
tl, probs = float(sys.argv[1]), sys.argv[2:]
(HERE / "mps").mkdir(exist_ok=True)
(HERE / "logs").mkdir(exist_ok=True)
for p in probs:
    f = HERE / "mps" / f"{p}.mps"
    if f.exists():
        print(p, "exists"); continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = dict(os.environ, ENOMOTO_MIP_ROOTLP_BOTH_DIAG="1", ENOMOTO_MIP_ROOTLP_IPM_ONLY="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_ROOTLP_DUMP=str(f))
    t0 = time.time()
    # 書き出しが済んだら (ファイルの大きさが 3 秒変わらなければ) 子を止める。書き出しの後の内点法は使わない
    logf = open(HERE / "logs" / f"{p}_dump.log", "w")
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "4"],
                          env=env, stdout=subprocess.DEVNULL, stderr=logf)
    last, same = -1, 0
    while pr.poll() is None and time.time() - t0 < tl + 600:
        time.sleep(1)
        sz = f.stat().st_size if f.exists() else -1
        same = same + 1 if sz == last and sz > 0 else 0
        last = sz
        if same >= 3:
            break
    if pr.poll() is None:
        pr.kill(); pr.wait()
    logf.close()
    print(p, "dumped" if f.exists() else "NOT dumped", round(time.time() - t0, 1), flush=True)
