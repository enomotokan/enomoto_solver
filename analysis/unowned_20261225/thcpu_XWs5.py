"""G5SEQ_CONT=q の交互の組で、側ごとに実際に使った CPU 秒を読む (/proc/<pid>/task/*/stat を 0.5 秒おき)。秒の比べには使わない。
python3 thcpu_XWs5.py 問題 種 秒 作業木 出力の置き場。根の LP の間 (stderr の「solving the root LP」から「root LP 値」または「stopped」まで) の増えを出す"""
import json, os, subprocess, sys, threading, time
from pathlib import Path
p, seed, tl, wt, od = sys.argv[1:6]
M = Path(__file__).resolve().parents[2]
mps = next((M / ".miplib_cache").glob(p + ".mps*"))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{wt}/python", ENOMOTO_MIP_LOG="1", ENOMOTO_DEBUG_RACE="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_G5SEQ_CONT="q")
pr = subprocess.Popen([sys.executable, f"{wt}/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
HZ = os.sysconf("SC_CLK_TCK")
st = {"on": False, "end": False}
lines = []


def rd():
    for l in pr.stderr:
        lines.append(l)
        if "solving the root LP" in l and not st["end"]:
            st["on"] = True
        elif st["on"] and (l.startswith("MIP: root LP stopped") or (l.startswith("MIP: root LP ") and "iters" in l)):
            st["on"], st["end"] = False, True


th = threading.Thread(target=rd, daemon=True)
th.start()
base, last, t0 = {}, {}, None
while pr.poll() is None and not st["end"]:
    now = {}
    try:
        for t in os.listdir(f"/proc/{pr.pid}/task"):
            try:
                a, b = open(f"/proc/{pr.pid}/task/{t}/stat").read().rsplit(")", 1)
                f = b.split()
                now[int(t)] = (a.split("(", 1)[1], (int(f[11]) + int(f[12])) / HZ)
            except OSError:
                pass
    except OSError:
        break
    if not st["on"]:
        base = now
    else:
        t0 = t0 or time.time()
        last.update(now)
    time.sleep(0.5)
el = time.time() - (t0 or time.time())
if pr.poll() is None:
    pr.kill()
pr.wait(); th.join(5)
Path(od).mkdir(exist_ok=True)
open(f"{od}/{p}_s{seed}.err", "w").writelines(lines)
use = [(t, n, round(c - base.get(t, ("", 0))[1], 1)) for t, (n, c) in sorted(last.items())]
i = next((k for k, l in enumerate(lines) if "solving the root LP" in l), 0)
print(json.dumps({"problem": p, "seed": seed, "root_lp_sec": round(el, 1), "threads": [u for u in use if u[2] >= 0.1 or "seq" in u[1]],
                  "log": [l.strip()[:230] for l in lines[i:] if "G5SEQ" in l or l.startswith("MIP: root LP ")][:6]}, ensure_ascii=False))
