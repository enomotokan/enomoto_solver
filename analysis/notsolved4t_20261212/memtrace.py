"""1 問を解きながら RSS を 0.1 秒ごとに読み、ログの各行に届いた時刻と その時の RSS を付けて書き出す。
使い方: python memtrace.py 問題名 スレッド数 秒 出力 [ENV=VAL ...]
出力の各行: 経過秒 RSS(MB) ログの行 (RSS 行は "RSS" とだけ書く。RSS が 200 MB 以上増えたときだけ)。"""
import os, subprocess, sys, threading, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
name, th, tl, out = sys.argv[1:5]
env = dict({k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=th)
for kv in sys.argv[5:]:
    k, v = kv.split("=", 1); env[k] = v
mps = next(p for p in sorted((WT / ".miplib_cache").glob(name + ".*")))
cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th]
t0 = time.time()
pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
cur = [0.0]; peak = [0.0]
def rss():
    try:
        for l in open(f"/proc/{pr.pid}/status"):
            if l.startswith("VmRSS"): return int(l.split()[1]) / 1024
    except OSError: pass
    return 0.0
f = open(out, "w")
lk = threading.Lock()
def emit(s):
    with lk: f.write(f"{time.time()-t0:8.2f} {cur[0]:8.0f} {s}\n"); f.flush()
def poll():
    last = 0.0
    while pr.poll() is None:
        cur[0] = rss(); peak[0] = max(peak[0], cur[0])
        if abs(cur[0] - last) >= 200: emit("RSS"); last = cur[0]
        time.sleep(0.1)
threading.Thread(target=poll, daemon=True).start()
def err():
    for l in pr.stderr: emit(l.rstrip()[:300])
te = threading.Thread(target=err); te.start()
o = pr.stdout.read(); pr.wait(); te.join()
emit(f"END peak {peak[0]:.0f} MB rc {pr.returncode} {o.strip()[-300:]}")
