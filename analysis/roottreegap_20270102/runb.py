"""B をまとめて回す: python3 runb.py <書き出しの所> [秒=90] → rootforce.jsonl (SCIP の根で力を 1 つ)、ourroot.jsonl (当方の根、カットの上限を外す)、lap.jsonl。4 本並べ。済んだものは飛ばす。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from common import *
while os.path.exists("/tmp/claude-0/s/447483074584/scratchpad/hold"): time.sleep(2) # push の切れ目 (測る前に待つ)
S = Path(sys.argv[1]); TL = sys.argv[2] if len(sys.argv) > 2 else "90"; E = os.environ | {"OPENBLAS_NUM_THREADS": "1"}
SEP = "gomorymi strongcg cmir flowcover knapsackcover clique zerohalf impliedbounds disjunctive mcf oddcycle intobj mixing cgmip rapidlearning lagromory".split()
ARM = ["none", "fix", "allsep", "fix+allsep", "restart", "hrow:none", "hrow:fix+allsep"] + [f"sep:{s}" for s in SEP]
LONG = dict(ENOMOTO_T_MIP_CUT_TIME_FRAC="1", ENOMOTO_T_MIP_CUT_ROUNDS="1000", ENOMOTO_T_MIP_CUT_STALL="1000", ENOMOTO_T_MIP_CUT_ADAPT_ROUNDS_CAP="1000", ENOMOTO_MIP_IBYLD="0")
OUR = {"def": {}, "long": LONG, "longmr": LONG | {"ENOMOTO_T_CUTSEL_MIN_REL": "0"}}
def dn(f): return {(r["problem"], r["arm"]) for r in map(json.loads, open(D / f))} if (D / f).exists() else set()
d1, d2, d3 = dn("rootforce.jsonl"), dn("ourroot.jsonl"), dn("lap.jsonl")
def run(c, tl, env=E):
    try: return subprocess.run([sys.executable] + c, env=env, capture_output=True, text=True, timeout=tl, cwd=D).stdout
    except subprocess.TimeoutExpired as e: return (e.stdout or b"").decode(errors="replace") + "\n時間切れで止めた"
def one(q):
    k, a, p = q; pre = str(S / f"{p}_t0")
    if k == "sc":
        if (p, a) in d1 or not (S / f"{p}_t0_info.json").exists(): return
        print(run(["rootforce.py", p, pre, a, str(D / "rootforce.jsonl"), TL], float(TL) * 3 + 60).strip()[-200:] or (p, a, "出力なし"), flush=True)
    elif k == "lap":
        if (p, "lap") not in d3: print(run(["lap.py", p, pre, str(D / "lap.jsonl"), "300"], 420).strip()[-160:], flush=True)
    elif (p, a) not in d2:
        o = OPT[p]; v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_CUTOFF": repr(o + 1e-6 * max(1, abs(o))), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"} | OUR[a]; t = time.time()
        L = run([str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", "300", "--threads", "1"], 420, v).splitlines()
        j = next((json.loads(l) for l in L if l.startswith("{")), {}); cr = [(float(m[2]), float(m[1])) for l in L if (m := re.match(r"MIP: cut round \d+: \d+ cuts \(.*?obj (-?[\d.e+-]+) \(([\d.]+)s\)", l))]
        r = dict(problem=p, arm=a, bound=j.get("bound"), root_bound=j.get("root_bound"), status=j.get("status"), nodes=j.get("nodes"), rounds=len(cr), lastcut=cr[-1] if cr else None, t=round(time.time() - t, 1), tr=cr[::max(1, len(cr) // 40)] + cr[-1:]); open(D / "ourroot.jsonl", "a").write(json.dumps(r) + "\n"); print(short(p), a, r["bound"], r["root_bound"], r["rounds"], r["t"], flush=True)
ADD = ["neos-3024952-loue", "neos-5195221-niemur", "leo1", "uct-subprob", "lotsize"]
with ThreadPoolExecutor(4) as ex: list(ex.map(one, [("our", a, p) for a in OUR for p in B + ADD] + [("sc", a, p) for a in ARM for p in B + ["neos-3024952-loue", "neos-5195221-niemur", "leo1", "uct-subprob", "lotsize"]] + [("lap", "", p) for p in B]))
