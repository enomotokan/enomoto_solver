"""b2 の 3 個 (crow1・kfrac・kmax) で道筋が変わる P58 の問題を出す: python3 path3.py <種,...> → res_path3.jsonl (続きから回る)
1T は決定的なので、道筋だけを比べる (4 本並列。秒は使わない)。1 段目は 300 秒までで、どちらも最適ならノード数・目的値・下界を比べる。
時間切れがあれば、2 段目で両腕を同じノード数 (短い方の 8 割) で止めて、解と下界を比べる。4T は決定的でないので、ここでは比べられない。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; OUT = D / "res_path3.jsonl"
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_b5_p58.json")))); assert len(P) == 58
M = {p: str(rb.fetch(p, W / ".miplib_cache")) for p in P}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": "1"}
def run(p, s, a, nl=None):
    env = env0 | {"ENOMOTO_T_MIP_SEED": str(s)} | ({"ENOMOTO_MIP_NOCONST": "crow1,kfrac,kmax"} if a == "b2" else {}) | ({"ENOMOTO_MIP_NODE_LIMIT": str(nl)} if nl else {})
    q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", M[p], "--time-limit", "600" if nl else "300", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    try: r = json.loads(q.stdout.strip().splitlines()[-1])
    except Exception: return {"status": "crash", "nodes": 0, "objective": None, "bound": None, "err": q.stderr[-300:]}
    return {k: r[k] for k in ("status", "nodes", "time", "objective", "bound")}
key = lambda r: [r["status"], r["nodes"], r["objective"], r["bound"]]
def job(k):
    p, s = k; a, b = run(p, s, "def"), run(p, s, "b2"); o = {"p": p, "s": s, "def": a, "b2": b}
    if "time_limit" in (a["status"], b["status"]):
        nl = int(0.8 * min(a["nodes"], b["nodes"])); o["nl"] = nl
        if nl < 1: o["same"] = None
        else:
            a, b = run(p, s, "def", nl), run(p, s, "b2", nl); o |= {"def2": a, "b22": b}
            o["same"] = None if "time_limit" in (a["status"], b["status"]) else key(a) == key(b)
    else: o["same"] = key(a) == key(b)
    with open(OUT, "a") as f: f.write(json.dumps(o) + "\n")
    print(p, s, {True: "同じ", False: "違う", None: "分からない"}[o["same"]], a["status"], a["nodes"], b["nodes"], flush=True); return o
done = {(r["p"], r["s"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
with ThreadPoolExecutor(4) as ex: list(ex.map(job, [(p, s) for s in map(int, sys.argv[1].split(",")) for p in P if (p, s) not in done]))
