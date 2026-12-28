"""contlp の呼び出しを「期限を過ぎてから呼ばれたか」で数える (hold_diag.patch の版、4T・30 秒・直列、前の形 0 と期限もずらす m を交互)
python3 holdcnt.py <版の python> <出力.jsonl>"""
import atexit, json, os, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; WT, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
P = [r["p"] for r in map(json.loads, open(Path(__file__).parent / "cnt_4t.jsonl")) if r["contlp"]]
done = {(r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
M = R / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat {OUT.name}\n"); atexit.register(lambda: M.unlink(missing_ok=True))
for i, p in enumerate(P):
    for a in ("0m" if i % 2 == 0 else "m0"):
        if (p, a) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT), ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_CONTLP_HOLD=a)
        try: q = subprocess.run([sys.executable, str(WT.parent / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", "30", "--threads", "4"], capture_output=True, text=True, errors="replace", env=env, timeout=150)
        except subprocess.TimeoutExpired: continue
        C = {}; mx = 0; held = 0
        for l in q.stderr.splitlines():
            t = l.split()
            if not l.startswith("CONTLPQ ") or len(t) < 9: continue
            *nm, loc, k, past, r, b, us, h = t[1:]
            c = C.setdefault(f"{loc}{k}{'p' if past == '1' else ''}", [0, 0, 0, 0]); c[0] += 1; c[1] += int(r); c[2] += int(b); c[3] += int(us)
            held = max(held, int(h)); mx = max(mx, int(us)) if past == "1" else mx
        res = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {})
        with open(OUT, "a") as f: f.write(json.dumps(dict(p=p, arm=a, status=res.get("status"), obj=res.get("objective"), time=res.get("time"), first=res.get("first_solution_time"), c=C, past_max_us=mx, held_ms=held)) + "\n")
