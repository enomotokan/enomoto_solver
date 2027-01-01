"""直しの検査: python3 ab.py <path|ir|sec> <出力.jsonl> <版,版> <問題の置き場> <lp:名|ipm:名|mip:名,…> [秒 300] [同時の数 3] [繰り返し 3]
- 版は /home/user/es_v/<版>/python。1 スレッド・種 1。lp = 解法の指定なし、ipm = lp_solver="ipm_crossover"。
- path: 状態・目的値 (全桁)・解の全桁のハッシュ・ノード・LP の反復が同じか。ir: cachegrind の命令数 (時計は slowclk で 1/60、入出力と import も含む)。
- sec: 1 本ずつ、版の順を 1 回ごとに入れ替えて交互に測り、問題ごとの中央値の比と幾何平均を出す。読み込みの秒も別に比べる。最大 RSS も残す。
続きから回る (版は .so の md5 で区別)。"""
import atexit, hashlib, json, math, os, re, statistics as S, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; KIND, OUT, ARMS, DIR, PR = sys.argv[1], Path(sys.argv[2]), sys.argv[3].split(","), Path(sys.argv[4]), sys.argv[5].split(",")
TL, P, N = [float(a) if k == 0 else int(a) for k, a in enumerate((sys.argv[6:] + ["300", "3", "3"][len(sys.argv[6:]):])[:3])]
V = Path("/home/user/es_v"); SO = V / "slowclk.so"
W = r'''
import sys, time, json, os, hashlib, struct, resource, enomoto_solver as e
k, f, tl = sys.argv[1:4]; t0 = time.perf_counter(); M = e.Model(); M.readModel(f); t1 = time.perf_counter()
s = M.solve(threads=1, time_limit=float(tl), log=False, seed=1, **({"lp_solver": "ipm_crossover"} if k == "ipm" else {})); t2 = time.perf_counter()
x = M._solution_x; print("RES " + json.dumps(dict(st=s.status, obj=repr(s.objective), x=hashlib.md5(struct.pack(f"{len(x)}d", *x)).hexdigest()[:12] if x is not None else None, nodes=s.nodes, bb=repr(s.best_bound), read=t1 - t0, t=t2 - t1, rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024))); os._exit(0) if os.environ.get("NOEXIT") is None else None
'''
if KIND == "ir": subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(SO), str(WT / "analysis/dynparam_20261223/sweep_lp/slowclk.c")], check=True)
MD = {a: hashlib.md5(next((V / a / "python/enomoto_solver").glob("_core*.so")).read_bytes() + (V / a / "python/enomoto_solver/model.py").read_bytes()).hexdigest()[:8] for a in ARMS}
rows = [json.loads(l) for l in open(OUT)] if OUT.exists() else []; done = {(r["md"], r["p"], r["kind"], r["i"]) for r in rows}; lock = threading.Lock()
E0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; E0.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0")
def run(j):
    p, a, i = j
    if (MD[a], p, KIND, i) in done: return
    k, n = p.split(":"); d = DIR / ("mip" if k == "mip" else "lp"); f = next(q for q in (d / f"{n}.mps", d / f"{n}.mps.gz") if q.exists()); env = dict(E0, PYTHONPATH=str(V / a / "python")); pre = []
    if KIND == "ir": env.update(LD_PRELOAD=str(SO), SLOWCLK="60", NOEXIT="1"); pre = ["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null"]
    q = subprocess.run([*pre, sys.executable, "-c", W, k, str(f), str(TL)], env=env, capture_output=True, text=True, cwd="/")
    r = next((json.loads(l[4:]) for l in q.stdout.splitlines() if l.startswith("RES ")), dict(st="落ちた", err=q.stderr[-300:])); m = re.search(r"I\s+refs:\s+([\d,]+)", q.stderr)
    r.update(kind=KIND, arm=a, md=MD[a], p=p, i=i, ir=int(m[1].replace(",", "")) if m else None)
    with lock:
        rows.append(r); open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
if KIND == "sec":
    MK = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
    MK.write_text(f"pid {os.getpid()}\nwhat memlp ab\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
    for i in range(N):
        for p in PR:
            for a in (ARMS if i % 2 == 0 else ARMS[::-1]): run((p, a, i))
else:
    with ThreadPoolExecutor(P) as ex: list(ex.map(run, [(p, a, 0) for p in PR for a in ARMS]))
g = {}
for r in rows:
    if r["kind"] == KIND: g.setdefault((r["md"], r["p"]), []).append(r)
L = {}; bad = 0
for p in PR:
    b, n = g[MD[ARMS[0]], p], g[MD[ARMS[1]], p]; key = lambda r: tuple(r.get(k) for k in ("st", "obj", "x", "nodes", "bb")); same = len({key(r) for r in b + n}) == 1; bad += not same; z = ""; c = "MIP" if p.startswith("mip") else "LP"
    if KIND == "ir" and b[0]["ir"] and n[0]["ir"]: q = n[0]["ir"] / b[0]["ir"]; L.setdefault(c + " 命令", []).append(q); z = f"命令 {b[0]['ir'] / 1e9:.2f}G 比 {q:.4f}"
    if KIND != "ir" and b[0].get("t") and n[0].get("t"):
        for k in ("t", "read", "rss"):
            u, v = S.median(r[k] for r in b), S.median(r[k] for r in n); L.setdefault(f"{c} {k}", []).append(v / u); z += f" {k} {u:.3f}→{v:.3f} ({v / u:.3f})"
    print(f"{p:28s} {'一致' if same else '**違う**'} {n[0]['st']} nodes {n[0].get('nodes')} {z}")
print("違い", bad, " ".join(f"{k} 幾何平均 {math.exp(sum(map(math.log, v)) / len(v)):.4f} 最大 {max(v):.4f} ({len(v)})" for k, v in L.items()))
