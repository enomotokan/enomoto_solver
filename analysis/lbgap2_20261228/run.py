"""bienst2・danoint の下界の比べ: python3 run.py。×1・q1・q2 × 当方 (種 1・2) / HiGHS × 1T・4T、60 秒、直列。続きから回る。sum で集計"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_b"); T = Path("/tmp/claude-0/s/787853446234/scratchpad/lb2"); (T / "log").mkdir(parents=True, exist_ok=True); OUT = D / "res.jsonl"
J = [(p, k, th, a) for p in ("bienst2", "danoint") for th in (4, 1) for k in (0, 1, 2) for a in ("o1", "o2", "h")]; R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if sys.argv[1:] == ["sum"]:
    print("| 問題 | T | 並び | 腕 | 状態 | 秒 | 根の LP | 根の下界 | 下界 | 解 | 節点 |\n|" + "---|" * 11); f = lambda x: "-" if x is None else f"{x:.6g}"
    for r in sorted(R, key=lambda r: J.index((r["p"], r["k"], r["th"], r["a"]))): print(f"| {r['p']} | {r['th']} | q{r['k']} | {r['a']} | {r['status']} | {r['time']:.1f} | " + " | ".join(f(r[x]) for x in ("root_lp_value", "root_bound", "bound", "objective")) + f" | {r['nodes']} |")
    sys.exit()
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
done = {(r["p"], r["k"], r["th"], r["a"]) for r in R}
for p, k, th, a in J:
    if (p, k, th, a) in done: continue
    s = rb.fetch(p, T)
    if k: q = T / f"{p}__q{k}.mps"; q.exists() or subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(s), str(q), str(k)], check=True); s = q
    e = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_T_MIP_SEED=a[1:] or "1")
    r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-highs" if a == "h" else "--worker-ours", str(s), "--time-limit", "60", "--threads", str(th)], env=e, cwd="/", capture_output=True, text=True)
    open(T / "log" / f"{p}_{k}_{th}_{a}.log", "w").write(r.stderr + r.stdout); js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash", "time": -1}
    open(OUT, "a").write(json.dumps(dict(p=p, k=k, th=th, a=a, **{c: x.get(c) for c in ("status", "time", "nodes", "root_lp_value", "root_bound", "bound", "objective")})) + "\n"); print(p, k, th, a, x.get("status"), x.get("bound"), x.get("nodes"), flush=True)
print("end")
