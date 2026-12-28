"""python3 count58t4.py 作業木 並べ替えの置き場 出力.jsonl: P58 × (元・q1・q2) を NESTHS=nrpek + li、4T 種 1・60 秒で直列に回し、li が働く組 (解が 1 つもないまま木が始まった組) を数える。
働いた組だけ nrpek だけの腕も回す。1 走 2 時間以内で区切り、続きから回る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
MAIN = Path("/home/user/enomoto_solver"); WT = Path(sys.argv[1]); PD = Path(sys.argv[2]); OUT = Path(sys.argv[3]); PD.mkdir(exist_ok=True)
sys.path[:0] = [str(WT / "scripts"), str(MAIN / "analysis/implint_tu_20261110")]
import run_miplib_benchmark as rb  # noqa: E402
from probs_all import P58  # noqa: E402
def mps(p, q):
    a = rb.fetch(p, MAIN / ".miplib_cache")
    if q == "x1": return a
    b = PD / f"{p}__{q}.mps"
    if not b.exists(): subprocess.run([sys.executable, "-I", str(MAIN / "analysis/frac_20261226/permute_mps.py"), str(a), str(b), q[1:]], check=True)
    return b
def noinc(z):
    """解が 1 つもないまま木が始まったか。始まったなら最初の解のノード番号 (解がなければ -1)、始まっていなければ None。
    PLUNGEDEEP の終わりの行の noinc は木の再スタートで数え直しになる (4T の csched007) ので使わない"""
    t = re.search(r"^TRSTAT: tree start .* ub inf", z, re.M); i = re.search(r"^MIP: new incumbent \S+ at node (\d+)", z, re.M)
    if t is None or (i and i.start() < t.start()): return None
    return int(i[1]) if i else -1
def one(k):
    p, q, arm = k
    env = {a: v for a, v in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_NESTHS="nrpek")
    if q != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
    if arm == "li": env["ENOMOTO_MIP_PLUNGEDEEP"] = "li"
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(files[p, q]), "--time-limit", "60", "--threads", "4"], env=env, capture_output=True, text=True, timeout=300, cwd="/")
        res = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash"}); z = r.stderr
    except Exception as e: res, z = {"status": f"error {type(e).__name__}"}, ""
    m = re.findall(r"PLUNGEDEEP: mode (\S+), dives (\d+), ended by nodes (\d+) depth (\d+)", z)
    d = {"p": p, "q": q, "arm": arm, **{x: res.get(x) for x in ("status", "nodes", "objective", "bound", "time", "first_solution_time")}, "dives": m[-1] if m else None,
         "noinc": noinc(z), "inc": re.findall(r"^MIP: new incumbent (\S+) at node (\d+)", z, re.M)[:20]}
    with open(OUT, "a") as f: f.write(json.dumps(d) + "\n")
done = {(r["p"], r["q"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
files = {(p, q): mps(p, q) for p in P58 for q in ("x1", "q1", "q2")}
t0 = time.time()
def go(ks):
    for k in ks:
        if k in done: continue
        if time.time() - t0 > 6900: sys.exit("区切り")
        one(k)
A = [(p, q) for q in ("x1", "q1", "q2") for p in P58]
go([(p, q, "li") for p, q in A])  # まず li の腕だけで、解なしで木が始まった組を拾う
W = [(r["p"], r["q"]) for r in map(json.loads, open(OUT)) if r["arm"] == "li" and r["noinc"] is not None]
go([(p, q, "def") for p, q in W])  # 働いた組だけ li なしも回す
R = {(r["p"], r["q"], r["arm"]): r for r in map(json.loads, open(OUT))}
print("li の腕", len(A), "組、解なしで木が始まった組", len(W), "、状態", {s: sum(R[p, q, "li"]["status"] == s for p, q in A) for s in {R[p, q, "li"]["status"] for p, q in A}})
for p, q in W:
    for a in ("def", "li"): r = R[p, q, a]; print(p, q, a, r["status"], r["objective"], r["bound"], r["nodes"], round(r["time"] or 0, 1), "noinc", r["noinc"], r["dives"])
