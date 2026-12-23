"""前処理の秒の比べ (前後 2 つの .so を同じ台で交互に): python3 presolve_ab.py <出力 jsonl> <問題,...> <回数> <base の python> <new の python>
外側の前処理の終わりの WCDIAG の行 (スレッド CPU・手間) で止める (ENOMOTO_MIP_WORKCOUNT_DIAG=1、解き方は変えない)。1T・種 1。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]); PROBS = sys.argv[2].split(","); R = int(sys.argv[3]); PY = {"B": sys.argv[4], "N": sys.argv[5]}
sys.path.insert(0, str(D.parents[1] / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else D.parents[1] / ".miplib_cache"
RX = re.compile(r"^WCDIAG presolve: cpu ([0-9.]+) ticks ([0-9.]+) .*\| (.*)")
for p in PROBS:
    mps = rb.fetch(p, CACHE)
    for r in range(R):
        for arm in ("B", "N") if r % 2 == 0 else ("N", "B"):
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_WORKCOUNT_DIAG="1", PYTHONPATH=PY[arm])
            pr = subprocess.Popen([sys.executable, str(D.parents[1] / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
            res = None
            for l in pr.stderr:
                m = RX.match(l)
                if m: res = dict(cpu=float(m.group(1)), ticks=float(m.group(2)), parts=m.group(3).strip()); pr.kill(); break
            pr.wait()
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "rep": r, "arm": arm, **(res or {})}) + "\n")
            print(p, r, arm, res and res["cpu"], res and res["ticks"], flush=True)
