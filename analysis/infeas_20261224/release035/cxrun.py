"""cxgen.py の問題を 4T で解いて、誤答・異常終了を数える: cxrun.py 置き場 出力 秒 種,種 並列 版... (ONLY=名前)"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor as T
from pathlib import Path
S = "/tmp/claude-0/s/879952414304/scratchpad"; D = Path(sys.argv[1]).resolve(); out, tl, sd, np_ = sys.argv[2:6]; VS = sys.argv[6:]; Z = json.load(open(D / "true.json"))
ps = os.environ["ONLY"].split() if os.environ.get("ONLY") else sorted(Z); done = {tuple(r["key"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
def one(k):
    n, s, v = k; e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{v}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1")
    p = subprocess.run([sys.executable, "/home/user/es_mg/scripts/run_miplib_benchmark.py", "--worker-ours", str(D / f"{n}.mps"), "--time-limit", tl, "--threads", "4"], env=e, cwd="/", capture_output=True, text=True, errors="replace")
    o = [l for l in p.stdout.splitlines() if l.startswith("{")]; r = json.loads(o[-1]) if o else {"status": "crash", "err": p.stderr[-400:]}; z = Z[n][0]; t = 1e-6 * max(1, abs(z)); ob, bd = r.get("objective"), r.get("bound")
    bad = (r["status"] == "optimal" and abs(ob - z) > t) or r["status"] == "infeasible" or (ob is not None and ob < z - t) or (bd is not None and bd > z + t)
    return dict(key=k, status=r["status"], obj=ob, bound=bd, true=z, time=r.get("time"), bad=bool(bad), rc=p.returncode, leak="helper fixes discarded" in p.stderr, err=r.get("err"))
with T(int(np_)) as ex:
    for r in ex.map(one, [(n, s, v) for n in ps for s in map(int, sd.split(",")) for v in VS if (n, s, v) not in done]): open(out, "a").write(json.dumps(r) + "\n")
R = [json.loads(l) for l in open(out)]
for v in VS:
    q = [r for r in R if r["key"][2] == v]; w = [r for r in q if r["bad"]]; c = [r for r in q if r["status"] == "crash"]
    print(v, "走", len(q), "正しい最適", sum(r["status"] == "optimal" and not r["bad"] for r in q), "誤答", len(w), sorted({r["key"][0] for r in w}), "異常終了", len(c), sorted({r["key"][0] for r in c}), "時間切れ", sum("time" in r["status"] for r in q), "箱を捨てた", sum(r["leak"] for r in q), "ほか", sorted({r["status"] for r in q} - {"optimal", "crash", "time_limit"}))
