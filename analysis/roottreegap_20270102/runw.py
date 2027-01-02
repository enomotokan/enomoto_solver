"""単体表の行の重みの比の上限 (今は 1e6 の固定) を外すと根の終わりの下界が変わるか: python3 runw.py <root|tree> <種,…> <秒> [並べる数=4] → wroot.jsonl / wtree.jsonl。
腕: def = 今のまま、inf = ENOMOTO_RTG_WRATIO=1e99 (diag.patch)。root は節 1・最適値を渡す・A の 22 問、tree は最適値なし・RTG_P の問題。腕の順は種ごとに入れ替える。"""
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from common import *; from shape import pct
MODE, SEED, TL, NP = sys.argv[1], sys.argv[2].split(","), sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 4; W = Path("/home/user/es_rtgd"); OUT = D / f"w{MODE}.jsonl"; A = {"def": {}, "inf": {"ENOMOTO_RTG_WRATIO": "1e99"}}
P = os.environ["RTG_P"].split(",") if "RTG_P" in os.environ else B + C; dn = {(r["problem"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(q):
    p, a, s = q; o = OPT[p]
    if (p, a, s) in dn: return
    v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_DEBUG_SEP": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_THREADS": "1"} | A[a]
    if MODE == "root": v |= {"ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_CUTOFF": repr(o + 1e-6 * max(1, abs(o))), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"}
    t = time.time(); g = D / f"logs/w{MODE}_{p}_{a}_{s}.log.gz"
    try: L = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"], env=v, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=float(TL) * 1.5 + 60).stdout.splitlines()
    except subprocess.TimeoutExpired: print(p, a, s, "時間切れで止めた", flush=True); return
    j = next((json.loads(l) for l in reversed(L) if l.startswith("{")), {}); T = [(int(m[2]), int(m[3]), int(m[1])) for l in L if "submip false" in l and "light false" in l and (m := re.match(r"SEP tableau \S+ cands (\d+) \(rows (\d+) of (\d+) ", l))]
    with gzip.open(g, "wt") as f: f.write("\n".join(l for l in L if not re.match(r"SEP (?!tableau)", l))[-400000:])
    r = dict(problem=p, arm=a, seed=s, tl=TL, status=j.get("status"), obj=j.get("objective"), bound=j.get("bound"), root_bound=j.get("root_bound"), nodes=j.get("nodes"), time=j.get("time"), t=round(time.time() - t, 1), sep=len(T), rows=sum(x[0] for x in T), cand=sum(x[1] for x in T), cuts=sum(x[2] for x in T)); open(OUT, "a").write(json.dumps(r) + "\n")
    print(short(p), a, s, r["status"], r["nodes"], f"{pct(p, r['root_bound'] if MODE == 'root' else r['bound']):.1f}%" if r["bound"] is not None else "—", "行", r["rows"], "/", r["cand"], "カット", r["cuts"], r["t"], flush=True)
with ThreadPoolExecutor(NP) as ex: list(ex.map(one, [(p, a, s) for s in SEED for p in P for a in (list(A) if s == "1" else list(A)[::-1])]))
