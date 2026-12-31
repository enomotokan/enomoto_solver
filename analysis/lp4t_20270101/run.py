"""LP を 4 スレッドで、同じ台・直列・腕を交互に解く: python3 run.py <出力.jsonl> <版の置き場> <LP の置き場> <並びの名前> <腕,腕> <問題の一覧のファイル>…
腕: our = 当方の自動 (threads=4)、hi = HiGHS 1.16.1 の既定 (choose)、ipx・hipo = HiGHS の solver= の指定 (hipo は highspy-extras 1.16.1 を EXTRAS の置き場から足す)。
上限は一覧の 2 列目 (なければ 300 秒)。秒は求解の呼び出しだけ (読み込みを除く)。問題ごとに腕の順を替える。済んだ組は飛ばす。
目的値を参照 (ref.json) と比べ、食い違いは ALARM.txt に書く。計測の間は .git/measuring の印を置く。"""
import atexit, json, os, re, signal, subprocess, sys, tempfile, time
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; out, V, LP, PM = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4]; ARMS = sys.argv[5].split(",")
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat lp4t\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
OUR = r'''
import sys, time, json, resource, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=4, time_limit=float(sys.argv[2]), log=False); t = time.time() - t
print("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 3), ev=[(k, round(v, 2)) for k, v in e._core.last_solve_events()], rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)), flush=True)
import os; os._exit(0)
'''
HI = r'''
import sys, time, json, resource, highspy
h = highspy.Highs(); h.setOptionValue("log_to_console", False); h.setOptionValue("log_file", sys.argv[4]); h.setOptionValue("threads", 4); h.setOptionValue("time_limit", float(sys.argv[2])); h.readModel(sys.argv[1])
if sys.argv[3] != "hi": assert h.setOptionValue("solver", sys.argv[3]) == highspy.HighsStatus.kOk
t = time.time(); h.run(); t = time.time() - t; i = h.getInfo()
print("RES " + json.dumps(dict(st=h.modelStatusToString(h.getModelStatus()), obj=i.objective_function_value, t=round(t, 3), it=[i.simplex_iteration_count, i.ipm_iteration_count, i.crossover_iteration_count], rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)), flush=True)
import os; os._exit(0)
'''
KEY = re.compile(r"Choosing|Using .*solver|Solving with|Restarting|Crossover|crossover|ERROR|WARNING|Presolve reductions|unavailable")
REF = json.load(open(H / "ref.json")); SRC = (Path(V) / "HEAD").read_text().strip(); OK = ("optimal", "infeasible", "unbounded")
done = {(r["p"], r["pm"], r["arm"]) for r in map(json.loads, open(out))} if out.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base["OPENBLAS_NUM_THREADS"] = "1"
P = [(l.split() + ["300"])[:2] for f in sys.argv[6:] for l in open(f) if l.strip()]; seen = {}
for i, (p, tl) in enumerate(P):
    k = i % len(ARMS)
    for a in ARMS[k:] + ARMS[:k]:
        if (p, PM, a) in done: continue
        f = LP / f"{p}.mps"; log = tempfile.mktemp(suffix=".log"); t0 = time.time()
        if a == "our": c, e = [sys.executable, "-c", OUR, str(f), tl], dict(base, PYTHONPATH=V)
        else: c, e = [sys.executable, "-c", HI, str(f), tl, a, log], (dict(base, PYTHONPATH=os.environ["EXTRAS"]) if a == "hipo" else base)
        try: q = subprocess.run(c, env=e, capture_output=True, text=True, errors="replace", timeout=float(tl) * 2 + 300); rc, so, se = q.returncode, q.stdout, q.stderr
        except subprocess.TimeoutExpired: rc, so, se = "hang", "", ""
        r = dict(p=p, pm=PM, arm=a, tl=float(tl), rc=rc, wall=round(time.time() - t0, 1), src=SRC if a == "our" else "highs 1.16.1", at=time.strftime("%m-%d %H:%M"))
        j = so.find("RES "); r.update(json.loads(so[j + 4:].split("\n")[0]) if j >= 0 else dict(st="fail", err=se[-300:]))
        if os.path.exists(log): r["log"] = [l.strip()[:110] for l in open(log, errors="replace") if KEY.search(l)][:12]; os.unlink(log)
        open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, PM, a, r["st"], r.get("t"), r.get("obj"), flush=True)
        st = r["st"].lower(); w = REF.get(p); bad = None
        if rc == "hang" or st == "fail" or r.get("t", 0) > float(tl) + 60: bad = "終わらない・落ちた・上限を 60 秒より越えた"
        elif st in OK and w: bad = "状態が参照と違う" if st != w[0] else ("目的値が参照と違う" if st == "optimal" and abs(r["obj"] - w[1]) > 1e-6 * max(1, abs(w[1])) else None)
        if bad: open(H / "ALARM.txt", "a").write(f"{r['at']} {p} {PM} {a} {bad} {r['st']} {r.get('obj')} t={r.get('t')} 参照 {w}\n")
print("全部済み", flush=True)
