"""段 1 の数え: python scan.py 並列数 LP の上限秒 分離の上限秒 [問題 ...]。1 問 1 プロセス、scan.jsonl に足す (済みは飛ばす)"""
import subprocess, sys, json, os, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); OUT = D + "/" + os.environ.get("MTZ_OUT", "scan.jsonl"); PRE = os.environ.get("MTZ_PRE", "")
C = D + "/../../../.miplib_cache/"
if sys.argv[1] == "one":
    sys.path.insert(0, D); from mtz import *; C = D + "/../../../.miplib_cache/"
    p, tl, ts = sys.argv[2], float(sys.argv[3]), float(sys.argv[4]); t0 = time.time(); r = dict(p=p)
    def show(**k): r.update(k); print(json.dumps(r, default=float), flush=True)
    h = load(C + PRE + p + ".mps"); a = arrays(h); t1 = time.time(); arcs, cl, of = detect(a); S = Sep(a, arcs, cl, of)
    show(n=a["n"], m=a["m"], arcs=len(arcs), cyc=len(S.arcs), comp=S.ncomp, nodes=len({x for t in S.arcs for x in t[:2]}), grp=sum(len(K) > 1 for K in S.groups(S.out, [1.0] * len(arcs)).values()), det=round(time.time() - t1, 2))
    if not S.all: show(done=1); sys.exit()
    if not S.arcs: S.sec = lambda x, cap=False: []
    def fresh():
        g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("time_limit", tl); lp = h.getLp(); lp.integrality_ = []; g.passModel(lp); return g
    def add(g, C):
        st, ix, v = [0], [], []
        for c in C: ix += list(c[0]); v += list(c[0].values()); st.append(len(ix))
        k = len(C)
        if k: g.addRows(k, np.full(k, -np.inf), np.array([c[1] for c in C], float), len(ix), np.array(st[:-1], np.int32), np.array(ix, np.int32), np.array(v, float))
    def solve(g):
        g.run(); o = g.modelStatusToString(g.getModelStatus()) == "Optimal"; return (g.getInfo().objective_function_value if o else None), (np.array(g.getSolution().col_value) if o else None)
    g = fresh(); z, x = solve(g); show(lp=z, lpt=round(g.getRunTime(), 2))
    if z is None: show(done=1); sys.exit()
    for name, pre, cap in (("lift", 1, None), ("sec", 0, False), ("cap", 0, True), ("all", 1, True), ("dl", 2, None)):
        t = time.time(); g = fresh(); C = [] if not pre else S.lifted() if pre == 1 else S.dl()
        if C: add(g, C)
        elif cap is None: continue
        z, x = solve(g); nc, rd, tsep = 0, 0, 0
        while cap is not None and x is not None and time.time() - t < ts:
            q = time.time(); C = S.sec(x, cap)[:500]; tsep += time.time() - q
            if not C: break
            add(g, C); nc += len(C); rd += 1; z2, x = solve(g)
            if z2 is None: break
            z = z2
        else: rd = -rd
        show(**{name: z, name + "_t": round(time.time() - t, 2), name + "_n": nc if cap is not None else len(C), name + "_r": rd, name + "_s": round(tsep, 2)})
    show(done=1, tot=round(time.time() - t0, 1)); sys.exit()
par, tl, ts = int(sys.argv[1]), sys.argv[2], sys.argv[3]
names = sys.argv[4:] or [l.strip() for l in open(D + "/../1_flowsplit/names.txt")]; have = {json.loads(l)["p"] for l in open(OUT)} if os.path.exists(OUT) else set()
names = sorted((p for p in names if p not in have and os.path.exists(C + PRE + p + ".mps")), key=lambda p: os.path.getsize(C + PRE + p + ".mps"))
def one(p):
    try: o = subprocess.run([sys.executable, __file__, "one", p, tl, ts], capture_output=True, text=True, timeout=5 * (float(tl) + float(ts)) + 90); s, e = o.stdout, o.stderr[-300:]
    except subprocess.TimeoutExpired as x: s, e = (x.stdout or b"").decode(), "timeout"
    L = [l for l in s.splitlines() if l.startswith("{")]; r = json.loads(L[-1]) if L else dict(p=p)
    if not r.get("done"): r["err"] = e
    open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, names))
print("終わり", len(names))
