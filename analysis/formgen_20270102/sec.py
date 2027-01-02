"""秒の比べ (4T・種ごとに腕を交互、1 問ずつ。静かな台で): python3.13 sec.py 作業所 秒 種[,種..] 腕[,腕..] 問題... → sec.jsonl (済みは飛ばす)。種ごとに腕の順を逆にする。`sum` なら表を出す。
`measuring` の印を置き、その間は push_checked が止まる。環境 VER で版の名前、PYTHONPATH で版。"""
import json, math, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; F = D / "sec.jsonl"; V = os.environ.get("VER", "")
ARM = dict(base={}, capa=dict(ENOMOTO_MIP_CAPAGG="a"), g=dict(ENOMOTO_MIP_FORMUP="g"))
OPT = {t[1]: float(t[2]) for t in map(str.split, open(D.parents[0] / "coll2017_20261219/raw/miplib2017-v38.solu")) if len(t) > 2 and t[0] in ("=opt=", "=best=")}
rows = [json.loads(l) for l in open(F)] if F.exists() else []
def gap(r):
    o, b = r.get("obj"), r.get("bound")
    if o is None or b is None or not math.isfinite(o) or not math.isfinite(b): return 1.
    return min(1., abs(o - b) / max(abs(o), abs(b), 1e-9))
if sys.argv[1] == "sum":
    X = {(r["p"], r["seed"], r["arm"]): r for r in rows if r["ver"] == V}; A = sys.argv[2]; n = {}; sg = lambda r: max(1., r["sec"] if r["st"] == "optimal" else float(r["tl"])); L = []
    for p in sorted({k[0] for k in X}):
        q = [(X[p, s, "base"], X[p, s, A]) for s in range(1, 9) if (p, s, "base") in X and (p, s, A) in X]
        if not q: continue
        rt = math.exp(sum(math.log((sg(b) + 1) / (sg(a) + 1)) for a, b in q) / len(q)); L.append(math.log(rt)); f = lambda r: f"{r['sec']:.0f}" if r["st"] == "optimal" else f"{100 * gap(r):.2f}%"
        bad = [r["obj"] for a, b in q for r in (a, b) if r["st"] == "optimal" and p in OPT and abs(r["obj"] - OPT[p]) > 2e-4 * max(1, abs(OPT[p]))]
        print(f"| {p} | {' / '.join(f(a) for a, _ in q)} | {' / '.join(f(b) for _, b in q)} | {rt:.2f} |", "誤答?" + str(bad) if bad else "")
    if L: print(f"{len(L)} 問、秒の比の幾何平均 (1 秒ずらし) {math.exp(sum(L) / len(L)):.3f}、解けた回 {sum(r['st'] == 'optimal' for k, r in X.items() if k[2] == 'base')} → {sum(r['st'] == 'optimal' for k, r in X.items() if k[2] == A)}")
    sys.exit()
W, TL, S, arms, P = sys.argv[1], sys.argv[2], list(map(int, sys.argv[3].split(","))), sys.argv[4].split(","), sys.argv[5:]
done = {(r["p"], r["seed"], r["arm"], r["tl"], r["ver"]) for r in rows}; M = Path(subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=R, text=True).strip()) / "measuring"
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1")
M.write_text(f"pid {os.getpid()}\nwhat formgen sec.py\n")
try:
    for s in S:
        for i, p in enumerate(P):
            for a in arms if (i + s) % 2 else arms[::-1]:
                if (p, s, a, TL, V) in done: continue
                try: o = subprocess.run(["python3.13", str(R / "analysis/rel240g_20261228/worker.py"), "ours", f"{W}/mps/{p}.mps.gz", TL, "4", "1e-4"], env=env0 | ARM[a] | dict(ENOMOTO_T_MIP_SEED=str(s)), capture_output=True, text=True, errors="replace", timeout=float(TL) * 1.5 + 60, cwd="/"); r = next((json.loads(l) for l in reversed(o.stdout.splitlines()) if l.startswith("{")), dict(status="crash", err=o.stderr[-300:]))
                except subprocess.TimeoutExpired: r = dict(status="killed")
                q = dict(p=p, seed=s, arm=a, tl=TL, ver=V, st=r.get("status"), obj=r.get("obj"), bound=r.get("bound"), sec=r.get("time"), nodes=r.get("nodes"), load=round(os.getloadavg()[0], 1), err=r.get("err")); open(F, "a").write(json.dumps(q, ensure_ascii=False) + "\n"); print(p, s, a, q["st"], q["obj"], q["bound"], q["sec"], flush=True)
finally: M.unlink(missing_ok=True)
