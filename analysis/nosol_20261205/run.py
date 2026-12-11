"""解なしの 28 問を ENOMOTO_MIP_LOG つきで 1 回ずつ回す (2026-12-05): python run.py (止めても同じコマンドで続きから)。
設定: rel240c で def_t1 と def_t4 の両方が解なしの問題は 4 スレッド、def_t1 だけ解なしの問題は 1 スレッド。600 秒・種 1・既定 (ほかの ENOMOTO_ は外す)。
ソルバーは同時に 1 つ。ログは logs/ に gzip で置く (3 MB を超えたら最初の 4000 行と最後の 1000 行だけ)。結果は res.jsonl。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from rows import P, R  # noqa: E402
OUT = D / "res.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
W = Path("/home/user/nosolwork"); W.mkdir(exist_ok=True)
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
HEAD = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
def has(p, c): return R[(p, c)]["result"].get("objective") is not None
def tree_rss(pid):
    tot = 0.0; st = [pid]
    while st:
        q = st.pop()
        try:
            for l in open(f"/proc/{q}/status"):
                if l.startswith("VmRSS:"): tot += int(l.split()[1]) / 1024
            for t in os.listdir(f"/proc/{q}/task"):
                st += [int(c) for c in open(f"/proc/{q}/task/{t}/children").read().split()]
        except OSError:
            pass
    return tot
def keep(f):
    b = f.read_bytes(); z = gzip.compress(b)
    if len(z) > 3 << 20:
        ls = b.decode(errors="replace").splitlines()
        z = gzip.compress(("\n".join(ls[:4000] + [f"---- {len(ls) - 5000} 行を略 ----"] + ls[-1000:]) + "\n").encode())
    (LOGS / (f.name + ".gz")).write_bytes(z); f.unlink()
TL = 600
for p in P:
    if p in done: continue
    th = 1 if has(p, "def_t4") and not has(p, "def_t1") else 4
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TRACE_INC="1")
    logf = W / f"{p}_t{th}.log"
    t0 = time.time(); peak = 0.0
    with open(logf, "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=lf, text=True)
        while pr.poll() is None:
            peak = max(peak, tree_rss(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > TL + 300: pr.kill(); break
        out, _ = pr.communicate()
        lf.write(out)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    keep(logf)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "tl": TL, "result": res, "max_rss_mb": round(peak), "wall": round(time.time() - t0, 1),
                            "head": HEAD, "cpu": open("/proc/cpuinfo").read().split("model name\t: ")[1].split("\n")[0], "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, th, res.get("status"), res.get("objective"), res.get("time"), round(peak), flush=True)
