"""LP を既定と試作で直列に解く: python3 bench.py <出力.jsonl> <版の置き場> <mps の置き場の親 (lp・q1・q2 を持つ)> <一覧>
一覧の 1 行: 問題 並び (lp・q1・q2) スレッド 上限 腕,腕,… (base = 既定、li = ENOMOTO_XO_LI_LU=1。書いた順に流す。同じ腕を 2 度書けば 2 回)。
腕に ? を付けた li? は「先に試作だけ流し、xo_li_lu_* の記録がある走なら base,li,base を続ける」(見張り用)。
目的値を LP4T の参照 (ref.json、相対 1e-6) と比べ、違えば ALARM と出す。計測の間は .git/measuring の印を置く。済んだ行は飛ばす。"""
import atexit, json, os, signal, subprocess, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; out, V, LP = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
MARK = R / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat lpbasis\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
ONE = r'''
import sys, time, json, resource, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=int(sys.argv[2]), time_limit=float(sys.argv[3]), log=False); t = time.time() - t
print("RES " + json.dumps(dict(st=s.status, obj=s.objective, t=round(t, 3), ev=[(k, round(v, 2)) for k, v in e._core.last_solve_events()], rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)), flush=True)
import os; os._exit(0)
'''
REF = json.load(open(H.parent / "lp4t_20270101/ref.json")); ENV = {"base": {}, "li": {"ENOMOTO_XO_LI_LU": "1"}}
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V)
done = {}
for r in map(json.loads, open(out)) if out.exists() else []: done.setdefault((r["p"], r["pm"], r["th"]), []).append(r)
def go(p, pm, th, tl, a):
    try: q = subprocess.run([sys.executable, "-c", ONE, str(LP / pm / f"{p}.mps"), th, tl], env=dict(base, **ENV[a]), capture_output=True, text=True, timeout=float(tl) + 200); so, rc = q.stdout, q.returncode
    except subprocess.TimeoutExpired: so, rc = "", "hang"
    j = so.find("RES "); r = dict(p=p, pm=pm, th=int(th), tl=float(tl), arm=a, rc=rc, src=(Path(V) / "HEAD").read_text().strip(), at=time.strftime("%m-%d %H:%M"))
    r.update(json.loads(so[j + 4:].split("\n")[0]) if j >= 0 else dict(st="fail")); w = REF.get(p)
    r["bad"] = bool(r["st"] == "fail" or w and r["st"] in ("optimal", "infeasible", "unbounded") and (r["st"] != w[0] or r["st"] == "optimal" and abs(r["obj"] - w[1]) > 1e-6 * max(1, abs(w[1]))))
    e = dict(r.get("ev") or []); b = e.get("basis_end", -1) - e.get("dual_push_end", 0) if "basis_end" in e else None
    open(out, "a").write(json.dumps(r) + "\n"); print(p, pm, f"{th}T", a, r["st"], r.get("t"), f"基底 {b if b is None else round(b, 2)}", "始" if any(k.startswith("xo_li_lu") for k in e) else "", "勝" if "xo_li_lu_won" in e else "", "ALARM" if r["bad"] else "", flush=True); return e
for l in open(sys.argv[4]):
    if not l.strip(): continue
    p, pm, th, tl, arms = l.split()
    if (p, pm, int(th)) in done: continue
    for a in arms.split(","):
        e = go(p, pm, th, tl, a.rstrip("?"))
        if a.endswith("?") and any(k.startswith("xo_li_lu") for k in e): [go(p, pm, th, tl, b) for b in ("base", "li", "base")]
print("全部済み", flush=True)
