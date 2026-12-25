"""LP 単独で効く前処理の値の計測: python3 lp_pre.py <作業木> → res_lp_netlib.jsonl・res_lp_big.jsonl
腕: def (印なし)、all = b3,b4,b9 (LP に効くのは pstk・dstk だけ)、lrow0・lrow1 (LARGE_PRESOLVE_MIN_ROWS: いつも使わない・いつも使う)。
1T の双対単体法、直列。Netlib 93 問は 1 プロセスで 5 回ずつの最小を腕の順を変えて 4 組、大きい LP (Kennington 16 + Mittelmann 7) は 1 問 1 プロセスで 2 回ずつ (600 秒)。
計測中の印 .git/measuring を置く。問題は scripts/setup_netlib_data.py・paper_bench/prepare_data.py で取る。続きから回る。"""
import atexit, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path(sys.argv[1])
MARK = M / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat noconst lp_pre\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
A = {"def": "", "all": "b3,b4,b9", "lrow0": "lrow0", "lrow1": "lrow1"}
HEAD = "import sys,time,json\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1]+'/scripts')\nfrom run_mittelmann_benchmark import _read_our_model_compat as rd\nfrom enomoto_solver import benchmark_highs as bh\n"
NET = HEAD + """for p in sorted(Path(sys.argv[2]).glob('*.mps')):
    b=9e9; o={}
    try:
        for _ in range(5):
            m=rd(bh,p)[0]; t=time.perf_counter(); o=m.solve(lp_solver='simplex',threads=1); b=min(b,time.perf_counter()-t)
            if b>5: break
    except Exception as e: o={'status':'err '+str(e)[:80]}
    print(json.dumps([p.stem,b,o['status'],o.get('objective')]),flush=True)"""
BIG = HEAD + "m=rd(bh,Path(sys.argv[2]))[0]; t=time.perf_counter(); o=m.solve(lp_solver='simplex',threads=1); print(json.dumps({'t':time.perf_counter()-t,'status':o['status'],'obj':o.get('objective')}))"
def env(a):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS="1", PYTHONPATH=str(W / "python"))
    if A[a]: e["ENOMOTO_MIP_NOCONST"] = A[a]
    return e
def load(f): return [json.loads(l) for l in open(f)] if f.exists() else []
def put(f, r):
    with open(f, "a") as h: h.write(json.dumps(r) + "\n")
ks = list(A); F = D / "res_lp_netlib.jsonl"; done = {(r["a"], r["i"]) for r in load(F)}
for i in range(4):
    for a in ks[i:] + ks[:i]:
        if (a, i) in done: continue
        q = subprocess.run([sys.executable, "-c", NET, str(W), str(M / ".netlib_cache/mps")], env=env(a), capture_output=True, text=True, cwd="/")
        r = {"a": a, "i": i, "rows": [json.loads(l) for l in q.stdout.splitlines() if l.startswith("[")], "rc": q.returncode}; put(F, r)
        print(a, i, len(r["rows"]), "rc", q.returncode, "計 %.2f" % sum(x[1] for x in r["rows"]), flush=True)
F = D / "res_lp_big.jsonl"; done = {(r["p"], r["a"], r["i"]) for r in load(F)}
P = sorted((M / ".kennington_cache/mps").glob("*.mps")) + sorted((M / ".mittelmann_cache/mps").glob("*.mps"))
for i in range(2):
    for k, p in enumerate(P):
        o = ks[k % 4:] + ks[:k % 4]
        for a in (o if i == 0 else o[::-1]):
            if (p.stem, a, i) in done: continue
            e = env(a); e["ENOMOTO_PROF_PHASES_EXT"] = "1"
            try:
                q = subprocess.run([sys.executable, "-c", BIG, str(W), str(p)], env=e, capture_output=True, text=True, cwd="/", timeout=600)
                r = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"status": "crash", "err": q.stderr[-300:]}
                r["iters"] = [int(x) for x in re.findall(r"wall=[\d.]+ms iters=(\d+)", q.stderr)]
            except subprocess.TimeoutExpired: r = {"status": "timeout", "t": 600}
            put(F, {"p": p.stem, "a": a, "i": i, "at": time.strftime("%m-%d %H:%M:%S"), **r}); print(p.stem, a, i, r, flush=True)
print("lp done")
