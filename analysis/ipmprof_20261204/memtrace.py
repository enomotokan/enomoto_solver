"""当方の内点法 + クロスオーバーを 1 回回し、0.5 秒おきに VmRSS を取って、ENOMOTO_DEBUG_IPM のログの行 (時刻つき) と並べる。
使い方: python memtrace.py 問題 スレッド数 出力   (段ごとのメモリの山を見るため)"""
import os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
p, th, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
code = f'''
import enomoto_solver as e, sys, time
M = e.Model(); M.readModel("{HERE / 'mps' / (p + '.mps')}")
print("READ_DONE", time.time(), file=sys.stderr, flush=True)
s = M.solve(lp_solver="ipm_crossover", threads={th}, time_limit=600)
print("SOLVE_DONE", time.time(), s.status, file=sys.stderr, flush=True)
'''
env = dict(os.environ, ENOMOTO_DEBUG_IPM="1", ENOMOTO_DEBUG_CROSSOVER="1")
t0 = time.time()
pr = subprocess.Popen([sys.executable, "-c", code], env=env, stderr=subprocess.PIPE, text=True, bufsize=1)
import threading
lines = []
def rd():
    for l in pr.stderr:
        lines.append((time.time() - t0, l.rstrip()))
th_ = threading.Thread(target=rd); th_.start()
samples = []
while pr.poll() is None:
    try:
        for l in open(f"/proc/{pr.pid}/status"):
            if l.startswith("VmRSS"):
                samples.append((time.time() - t0, int(l.split()[1]) // 1024))
    except FileNotFoundError:
        break
    time.sleep(0.5)
th_.join()
with out.open("w") as f:
    ev = [(t, "RSS", f"{mb} MB") for t, mb in samples] + [(t, "LOG", l[:160].rstrip()) for t, l in lines if not l.startswith("IPM it=") and not l.startswith("IPM t=")]
    for t, k, v in sorted(ev):
        f.write(f"{t:8.2f} {k} {v}\n")
print("max RSS", max(mb for _, mb in samples), "MB")
