"""python3 run.py 札 スレッド 並べる数 秒 組か問題... [NAME=値 ...]: 1 問 1 走。logs/<札>_<問題>_t<スレッド>.log.gz と res.jsonl (続きから)。
並べる数を 2 以上にした走の時間は、走の中の割合だけに使う。元の問題の並べ替えは 組の後ろに @q1・@q2 (作業木 perm/)。"""
import concurrent.futures as cf, gzip, json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT = Path(os.environ.get("CC_WT", R)); P = json.loads((D / "problems.json").read_text())
tag, th, par, tl, *rest = sys.argv[1:]; L = D / "logs"; L.mkdir(exist_ok=True); OUT = D / "res.jsonl"
extra = dict(a.split("=", 1) for a in rest if "=" in a); names = [n for a in rest if "=" not in a for n in P.get(a, [a])]
done = {(r["tag"], r["p"], r["th"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1") | extra
lk = threading.Lock(); G = Path(subprocess.check_output(["git", "-C", str(R), "rev-parse", "--absolute-git-dir"], text=True).strip()) / "measuring"
G.write_text(f"pid {os.getpid()}\nwhat carrycount {tag}\n")
def one(n):
    if (tag, n, int(th)) in done: return
    f = L / f"{tag}_{n}_t{th}.log.gz"; t = time.time()
    p = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(R / ".miplib_cache" / f"{n}.mps"), tl, th, "1e-4"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    with gzip.open(f, "wt") as h: h.write(p.stderr)
    try: r = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError): r = {"status": f"rc {p.returncode}"}
    with lk, open(OUT, "a") as h: h.write(json.dumps(dict(tag=tag, p=n, th=int(th), tl=float(tl), par=int(par), wall=round(time.time() - t, 2), **r)) + "\n")
try:
    with cf.ThreadPoolExecutor(int(par)) as ex: list(ex.map(one, names))
finally: G.unlink(missing_ok=True)
print("済み", tag, th)
