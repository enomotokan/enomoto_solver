"""SPPHULL の有無を比べる (README 5 節の決め): python3 cmp.py。直列、1T・60 秒、同じ (問題, 種) の腕は続けて (順は乱数)、続きから回る。S_LIM 秒を過ぎたら新しい組を始めない。集計は python3 cmp.py sum。q を付けると P58 の 3 問の並べ替え q1・q2"""
import json, math, os, random, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_b"); T = Path("/tmp/claude-0/s/787853446234/scratchpad/cnt"); T.mkdir(exist_ok=True); OUT = D / "cmp.jsonl"; TH = "1"; HA = "g"
C = [json.loads(l) for l in open(D / "count_g.jsonl")]; P = [r["p"] for r in C if r.get("n")]; IDLE = ["ns1116954", "neos-3402454-bohle"]  # 締まらないのに手間が 3 秒かかった 2 問 (損の側)
J = [(p, s) for s in (1, 2) for p in ["control30-3-2-3"] + P + IDLE]; Q = [(f"{p}__q{k}", s) for k in (1, 2) for p in ("bppc4-08", "fiber", "misc07") for s in (1, 2)]; J = Q if "q" in sys.argv[1:] else J; R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if "v2" in sys.argv[1:]:  # README 8 節の比べ (作り直した形、腕 n / g2)
    OUT = D / "cmp2.jsonl"; R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []; HA = "g2"; P2 = ["control30-3-2-3"] + [r["p"] for r in map(json.loads, open(D / "count_g2.jsonl")) if r.get("n")]
    J = [(p + q, s) for q, s in (("", 1), ("", 2), ("__q1", 1)) for p in P2] + [(p + q, s) for p in ("ns1208400", "neos-4722843-widden") for q, s in (("", 3), ("", 4), ("", 5), ("__q2", 1))]
if "sum" in sys.argv[1:]:
    K = {(r["p"], r["s"], r["h"]): r for r in R}; f = lambda x: "-" if x is None else f"{x:.6g}"
    print("| 問題 | 種 | 状態 n / g | 秒 n / g | 節点 n / g | 根の LP n / g | 根の下界 n / g | 下界 n / g | 解 n / g |\n|" + "---|" * 9); q = []
    for p, s in J:
        if (p, s, "n") in K and (p, s, HA) in K:
            a, b = K[p, s, "n"], K[p, s, HA]; print(f"| {p} | {s} | {a['status']} / {b['status']} | {a['time']:.1f} / {b['time']:.1f} | {a['nodes']} / {b['nodes']} | " + " | ".join(f"{f(a[k])} / {f(b[k])}" for k in ("root_lp_value", "root_bound", "bound", "objective")) + " |")
            q.append((p, math.log(min(b["time"], 60) + 10) - math.log(min(a["time"], 60) + 10)))
    q = [(p.split('__')[0], x) for p, x in q] if HA == 'g2' else q; ps = sorted({p for p, _ in q}); v = [sum(x for r, x in q if r == p) / sum(r == p for r, _ in q) for p in ps]; g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(10000)); print("\n(秒+10) の比 g ÷ n: %.3f [%.3f, %.3f]、%d 問" % (*[math.exp(x) for x in (sum(v) / len(v), b[250], b[9749])], len(v))); sys.exit()
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
done = {(r["p"], r["s"], r["h"]) for r in R}; t0 = time.time()
for p, s in J:
    A = [h for h in ("n", HA) if (p, s, h) not in done]
    if not A or time.time() - t0 > float(os.environ.get("S_LIM", 1e9)): continue
    random.Random(f"{p}{s}").shuffle(A); here = M / ".miplib_cache" / f"{p}.mps"; p0, _, k = p.partition("__q"); src = here if here.exists() else rb.fetch(p0, T)
    if k: q = T / f"{p}.mps"; subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(src), str(q), k], check=True); src = q
    for h in A:
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS=TH, ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SPPHULL=h)
        try: r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", "60", "--threads", TH], env=env, cwd="/", capture_output=True, text=True, timeout=600); js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}
        except subprocess.TimeoutExpired: x = {"status": "hang"}
        open(OUT, "a").write(json.dumps(dict(p=p, s=s, h=h, **{k: x.get(k) for k in ("status", "time", "nodes", "root_lp_value", "root_bound", "bound", "objective")})) + "\n"); print(time.strftime("%H:%M:%S"), p, s, h, x.get("status"), x.get("time"), flush=True)
    if src != here: src.unlink(missing_ok=True)
print("end")
