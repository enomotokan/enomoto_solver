"""P58 1T・600 秒・種 1 で、2 つの版 lb0 (前)・lb1 (後) の道筋と秒を続けて比べる (順は問題ごとに交互)。続きから回る。
python3 analysis/lbskip_20261226/p58.py <版の置き場>  → p58.jsonl。時間切れになる 8 問は道筋を比べられないので外す (終わりに一覧と秒の比)。"""
import ast, json, math, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; V = Path(sys.argv[1])
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
SKIP = set("assign1-5-8 blp-ar98 bppc4-08 cvs16r128-89 gen-ip002 gen-ip054 ran14x18-disj-8 supportcase26".split())
P = [p for p in json.load(open(WT / "analysis/actc2_20261210/shards.json"))["P58"] if p not in SKIP]
OUT = D / "p58.jsonl"; rs = {(r["ver"], r["problem"]): r for r in map(json.loads, open(OUT))} if OUT.exists() else {}
CODE = ("import sys, time; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; t = time.time(); r = m.solve(None, False, 600.0, None, None, 1); print({**{k: v for k, v in r.items() if isinstance(v, (int, float, str))}, 'sec': time.time() - t})")
for i, p in enumerate(P):
    for v in (("lb0", "lb1"), ("lb1", "lb0"))[i % 2]:
        if (v, p) in rs: continue
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / v / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
        pr = subprocess.run([sys.executable, "-c", CODE, str(V / v / "scripts"), str(rb.fetch(p, WT / ".miplib_cache"))], env=env, capture_output=True, text=True, cwd="/")
        r = next((ast.literal_eval(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"}); tk = re.search(r"TICKS cpu \S+ (total .*)", pr.stderr)
        rs[(v, p)] = {"ver": v, "problem": p, "ticks": tk and tk[1], **{k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations", "sec")}}
        open(OUT, "a").write(json.dumps(rs[(v, p)]) + "\n")
g = []; bad = []
for p in P:
    a, b = rs[("lb0", p)], rs[("lb1", p)]; g.append((b["sec"] + 1) / (a["sec"] + 1))
    d = [k for k in ("status", "objective", "best_bound", "nodes", "lp_iterations", "ticks") if a[k] != b[k]]
    if d or a["status"] != "optimal": bad.append((p, a["status"], b["status"], d))
print(len(P), "問、道筋が違うか最適でない:", bad, "秒+1 の比", round(math.exp(sum(map(math.log, g)) / len(g)), 4))
