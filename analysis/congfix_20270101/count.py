"""広さ: 256 問の前処理だけを回し (`ENOMOTO_MIP_DIAG_PREDUMP` で前処理の後に終わる)、CONGFIX の行を集める。
python3 count.py 版の python の場所 札 値(count|1) 並列 秒 [問題...] → count_<札>.jsonl"""
import json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; pkg, tag, val, par, tl = sys.argv[1:6]
P = sys.argv[6:] or sorted({json.loads(l)["problem"] for l in open(W / "analysis/structheur_20261218/class.jsonl")})
P.sort(key=lambda p: -(W / ".miplib_cache" / f"{p}.mps").stat().st_size)
R = re.compile(r"CONGFIX: (\w+) rows (\d+) fixed (\d+) tightened (\d+) congs (\d+) must (\d+) infeasible (\w+) work (\d+) \(([\d.]+)s\)")
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=pkg, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CONGFIX=val, ENOMOTO_MIP_DIAG_PREDUMP=tempfile.gettempdir() + f"/predump_{tag}_{p}")
    t = time.time()
    try:
        q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", tl, "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=float(tl) + 60); o, rc = q.stdout + q.stderr, q.returncode
    except subprocess.TimeoutExpired as e: o, rc = (e.stderr or b"").decode("utf-8", "replace"), "timeout"
    f = env["ENOMOTO_MIP_DIAG_PREDUMP"]; done = os.path.exists(f)
    if done: os.unlink(f)
    c = [[m[0]] + [int(v) for v in m[1:6]] + [m[6] == "true", int(m[7]), float(m[8])] for m in R.findall(o)]
    r = dict(problem=p, rc=rc, done=done, wall=round(time.time() - t, 1), calls=c, hnf=re.findall(r"HNFPRE: round \d+ (.*?)\(", o)[:2], pre=re.findall(r"^Presolve: .*", o, re.M)[:1])
    open(D / f"count_{tag}.jsonl", "a").write(json.dumps(r) + "\n"); return r
with ThreadPoolExecutor(int(par)) as ex: rs = list(ex.map(one, P))
print("終わり", len(rs), "前処理まで済み", sum(r["done"] for r in rs), "締まりあり", [(r["problem"], [sum(c[k] for c in r["calls"]) for k in (2, 3, 5)]) for r in rs if any(c[2] + c[3] + c[5] or c[6] for c in r["calls"])])
