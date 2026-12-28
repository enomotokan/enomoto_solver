"""根のカットの選び方の比べ (CUTSEL_PROBE) だけを回して、1 周目の同点がどれだけあるかを数える: python3 tiecount.py run 組(p58|r240) 並び... / sum
比べの後で終わる診断 (ENOMOTO_MIP_DEBUG_CUTSEL_PROBE=x) を使う。秒は見ないので 4 並列。1T・種 1・上限 60 秒。並びは REORDER=0 で効かせる。"""
import collections, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path("/home/user/es_cut"); OUT = D / "tie.jsonl"; PERM = Path("/home/user/perm_mps")
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if sys.argv[1] == "sum":
    for g in ("p58", "r240"):
        for k in sorted({r["k"] for r in R if r["g"] == g}):
            r = [x for x in R if x["g"] == g and x["k"] == k]; c = collections.Counter(x["how"] if x["m"] else "比べなし" for x in r)
            t = [x for x in r if x["m"] and x["tie"] and max(x["gd"], x["gp"]) > 1e-6]; print(g, k, len(r), dict(c), "伸びのある同点", len(t), [(x["p"], x["m"], x["pick"], x["how"]) for x in t])
    sys.exit()
sys.path.insert(0, str(ROOT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
g = sys.argv[2]; P = json.load(open(ROOT / "analysis/ticksec_20261225/p58.json")) if g == "p58" else sum(json.load(open(ROOT / "analysis/rel240g_20261228/shards.json")), [])
P = [x if isinstance(x, str) else x[0] for x in P]; done = {(r["g"], r["p"], r["k"]) for r in R}
def one(a):
    k, p = a
    if (g, p, k) in done: return
    try: s = Path(rb.fetch(p, ROOT / ".miplib_cache"))
    except Exception as e: print("取れない", p, e); return  # noqa: BLE001
    if k:
        q = PERM / f"tc_{p}__q{k}.mps"; subprocess.run([sys.executable, "-I", str(ROOT / "analysis/frac_20261226/permute_mps.py"), str(s), str(q), str(k)], check=True); s = q
    e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DEBUG_CUTSEL_PROBE="x", ENOMOTO_MIP_CUTSEL_PROBE_TIE_LOG="1")
    try: x = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(s), "--time-limit", "60", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True, timeout=200).stderr
    except subprocess.TimeoutExpired: x = ""
    if k: s.unlink()
    m = re.search(r"CUTSEL_TIE: tie (\w+) rounds (\d+) gain (\S+) / (\S+) cuts .*?-> (\w+)", x); h = re.search(r"compared at \d+ rounds \((.*?)\)", x)
    r = dict(g=g, p=p, k=k, m=int(m[2]) if m else 0, tie=bool(m) and m[1] == "true", gd=float(m[3]) if m else None, gp=float(m[4]) if m else None, pick=m[5] if m else None, how=h[1] if h else None)
    with open(OUT, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(4) as ex: list(ex.map(one, [(int(k), p) for k in sys.argv[3:] for p in P]))
print("end")
