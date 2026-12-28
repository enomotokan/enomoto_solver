"""python3 count_lazy.py 作業木 出力.jsonl 腕 スレッド 並走 並び 一覧|@P58 [並べ替えの置き場]: ENOMOTO_MIP_DSE_LAZY=t の数え。1T/4T 種 1・60 秒 (TL)。続きから回る。
腕 def は診断 (ENOMOTO_MIP_LPSCALE_LOG=2・ENOMOTO_MIP_NODELP_DIAG=1) を付けた既定、t は同じ診断を付けた DSE_LAZY=t。
polish = 双子の LP の後に本体で仕上げた回数と秒 (全行の重み作りを含む)、polish0 = そのうちピボットなし、exact = プロセス全体の全行の重み作りの回数と秒、twin = 双子の秒、lazy = DSE_LAZY の行。並走が 1 より大きいと秒は目安。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]); OUT = Path(sys.argv[2]); ARM, TH, PAR, Q, L = sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6], sys.argv[7]; TL = int(os.environ.get("TL", "60"))
sys.path[:0] = [str(WT / "scripts"), str(MAIN / "analysis/implint_tu_20261110")]
import run_miplib_benchmark as rb  # noqa: E402
from probs_all import P58  # noqa: E402
P = P58 if L == "@P58" else Path(L).read_text().split()
def one(p):
    env = {a: v for a, v in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LPSCALE_LOG="2", ENOMOTO_MIP_NODELP_DIAG="1")
    if ARM == "t": env["ENOMOTO_MIP_DSE_LAZY"] = "t"
    f = Path(rb.fetch(p, MAIN / ".miplib_cache")) if Q == "x1" else Path(sys.argv[8]) / f"{p}__{Q}.mps"
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(TL), "--threads", TH], env=env, capture_output=True, text=True, timeout=TL * 2 + 200, cwd="/")
        res = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "rc": r.returncode}); z = r.stderr
    except Exception as e: res, z = {"status": f"error {type(e).__name__}"}, ""
    a = re.findall(r"^LPSCALE: twin Optimal (\d+) iters ([\d.]+)s; unscaled polish (\S+) (\d+) iters ([\d.]+)s", z, re.M)
    d = {"p": p, "q": Q, "arm": ARM, "th": int(TH), **{x: res.get(x) for x in ("status", "rc", "nodes", "objective", "bound", "time", "first_solution_time")},
         "twins": len(re.findall(r"^LPSCALE: scaled twin", z, re.M)), "polish": [len(a), round(sum(float(x[4]) for x in a), 2)], "polish0": sum(x[3] in ("0", "1") for x in a), "twin": round(sum(float(x[1]) for x in a), 2),
         "exact": [float(x) for x in (re.findall(r"^MIP: dse-exact n (\d+) secs ([\d.]+)", z, re.M) or [()])[-1]], "lazy": re.findall(r"^DSE_LAZY: (.*)", z, re.M), "inc": re.findall(r"^MIP: new incumbent (\S+) at node (\d+)", z, re.M)[:20]}
    with open(OUT, "a") as g: g.write(json.dumps(d) + "\n")
done = {(r["p"], r["q"], r["arm"], r["th"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, [p for p in P if (p, Q, ARM, int(TH)) not in done]))
