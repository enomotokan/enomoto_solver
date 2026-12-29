# DUALSTACK の腕 (gia = `=1`、giam = 同じ頂点の LP の引き継ぎ、giab = LP の途中の打ち切り、giamb = 両方) の根だけの数え (1T・種 1・ノード 1 まで・上限 300 秒)
# 使い方: python3 dsarm.py 作業木 [--only=p,…] [--arms=gia,giam,…] [--mins=110] [--par=3] [--mark] / python3 dsarm.py sum [-v]  (続きから回る。--only がなければ、dscount.jsonl で段が動いた問題の全部)
import gzip, json, os, re, subprocess, sys, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent; M = D.parent.parent; O = D / "dsarm.jsonl"; LD = D / "logs_dsarm"
U = re.compile(r"MIP: DUALSTACK: LP (\S+) .*cutoff (\S+), free integer columns (\d+), work (\S+)s.*?aimed: (\d+) LPs (\d+) iters, fixed (\d+), (\S+)s.*newly fixed (\d+) -> (\d+) \((\S+)s\)")
def opt(k, d): return next((a.split("=", 1)[1] for a in sys.argv if a.startswith(f"--{k}=")), d)
# used の 1 段: [LP, 打ち切り値, 空き, w, LP の本数, 反復, a の固定, a の秒 (手間), 前, 後, 段の壁時計]
if sys.argv[1] == "sum":
    R = defaultdict(dict)
    for l in open(O): r = json.loads(l); R[r["p"]][r["arm"]] = r
    arms = sorted({a for v in R.values() for a in v}, key=len); ref = "gia"
    for a in arms:
        if a == ref: continue
        P = [p for p, v in R.items() if ref in v and a in v and v[ref]["used"]]
        s = lambda p, x, k: sum(u[k] for u in R[p][x]["used"]); f = lambda p, x: sum(u[9] - u[8] for u in R[p][x]["used"])
        print(f"{a}: {len(P)} 問、a の手間の秒 {sum(s(p, ref, 7) for p in P):.1f} -> {sum(s(p, a, 7) for p in P):.1f}、段の壁 {sum(s(p, ref, 10) for p in P):.1f} -> {sum(s(p, a, 10) for p in P):.1f}、足した固定 {sum(f(p, ref) for p in P)} -> {sum(f(p, a) for p in P)}、足し前が減った {sum(f(p, a) < f(p, ref) for p in P)} 問・増えた {sum(f(p, a) > f(p, ref) for p in P)} 問")
        if "-v" in sys.argv:
            for p in sorted(P, key=lambda p: s(p, a, 7) - s(p, ref, 7)):
                if f(p, a) != f(p, ref) or abs(s(p, a, 7) - s(p, ref, 7)) > .3: print(f"  {p[:28]:28} 秒 {s(p, ref, 7):7.2f} -> {s(p, a, 7):7.2f}  固定 {f(p, ref):6} -> {f(p, a):6}  LP {s(p, ref, 4)} -> {s(p, a, 4)}  段 {len(R[p][ref]['used'])} -> {len(R[p][a]['used'])}  最後の固定 {R[p][ref]['used'][-1][9]} -> {R[p][a]['used'][-1][9] if R[p][a]['used'] else '-'}")
    sys.exit()
W = Path(sys.argv[1]).resolve(); SRC = (W / "SRC").read_text().strip(); T0 = time.time(); mins = float(opt("mins", 110)); LD.mkdir(exist_ok=True)
N = opt("only", "").split(",") if opt("only", "") else [r["p"] for r in map(json.loads, open(D / "dscount.jsonl")) if r["used"]]
done = {(r["p"], r["arm"]) for r in map(json.loads, open(O))} if O.exists() else set()
def go(pa):
    p, a = pa
    if pa in done or time.time() - T0 > mins * 60: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_COEF_TIGHTEN_EXACT="2", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_DUALSTACK=a)
    x = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(M / f".miplib_cache/{p}.mps"), "300", "1", "1e-4"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    keep = [l for l in x.stderr.splitlines() if re.search(r"DUALSTACK|ROOTRESTART2|restart|TRSTAT|solve_mip ends", l)]
    with gzip.open(LD / f"{p}_{a}.log.gz", "wt") as f: f.write(x.stdout + "\n" + "\n".join(keep))
    L = [l[l.index("{"):] for l in x.stdout.splitlines() if l.startswith(("RES {", "{"))]; r = json.loads(L[-1]) if L else dict(status="crash", rc=x.returncode)
    u = [[float(g[0]), float(g[1]), int(g[2]), float(g[3]), int(g[4]), int(g[5]), int(g[6]), float(g[7]), int(g[8]), int(g[9]), float(g[10])] for g in U.findall(x.stderr)]
    r = dict(p=p, arm=a, status=r["status"], obj=r.get("objective"), bound=r.get("bound"), time=r.get("time"), used=u, src=SRC, at=time.strftime("%m-%d %H:%M"))
    open(O, "a").write(json.dumps(r) + "\n"); print(p, a, r["status"], round(r["time"] or -1, 1), [(z[4], z[6], z[7]) for z in u][:6], flush=True)
mk = M / ".git/measuring"
if "--mark" in sys.argv: mk.write_text(f"pid {os.getpid()}\nwhat dsarm\n")
try:
    with ThreadPoolExecutor(int(opt("par", 3))) as ex: list(ex.map(go, [(p, a) for p in N for a in opt("arms", "gia,giam,giab,giamb").split(",")]))
finally:
    if "--mark" in sys.argv: mk.unlink(missing_ok=True)
