"""元の問題を 4T で根の終わりまで解き、深さ 1 のサブ MIP を MPS に書き出す: python3 dump.py ours|highs MPS 名前 種 [秒の上限]
出る物: $RR/dump/<名前>_<o|h><種>/ に MPS、$RR/dump/<名前>_<o|h><種>.log に全ログ。根が終わったら (木の始まりの行) 止める。"""
import os, re, signal, subprocess, sys, time
from pathlib import Path
RR = Path(os.environ["RR"]); R = Path(__file__).resolve().parents[2]; V = Path(os.environ.get("VER", R))
who, mps, name, seed = sys.argv[1:5]; lim = float(sys.argv[5]) if len(sys.argv) > 5 else 300
d = RR / "dump" / f"{name}_{who[0]}{seed}"; d.mkdir(parents=True, exist_ok=True); log = Path(str(d) + ".log")
env = {k: v for k, v in os.environ.items() if k != "RR"}; env["OPENBLAS_NUM_THREADS"] = "1"
if who == "ours":
    env.update(PYTHONPATH=str(V / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_SUBMIP_DUMP=f"{d}/s")
    cmd = [sys.executable, str(V / "analysis/rel240g_20261228/worker.py"), "ours", mps, "600", "4", "1e-4"]; end = r"TRSTAT: tree start outer"
else:
    env.update(HIGHS_SUBDIAG="1", HIGHS_SUBDUMP=str(d)); cmd = [str(RR / "h/hdrv"), mps, "600", seed, "-", "1", "4"]; end = r"^RESULT"
t0 = time.time()
with open(log, "w") as f:
    p = subprocess.Popen(cmd, env=env, stdout=f, stderr=subprocess.STDOUT, cwd="/")
    while p.poll() is None and time.time() - t0 < lim:
        time.sleep(1)
        if re.search(end, log.read_text(errors="replace"), re.M): break
    if p.poll() is None: p.kill()
print(name, who, seed, f"{time.time() - t0:.0f}s", sorted(x.name for x in d.iterdir()))
