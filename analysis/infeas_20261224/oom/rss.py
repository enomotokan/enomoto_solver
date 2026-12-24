# 当方の作業プロセスを 1 問解かせ、RSS の時系列 (0.5 秒ごと) とそのときのログの最後の行、memcg の oom_kill の数を記録する
# 使い方: python3 rss.py <mps> <threads> <tl> <out の頭> [ENV=VAL...]
import os, subprocess, sys, time, json
mps, th, tl, out = sys.argv[1:5]
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TKSCAN="1", PYTHONPATH=os.path.join(R, "python"))
for a in sys.argv[5:]:
    k, v = a.split("=", 1); env[k] = v
MEMCG = "/sys/fs/cgroup/memory" + [l.split(":", 2)[2].strip() for l in open("/proc/self/cgroup") if ":memory:" in l][0]
def oomk():
    try:
        return int([l.split()[1] for l in open(MEMCG + "/memory.oom_control") if l.startswith("oom_kill ")][0])
    except Exception:
        return -1
k0 = oomk()
err = open(out + ".err", "w")
t0 = time.time()
p = subprocess.Popen([sys.executable, os.path.join(R, "scripts/run_miplib_benchmark.py"), "--worker-ours", mps, "--time-limit", tl, "--threads", th],
                     env=env, stdout=subprocess.PIPE, stderr=err, text=True, cwd="/")
ts = open(out + ".rss", "w")
peak = 0
while p.poll() is None:
    try:
        rss = int([l.split()[1] for l in open(f"/proc/{p.pid}/status") if l.startswith("VmRSS")][0]) // 1024
    except Exception:
        rss = -1
    peak = max(peak, rss)
    err.flush()
    try:
        with open(out + ".err", "rb") as f:
            f.seek(max(0, os.path.getsize(out + ".err") - 400)); last = f.read().decode("utf-8", "replace").strip().splitlines()[-1][:150]
    except Exception:
        last = ""
    ts.write(f"{time.time()-t0:.1f}\t{rss}\t{last}\n"); ts.flush()
    time.sleep(0.5)
so = p.stdout.read()
res = {"rc": p.returncode, "wall": round(time.time() - t0, 1), "peak_rss_mb": peak, "oom_kill_delta": oomk() - k0,
       "result": next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), None)}
json.dump(res, open(out + ".json", "w")); print(res)
