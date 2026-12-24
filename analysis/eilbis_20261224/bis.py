# eil33-2 の根の上界の下がり (v031 870 -> 先端 818) の境目を、0.3.0 (81a4496e24) から先端 d9a35ed7f6 の first-parent で二分探索する。
# 使い方 (リポジトリの根から、計測中でないとき。1 手で build 1 回と 30 秒の解きを seeds の数だけ):
#   python3 analysis/eilbis_20261224/bis.py <コミット> [種 ...]   -> 1 版を測って res.jsonl に足す
# 作業木 ../es_bis を detach で使い回す。根の上界・カット選び方の試しの向き・CUTMIX の辺の数・根の LP をログから取る。
import json, os, re, subprocess, sys, gzip, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "analysis/eilbis_20261224"; W = ROOT.parent / "es_bis"
OUT = D / "res.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
c = subprocess.check_output(["git", "rev-parse", sys.argv[1] + "^{commit}"], cwd=ROOT, text=True).strip()
seeds = [int(s) for s in sys.argv[2:]] or [1]
EXT = subprocess.check_output([sys.executable, "-c", "import sysconfig; print(sysconfig.get_config_var('EXT_SUFFIX'))"], text=True).strip()
if not W.exists():
    subprocess.check_call(["git", "worktree", "add", "-q", "--detach", str(W), c], cwd=ROOT)
subprocess.check_call(["git", "-C", str(W), "checkout", "-q", "--detach", c])
t0 = time.time()
b = subprocess.run(["cargo", "build", "--release"], cwd=W, capture_output=True, text=True)
if b.returncode:
    print(b.stderr[-2000:]); sys.exit(1)
so = W / "python/enomoto_solver" / f"_core{EXT}"
so.write_bytes((W / "target/release/lib_core.so").read_bytes())
tb = time.time() - t0
prob = "eil33-2"
MPS = str(ROOT / ".miplib_cache/eil33-2.mps")
for s in seeds:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1")
    XENV = json.loads(os.environ.get("BIS_ENV", "{}")); env.update(XENV)
    p = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", MPS, "--time-limit", "30", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/", timeout=200)
    log = p.stderr
    with gzip.open(LOGS / f"{c[:10]}_s{s}{os.environ.get('BIS_TAG', '')}.log.gz", "wt") as f:
        f.write(log)
    def g(rx, k=1, cast=str):
        m = re.search(rx, log); return cast(m.group(k)) if m else None
    row = {"commit": c[:10], "seed": s, "env": XENV, "build_s": round(tb),
           "root_lp": g(r"MIP: root LP ([0-9.e+-]+) \(", cast=float),
           "cutloop": g(r"cut loop done: .*obj [0-9.e+-]+ -> ([0-9.e+-]+)", cast=float),
           "probe": g(r"cut selection probe \(\d+ rounds\): .*-> (\w+)"),
           "probe_line": g(r"cut selection probe \(\d+ rounds\): (.*)"),
           "edges": [int(x) for x in re.findall(r"CUTMIX clique edges total (\d+) rows", log)],
           "edge_rows": [int(x) for x in re.findall(r"CUTMIX clique edges total \d+ rows (\d+)", log)],
           "clqext_nnz": g(r"clique extension: \d+ rows extended, (\d+) nonzeros", cast=int),
           "restart": len(re.findall(r"MIP: restart \d+ \(", log)),
           "result": p.stdout.strip().splitlines()[-1] if p.stdout.strip() else None}
    print(json.dumps(row, ensure_ascii=False))
    with open(OUT, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
