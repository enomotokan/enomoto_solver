"""打ち切り検査の列ループを省く直しの命令数 (cachegrind、時計は 1/60)。2 つの版 lb0 (前)・lb1 (後) を同じ問題で比べる。
python3 analysis/lbskip_20261226/ir.py <版の置き場> [並列 4]  → ir.jsonl (続きから回る)
slowclk.c は analysis/dynparam_20261223/sweep_lp/slowclk.c の写し、節点の上限は analysis/cutpred_20261223 と同じ。`ENOMOTO_MIP_DYNCOUNT` は付けない (付けると省かない道になる)。"""
import ast, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; V = Path(sys.argv[1]); P = int(sys.argv[2]) if len(sys.argv) > 2 else 4
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LIM = {"neos5": 30000, "assign1-5-8": 15000, "mik-250-20-75-4": None, "neos-911970": 300, "qiu": 300, "misc07": None, "binkar10_1": 400,
       "neos-3083819-nubu": None, "nw04": None, "h80x6320d": None, "timtab1": 5000, "bppc4-08": 100, "neos-1171737": 20, "rout": 1500}
SO = "/tmp/slowclk_lbskip.so"
subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", SO, str(D / "slowclk.c"), "-ldl"], check=True)
OUT = D / "ir.jsonl"; done = {(r["ver"], r["problem"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); lock = threading.Lock()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, 600.0, None, None, 1); print({k: v for k, v in r.items() if isinstance(v, (int, float, str))})")
def run(j):
    p, v = j
    if (v, p) in done: return
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / v / "python"), LD_PRELOAD=SO, SLOWCLK="60", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    if LIM[p]: env["ENOMOTO_MIP_NODE_LIMIT"] = str(LIM[p])
    pr = subprocess.run(["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null", sys.executable, "-c", CODE, str(V / v / "scripts"), str(rb.fetch(p, WT / ".miplib_cache"))],
                        env=env, capture_output=True, text=True, cwd="/")
    r = next((ast.literal_eval(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": pr.stderr[-500:]})
    ir = re.search(r"I\s+refs:\s+([\d,]+)", pr.stderr); tk = re.search(r"TICKS cpu \S+ (total .*)", pr.stderr)
    rec = {"ver": v, "problem": p, "ir": int(ir[1].replace(",", "")) if ir else None, "ticks": tk and tk[1], **{k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations", "err")}}
    with lock:
        open(OUT, "a").write(json.dumps(rec) + "\n"); print(rec["ver"], p, rec["status"], rec["nodes"], rec["lp_iterations"], rec["ir"], flush=True)
with ThreadPoolExecutor(P) as ex: list(ex.map(run, [(p, v) for p in LIM for v in ("lb0", "lb1")]))
rs = {(r["ver"], r["problem"]): r for r in map(json.loads, open(OUT))}; g = []
for p in LIM:
    a, b = rs[("lb0", p)], rs[("lb1", p)]
    same = all(a[k] == b[k] for k in ("status", "objective", "best_bound", "nodes", "lp_iterations", "ticks"))
    q = b["ir"] / a["ir"]; g.append(q); print(f"| {p} | {a['status']} | {a['nodes']} | {a['lp_iterations']} | {'同じ' if same else '違う'} | {q:.4f} |")
import math; print("相乗平均", round(math.exp(sum(map(math.log, g)) / len(g)), 4))
