"""区切りの長さと FJ・Local-MIP の配分を前の形 (HOLD_CUM=1) と直しで数える (hold_slice_diag.patch の版、4T・30 秒・直列)
python3 slicecnt.py <版の python> <出力.jsonl>"""
import atexit, json, os, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; WT, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
P = [x[0] for x in json.load(open(Path(__file__).parent / "jobs_hold_4t.json")) if not x[0].endswith(("_q1", "_q2")) and x[4] == "old"][::2]
done = {(r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
M = R / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat {OUT.name}\n"); atexit.register(lambda: M.unlink(missing_ok=True))
for i, p in enumerate(P):
    for a in (("old", "fix") if i % 2 == 0 else ("fix", "old")):
        if (p, a) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT), ENOMOTO_MIP_THREADS="4")
        if a == "old": env["ENOMOTO_MIP_HOLD_CUM"] = "1"
        try: q = subprocess.run([sys.executable, str(WT.parent / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", "30", "--threads", "4"], capture_output=True, text=True, errors="replace", env=env, timeout=150)
        except subprocess.TimeoutExpired: continue
        C = {}
        for l in q.stderr.splitlines():
            t = l.split()
            if len(t) != 7 or t[0] != "SLICEQ": continue
            c = C.setdefault(f"{t[1]} {t[2]}", [0, 0.0, 0.0, 0.0]); c[0] += 1
            for k in range(3): c[k + 1] += float(t[3 + k])
        res = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {})
        with open(OUT, "a") as f: f.write(json.dumps(dict(p=p, arm=a, status=res.get("status"), obj=res.get("objective"), time=res.get("time"), c=C)) + "\n")
