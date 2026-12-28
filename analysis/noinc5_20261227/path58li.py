"""python3 path58li.py 作業木 並べ替えの置き場 出力.jsonl: P58 × (元・q1・q2) を既定と li で 1T 種 1・60 秒・4 本同時に回し、道筋が同じかを見る (秒は比べない)。続きから回る。
解けた問題は状態・ノード数・値・下界、時間切れは最初の解までの記録だけを並べる。noinc = 暫定解がない間に終わった潜りの数。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]); PD = Path(sys.argv[2]); OUT = Path(sys.argv[3]); PD.mkdir(exist_ok=True)
sys.path[:0] = [str(WT / "scripts"), str(MAIN / "analysis/implint_tu_20261110")]
import run_miplib_benchmark as rb  # noqa: E402
from probs_all import P58  # noqa: E402
def mps(p, q):
    a = rb.fetch(p, MAIN / ".miplib_cache")
    if q == "x1": return a
    b = PD / f"{p}__{q}.mps"
    if not b.exists(): subprocess.run([sys.executable, "-I", str(MAIN / "analysis/frac_20261226/permute_mps.py"), str(a), str(b), q[1:]], check=True)
    return b
def one(k):
    p, q, arm = k
    env = {a: v for a, v in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
    if arm == "li": env["ENOMOTO_MIP_PLUNGEDEEP"] = "li"
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(files[p, q]), "--time-limit", "60", "--threads", "1"], env=env, capture_output=True, text=True, timeout=300, cwd="/")
        res = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash"}); z = r.stderr
    except Exception as e: res, z = {"status": f"error {type(e).__name__}"}, ""
    a = re.findall(r"PLUNGEDEEP arms.*", z); m = re.findall(r"PLUNGEDEEP: mode (\S+), dives (\d+), ended by nodes (\d+) depth (\d+)", z)
    d = {"p": p, "q": q, "arm": arm, **{x: res.get(x) for x in ("status", "nodes", "objective", "bound", "time", "first_solution_time")}, "dives": m[-1] if m else None,
         "noinc": sum(int(x) for x in re.findall(r"noinc (\d+)", a[-1])) if a else None, "inc": re.findall(r"^MIP: new incumbent (\S+) at node (\d+)", z, re.M)[:20]}
    with open(OUT, "a") as f: f.write(json.dumps(d) + "\n")
done = {(r["p"], r["q"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
files = {(p, q): mps(p, q) for p in P58 for q in ("x1", "q1", "q2")}
with ThreadPoolExecutor(4) as ex: list(ex.map(one, [(p, q, a) for q in ("x1", "q1", "q2") for p in P58 for a in ("def", "li") if (p, q, a) not in done]))
R = {(r["p"], r["q"], r["arm"]): r for r in map(json.loads, open(OUT))}; k = lambda r: [r[x] for x in ("status", "nodes", "objective", "bound")] + [r["inc"]]; same = tl = 0
for p in P58:
    for q in ("x1", "q1", "q2"):
        a, b = R[p, q, "def"], R[p, q, "li"]
        if k(a) == k(b): same += 1
        elif a["status"] == b["status"] == "time_limit" and all(x == y for x, y in zip(a["inc"], b["inc"])): tl += 1
        else: print("違い", p, q, k(a)[:4], a["noinc"], k(b)[:4], b["noinc"])
        if a["noinc"] or b["noinc"]: print("暫定解なしの潜り", p, q, a["noinc"], b["noinc"], a["dives"], b["dives"])
print("同じ", same, "両方時間切れで解の並びが同じ", tl)
