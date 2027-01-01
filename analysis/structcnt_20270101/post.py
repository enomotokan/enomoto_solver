"""B の後: 固定の上乗せが 5% 以上の組に対照 L を (ctl.jsonl)、下界が 5% 以上閉じた問題に当方の根の終わりの下界を (root.jsonl、1T・120 秒) 測る。python3 post.py <置く所> <並列>"""
import gzip, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
S = Path(sys.argv[1]); N = int(sys.argv[2]); D = Path(__file__).resolve().parent; W = D.parents[1]; sys.argv = ["tab.py", "-f", str(S / "bound.jsonl")]
import tab
R = tab.rows(); os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
have = lambda f, k: {tuple(json.loads(l)[x] for x in k) for l in open(S / f)} if (S / f).exists() else set()
def c(r):
    lp = R[(r["problem"], "LP")]; u = lp["ub"]
    try: q = subprocess.run([sys.executable, "-W", "ignore", str(D / "ctl.py"), str(S), r["problem"], r["st"], repr(lp["opt"]), "nan" if u is None else repr(u), "90", "30", "2"], capture_output=True, text=True, timeout=600); l = q.stdout.strip() or json.dumps(dict(problem=r["problem"], st=r["st"], err=q.stderr[-300:]))
    except subprocess.TimeoutExpired: l = json.dumps(dict(problem=r["problem"], st=r["st"], err="timeout"))
    open(S / "ctl.jsonl", "a").write(l + "\n")
def b(p):
    f = S / "w" / f"{p}.r.mps"; f.write_bytes(gzip.open(S / "mps" / f"{p}.mps.gz").read()); e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e["PYTHONPATH"] = str(W / "python")
    q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "120", "--threads", "1"], cwd=W, env=e, capture_output=True, text=True); f.unlink(); l = [x for x in q.stdout.splitlines() if x.startswith("{")]; r = json.loads(l[-1]) if l else dict(err=q.stderr[-200:])
    open(S / "root.jsonl", "a").write(json.dumps(dict(problem=p, **{k: v for k, v in r.items() if isinstance(v, (int, float, str, type(None)))})) + "\n")
hc = have("ctl.jsonl", ("problem", "st")); hb = have("root.jsonl", ("problem",))
with ThreadPoolExecutor(N) as ex:
    for r in R.values():
        if "L0" in r and max(x or 0 for x in r["e1"]) >= .05 and (r["problem"], r["st"]) not in hc: ex.submit(c, r)
    for p in sorted({r["problem"] for r in R.values() if "L0" in r and max(r["gain0"] or 0, r["gain1"] or 0) >= .05}):
        if (p,) not in hb: ex.submit(b, p)
