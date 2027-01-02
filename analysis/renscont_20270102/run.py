"""解いてログを残す: python3 run.py 出力.jsonl ジョブ.json [--par=1] [--root]。ジョブ = [{p, q, th, seed, tl, arm, env}] の並び (この順に出す。既に出力にあるものは飛ばす)。
q は並べ替えの種 (0 = 元。q > 0 は ENOMOTO_MIP_REORDER=0 を付ける)。--root は最初の木の始まり (TRSTAT: tree start) で止める。相対ギャップ 1e-4。計測中の印を置く。"""
import atexit, gzip, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; C = W / ".miplib_cache"; LD = D / "logs"; LD.mkdir(exist_ok=True)
a = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = {x[2:].split("=")[0]: x.split("=")[-1] for x in sys.argv[1:] if x.startswith("--")}
OUT = D / a[0]; J = json.load(open(a[1])); PAR = int(opt.get("par", 1)); ROOT = "root" in opt; GOLD = W / ".git"
MK = GOLD / "measuring"; MK.write_text(f"pid {os.getpid()}\nwhat renscont {a[0]}\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
V = subprocess.run(["git", "-C", str(D), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
key = lambda j: (j["p"], j["q"], j["th"], j["seed"], j["tl"], j["arm"])
done = {key(json.loads(l)) for l in open(OUT)} if OUT.exists() else set(); lk = threading.Lock()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1")
def mps(p, q):
    if not q: return C / f"{p}.mps"
    o = C / f"{p}.q{q}.mps"
    with lk:
        if not o.exists():
            t = C / f"{p}.q{q}.part"; subprocess.run([sys.executable, "-I", str(W / "analysis/frac_20261226/permute_mps.py"), str(C / f"{p}.mps"), str(t), str(q)], check=True); t.rename(o)
    return o
def go(j):
    if key(j) in done: return
    env = base | dict(ENOMOTO_T_MIP_SEED=str(j["seed"])) | ({"ENOMOTO_MIP_REORDER": "0"} if j["q"] else {}) | j.get("env", {}); t0 = time.time(); r = {}; seen = False
    lf = LD / f"{OUT.stem}_{j['p']}_q{j['q']}_t{j['th']}_s{j['seed']}_{j['arm']}.log.gz"
    q = subprocess.Popen([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(mps(j["p"], j["q"])), str(j["tl"]), str(j["th"]), "1e-4"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    with gzip.open(lf, "wt") as g:
        for l in q.stdout:
            g.write(l)
            if l.startswith("{\"status"): r = json.loads(l)
            if ROOT and l.startswith("TRSTAT: tree start"): q.kill(); seen = True; break
    q.wait(); r = r or dict(status="tree" if seen else "crash", rc=q.returncode)
    with lk: open(OUT, "a").write(json.dumps({k: j[k] for k in ("p", "q", "th", "seed", "tl", "arm")} | dict(ver=V, wall=round(time.time() - t0, 1), log=lf.name, r=r)) + "\n"); print(key(j), r, flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(go, J))
