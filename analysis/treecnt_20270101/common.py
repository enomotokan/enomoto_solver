"""treecnt の共通: 最適値の打ち切り値・1 回の起動・計測中の印。"""
import atexit, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(os.environ.get("TREECNT_WT", "/home/user/es_treecnt"))
V = {p: v["value"] for p, v in json.load(open(MAIN / "analysis/rel240c_20261204/solu.json")).items() if v and v.get("kind") == "opt"} | {"noswot": -41.0, "qiu": -132.873137}
def maximize(p):
    for l in open(MAIN / ".miplib_cache" / f"{p}.mps"):
        t = l.split()
        if t and (t[0].startswith("MAX") or (t[0] == "OBJSENSE" and len(t) > 1 and t[1].startswith("MAX"))): return True
        if t and t[0] == "ROWS": return False
def cutoff(p): o = V[p]; e = 1e-6 * max(1.0, abs(o)); return repr(o - e if maximize(p) else o + e)
BASE = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"}
def start(p, env, tl, **kw):
    return subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", "1"], env=BASE | {"ENOMOTO_MIP_CUTOFF": cutoff(p)} | env, text=True, errors="replace", cwd="/", **kw)
def mark(what): # 計測中の印 (push_checked.sh と build_checked.sh が見る)
    M = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
    M.write_text(f"pid {os.getpid()}\nwhat treecnt {what}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    def un():
        if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
    atexit.register(un); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
