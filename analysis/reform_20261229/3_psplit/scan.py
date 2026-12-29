"""段 1 の数え: python scan.py 前処理の後の MPS の置き場 並列数 LP の上限秒 [問題 ...]。1 問 1 プロセス、結果は scan.jsonl (済みは飛ばす)"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); OUT = os.environ.get("PS_OUT", D + "/scan.jsonl")
if sys.argv[1] == "one":
    sys.path.insert(0, D); from psplit import *
    from collections import Counter
    f, tl = sys.argv[2], float(sys.argv[3]); t = time.time(); r = dict(p=os.path.basename(f)[:-4])
    def show(**k): r.update(k); print(json.dumps(r, default=float), flush=True)
    P = Prob(load(f)); show(n=P.n, m=P.m, nnz=len(P.rc)); ds, full = disjunctions(P); c = Counter(d.kind for d in ds)
    typ = Counter(d.kind + d.g[0] for d in ds); show(S=c["S"], C=c["C"], B=c["B"], typ=dict(typ), full=full, det=round(time.time() - t, 2))
    use = [d for d in ds if d.kind in "CB"]
    if use:
        show(avgn=round(np.mean([len({int(j) for q in d.rows for j in q[0]}) for d in use]), 1), maxK=max(d.g[2] for d in use))
        z, st, s = solve(Ext(P).model(), tl); show(lp=z, lps=st, lpt=s)
        for lab, kinds, ps in (("C", "C", (1, 2, 4, 0)), ("A", "CB", (1, 0))):
            sel = [d for d in use if d.kind in kinds]
            if not sel or (lab == "A" and not c["B"]) or st != "Optimal": continue
            for p in ps:
                e = Ext(P)
                for d in sel:
                    e.add(d, p)
                    if len(e.ri) > 4e6: break
                if len(e.ri) > 4e6: show(**{f"{lab}{p or 'n'}": "大きい"}); continue
                q = solve(e.model(), tl); show(**{f"{lab}{p or 'n'}": q[0], f"{lab}{p or 'n'}s": q[1], f"{lab}{p or 'n'}t": q[2], f"{lab}{p or 'n'}c": e.nc - P.n})
    show(tot=round(time.time() - t, 1), done=1); sys.exit()
pre, par, tl = sys.argv[1], int(sys.argv[2]), sys.argv[3]; have = {json.loads(l)["p"] for l in open(OUT)} if os.path.exists(OUT) else set()
names = [p for p in (sys.argv[4:] or [l.strip() for l in open(D + "/../1_flowsplit/names.txt")]) if p not in have and os.path.exists(f"{pre}/{p}.mps")]
names.sort(key=lambda p: os.path.getsize(f"{pre}/{p}.mps"))
def one(p):
    try: o = subprocess.run([sys.executable, __file__, "one", f"{pre}/{p}.mps", tl], capture_output=True, text=True, timeout=float(tl) * 7 + 90); s, e = o.stdout, o.stderr[-300:]
    except subprocess.TimeoutExpired as x: s, e = (x.stdout or b"").decode(), "timeout"
    L = [l for l in s.splitlines() if l.startswith("{")]; r = json.loads(L[-1]) if L else dict(p=p)
    if not r.get("done"): r["err"] = e
    open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, names))
print("終わり", len(names))
