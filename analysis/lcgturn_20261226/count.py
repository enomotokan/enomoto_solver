"""LCGBANK の番ごとの数え (解き方は変えない)。既定の 1T をログつきで解き、番 (秒は手間の時計)・使った秒・当たり・閉じた分を 1 本 1 行で残す。
python3 count.py 作業木 秒 並列 種の列 (例 1,2,3) 出力 問題... (「P58」で 58 問)"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts")); import run_miplib_benchmark as rb
WT, TL, NP, SEEDS, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4].split(","), Path(sys.argv[5]); PS = []
for p in sys.argv[6:]: PS += [l.split()[0] for l in open(R / "analysis/lightprobe_20261226/p58.txt") if l.strip()] if p == "P58" else [p]
EXTRA = {k: v for k, v in os.environ.items() if k.startswith("ENOMOTO_")}; done = {(d["p"], d["seed"]) for d in map(json.loads, open(OUT))} if OUT.exists() else set()
Q = re.compile(r"LCGBANK: q ([\d.]+) \(f ([\d.]+) .*?-> LCG for ([\d.]+)s \(bank ([\d.]+)s\), hit (\w+);.*LCG ([\d.]+)s of ([\d.]+)s"); E = re.compile(r"LCGBANK eff: share ([\d.]+) LCG progress (\S+) \(a (\S+) b (\S+)\) in ([\d.]+)s, tree (\S+) in ([\d.]+)s, open (\S+), retry L (\d+)")
def one(a):
    s, p = a; f = str(rb.fetch(p, R / ".miplib_cache")); env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(EXTRA, OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1"); t = time.time()
    r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", TL, "--threads", "1"], env=env, cwd=WT, capture_output=True, text=True, errors="replace"); T = []; cl = None; tree0 = None; last_e = None
    for l in r.stderr.splitlines():
        m = Q.search(l)
        if m: q, ff, u, b, hit, S, el = m.groups(); T.append(dict(at=float(el), used=float(u), bank=float(b), hit=hit == "true", S=float(S), q=float(q), f=float(ff))); cl = None; continue
        m = E.search(l)
        if m and T and "share" not in T[-1]: g = m.groups(); T[-1].update(share=float(g[0]), pl=float(g[1]), pa=float(g[2]), pt=float(g[5]), tt=float(g[6]), open=float(g[7]), le=int(g[8]))
        elif l.startswith("MIP: LCG: Closed"): cl = [len(T), l[10:130]]
        elif l.startswith("TRSTAT: tree start"): tree0 = float(l.split("solve ")[1].split()[0]) if tree0 is None else tree0
    q = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "落ちた"}); ld = "LCG: Closed" in r.stderr
    d = dict(p=p, seed=s, wall=round(time.time() - t, 1), status=q["status"], obj=q.get("objective"), nodes=q.get("nodes"), secs=q.get("time"), tree0=tree0, lcg_closed=cl or ld, turns=T); open(OUT, "a").write(json.dumps(d) + "\n"); return p, s, d["status"], d["wall"], len(T), bool(ld)
with ThreadPoolExecutor(NP) as ex:
    for x in ex.map(one, [(s, p) for s in SEEDS for p in PS if (p, s) not in done]): print(*x, flush=True)
