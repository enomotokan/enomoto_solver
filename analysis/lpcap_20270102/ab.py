"""LP を同じ台・直列・腕を交互に解く: python3 ab.py <出力.jsonl> <版> <LP の置き場 (下に lp・q1・q2)> <スレッド> <上限秒> <回> <腕:環境=値,…> … -- <並び/問題> …
済んだ組 (問題・並び・スレッド・腕・回) は飛ばす。目的値は ../lp4t_20270101/ref.json と比べ、食い違いは「ALARM」と書く。計測の間は .git/measuring の印を置く。"""
import atexit, json, os, signal, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; A = sys.argv[1:]; k = A.index("--"); out, V, LP, th, tl, rep = Path(A[0]), A[1], Path(A[2]), A[3], A[4], int(A[5])
ARMS = [(a.partition(":")[0], dict(x.split("=") for x in a.partition(":")[2].split(",") if x)) for a in A[6:k]]
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat lpcap\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
RUN = r'''
import sys, time, json, resource, os, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=int(sys.argv[3]), time_limit=float(sys.argv[2]), log=False); t = time.time() - t
print("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 3), rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, ev=[(k, round(v, 2)) for k, v in e._core.last_solve_events()])), flush=True); os._exit(0)
'''
REF = json.load(open(H.parent / "lp4t_20270101/ref.json")); src = (Path(V) / "HEAD").read_text().split("\n")[0][:20]
done = {(r["p"], r["pm"], r["th"], r["arm"], r["rep"]) for r in map(json.loads, open(out))} if out.exists() else set()
base = {x: v for x, v in os.environ.items() if not x.startswith("ENOMOTO_")}; base.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V)
for n in range(rep):
    for i, q in enumerate(A[k + 1:]):
        pm, p = q.split("/"); s = (i + n) % len(ARMS)
        for a, env in ARMS[s:] + ARMS[:s]:
            if (p, pm, th, a, n) in done: continue
            try: z = subprocess.run([sys.executable, "-c", RUN, str(LP / pm / f"{p}.mps"), tl, th], env=dict(base, **env), capture_output=True, text=True, errors="replace", timeout=float(tl) + 120); rc, so, se = z.returncode, z.stdout, z.stderr
            except subprocess.TimeoutExpired: rc, so, se = "hang", "", ""
            r = dict(p=p, pm=pm, th=th, arm=a, rep=n, rc=rc, src=src, at=time.strftime("%m-%d %H:%M")); j = so.find("RES ")
            r.update(json.loads(so[j + 4:].split("\n")[0]) if j >= 0 else dict(st="fail", err=se[-300:])); w = REF.get(p); st = r["st"]
            if st == "fail" or (w and st in ("optimal", "infeasible", "unbounded") and (st != w[0] or (st == "optimal" and abs(r["obj"] - w[1]) > 1e-6 * max(1, abs(w[1]))))): r["ALARM"] = w
            open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, pm, th + "T", a, n, st, r.get("t"), r.get("obj"), r.get("rss"), "ALARM" if "ALARM" in r else "", flush=True)
print("全部済み", flush=True)
