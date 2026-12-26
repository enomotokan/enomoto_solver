"""試作 `ENOMOTO_MIP_FINALDROP` の切・入を同じ版で比べる (1 本ずつ、同じ問題・種の切・入を続けて、順は種ごとに入れ替える)。
python3 analysis/finaldrop_20261226/ab.py 出力.jsonl 版の python の置き場 スレッド 秒 種(カンマ区切り) 問題...   続きから回る。
rss は子のプロセスの最大の常駐メモリ (MB)、cpu は子の利用者 + システムの秒。"""
import json, os, resource, subprocess, sys, time
from pathlib import Path
out, V, th, tl, seeds = Path(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5].split(","); P = sys.argv[6:]
WT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CODE = ("import sys, resource; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; import time; t = time.perf_counter(); r = m.solve(None, False, float(sys.argv[3]), None, None, int(sys.argv[4])); t = time.perf_counter() - t; "
        "u = resource.getrusage(resource.RUSAGE_SELF); print({**{k: v for k, v in r.items() if isinstance(v, (int, float, str))}, 'sec': t, 'rss': u.ru_maxrss / 1024, 'cpu': u.ru_utime + u.ru_stime})")
done = {(r["problem"], r["seed"], r["fd"]) for r in map(json.loads, open(out))} if out.exists() else set()
def mps(p):
    f = Path("/home/user/mps_bench") / f"{p}.mps"
    return str(f if f.exists() else rb.fetch(p, WT / ".miplib_cache"))
for s in seeds:
    for k, p in enumerate(P):
        for fd in ((0, 1) if (k + int(s)) % 2 else (1, 0)):
            if (p, s, fd) in done: continue
            env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=s)
            if fd: env["ENOMOTO_MIP_FINALDROP"] = "1"
            try:
                pr = subprocess.run([sys.executable, "-c", CODE, str(WT / "scripts"), mps(p), str(tl), th], env=env, capture_output=True, text=True, timeout=tl * 2 + 300)
                r = next((eval(l, {"inf": float("inf"), "nan": float("nan")}) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": pr.stderr[-400:]})
            except Exception as e:
                r = {"status": "error", "err": repr(e)[:300]}
            rec = {"problem": p, "seed": s, "th": th, "fd": fd, **{k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations", "root_lp_time", "sec", "rss", "cpu", "err")}}
            open(out, "a").write(json.dumps(rec) + "\n"); print(p, s, fd, rec["status"], rec["objective"], rec["best_bound"], rec["nodes"], rec["sec"] and round(rec["sec"], 1), rec["rss"] and round(rec["rss"]), flush=True)
