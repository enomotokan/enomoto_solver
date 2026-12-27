"""2 つ以上の作業木を交互に回し、道筋の印と段の秒を記録する。1T・60 秒・種 1。続きから回る。
使い方: python3 pair.py 出力.jsonl 回数 名=作業木[:札=値] 名=作業木 ... -- 問題 ...   (S_LIM 秒を過ぎたら問題の区切りで止まる)"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"
out, n = Path(sys.argv[1]), int(sys.argv[2]); k = sys.argv.index("--"); arms = [a.split("=", 1) for a in sys.argv[3:k]]; P = sys.argv[k + 1:]
done = {(r["arm"], r["problem"], r["rep"]) for r in map(json.loads, open(out))} if out.exists() else set(); t0 = time.time(); lim = float(os.environ.get("S_LIM", 1e9))
F = lambda pat, s: re.findall(pat, s)
def one(arm, spec, p, rep):
    wt, *ex = spec.split(":"); wt = Path(wt)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", **dict(e.split("=", 1) for e in ex))
    r = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(C / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=400)
    s = r.stderr; js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
    pr = F(r"PRELCG P: probing by the LCG engine: (.*?) \(([\d.]+)s, ticks ([\d.e+]+)\)", s)
    e = F(r"MIP:\s+([\d.]+)s nodes\s+(\d+) open.*?lp_iters (\d+)", s); lw = F(r"root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s\)", s)
    sig = [x.get("status"), x.get("nodes"), x.get("objective"), [(a, t) for a, _, t in pr], e[-1][2] if e else None, [w[1] for w in lw], len(F(r"MIP: cut round \d+: \d+ cuts \(of", s))]
    ref = F(r"symmetry: refinement ([\d.]+)s, work (\d+)", s); fo = F(r"MIP_FOLD: .*? in ([\d.]+)s", s)
    rec = dict(arm=arm, problem=p, rep=rep, time=x.get("time"), status=x.get("status"), sig=sig, probe=sum(float(b) for _, b, _ in pr), probe_t=sum(float(c) for _, _, c in pr) / 1e9, solve=float(e[-1][0]) if e else None, rootlp=sum(float(w[2]) for w in lw), sym=sum(float(a) for a, _ in ref), fold=sum(map(float, fo)))
    open(out, "a").write(json.dumps(rec) + "\n"); print(time.strftime("%H:%M:%S"), arm, p, rep, x.get("status"), x.get("nodes"), round(x.get("time") or 0, 2), rec["probe"], flush=True)
for p in P:
    if time.time() - t0 > lim: print("上限", p); break
    for rep in range(n):
        for a, spec in (arms if rep % 2 == 0 else arms[::-1]):
            if (a, p, rep) not in done: one(a, spec, p, rep)
else: print("all done")
