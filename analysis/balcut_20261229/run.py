"""BALCUT の計測: python3 run.py 出力.jsonl 並列数 秒 問題:スレッド:並び:腕 ...
並び s1〜s3 = 元の並びで種 1〜3、q1・q2 = 行と列の並べ替え (種 1、全部の腕で ENOMOTO_MIP_REORDER=0)。腕 base = 札を入れる前の版 (環境変数 BASE の木)、0 = 札なし、ほかは ENOMOTO_MIP_BALCUT の値。
`+x` を付けた腕 (例 1+x) は根のカットの終わりで止める (数え用)。`+c2011.95` を付けた腕は打ち切り値を渡す。並列数 2 以下 (か環境変数 MARK=1) なら計測中の印を置く。同じ組は飛ばす。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; C = R / ".miplib_cache"; O = Path(sys.argv[1]); PAR = int(sys.argv[2]); TL = sys.argv[3]
done = {tuple(json.loads(l)["key"]) for l in open(O)} if O.exists() else set()
def mps(p, q):
    if q[0] == "s": return C / f"{p}.mps"
    (C / "perm").mkdir(exist_ok=True); f = C / "perm" / f"{p}__{q}.mps"
    if not f.exists(): t = f.with_suffix(f".{os.getpid()}.{time.time_ns()}"); subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(C / f"{p}.mps"), str(t), q[1:]], check=True); t.rename(f)
    return f
def one(a):
    p, th, q, arm = a.split(":"); key = (p, int(th), q, arm, float(TL))
    if key in done: return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; v, *opt = arm.split("+"); W = Path(os.environ["BASE"]) if v == "base" else R
    e.update(PYTHONPATH=str(W / "python"), LD_LIBRARY_PATH="/usr/local/lib", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=q[1:] if q[0] == "s" else "1")
    if q[0] == "q": e["ENOMOTO_MIP_REORDER"] = "0"
    if v not in ("0", "base"): e["ENOMOTO_MIP_BALCUT"] = v
    if opt and opt[0][0] == "c": e["ENOMOTO_MIP_CUTOFF"] = opt.pop(0)[1:]
    if opt: e.update(ENOMOTO_MIP_FORMSTAGE="x", ENOMOTO_MIP_COMPSPLIT="0")
    f = mps(p, q); L = Path(os.environ.get("LOGDIR", "/tmp/balcut_logs")); L.mkdir(parents=True, exist_ok=True); g = L / f"{p}_{th}_{q}_{arm}.log"; t0 = time.time()
    with open(g, "w") as h: s = subprocess.run(["timeout", str(float(TL) * 1.2 + 120), sys.executable, str(R / "analysis/rel240g_20261228/worker.py"), "ours", str(f), TL, th, "1e-4"], env=e, stdout=subprocess.PIPE, stderr=h, text=True)
    T = open(g, errors="replace").read(); b = re.findall(r"MIP: BALCUT: (\d+) cuts \((\d+) sides; so far (\d+) columns probed, (\d+) cuts from tables, (\d+) after probing, probing (\w+)\), work (\S+) \(root LP (\S+)\), ([\d.]+)s", T)
    m = re.findall(r"FORMSTAGE (root cuts begin|root cuts end): restarts (\d+), obj (\S+), work (\S+), LP iters (\d+), cut rows (\d+) \(([\d.]+)s\)", T); r = json.loads(s.stdout.strip().splitlines()[-1]) if s.stdout.strip() else {"status": "crash", "rc": s.returncode, "err": T[-300:]}
    r = dict(key=key, **r, wall=round(time.time() - t0, 1), calls=len(b), cuts=sum(int(x[0]) for x in b), sides=int(b[0][1]) if b else 0, probed=int(b[-1][2]) if b else 0, tab=int(b[-1][3]) if b else 0, prb=int(b[-1][4]) if b else 0, open=b[-1][5] if b else None, bwork=sum(float(x[6]) for x in b), rootlp=float(b[0][7]) if b else None, bsec=round(sum(float(x[8]) for x in b), 3), form=[list(x) for x in m[:4]], stage=re.findall(r"FORMSTAGE stage balcut: (.*)", T)[:2])
    open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(key, r["status"], round(r.get("time", 0), 1), r.get("objective"), r.get("bound"), r.get("nodes"), "cuts", r["cuts"], "sec", r["bsec"], flush=True)
if PAR <= 2 or os.environ.get("MARK"):
    M = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=R, capture_output=True, text=True).stdout.strip()) / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat balcut run.py\n")
try:
    with ThreadPoolExecutor(PAR) as P: list(P.map(one, sys.argv[4:]))
finally:
    if PAR <= 2 or os.environ.get("MARK"): M.unlink(missing_ok=True)
