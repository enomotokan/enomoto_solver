"""C の対象選び: python3 outer.py <置く所>。元の問題で、整数列の組 (名前の頭の字と型) をいくつか固めると、残りが網・連続だけの LP・小さい塊になるか。
対象は、4T・600 秒の終わりの解 (rel240g の元の並びか並べ替え) が最適値より 1e-4 を超えて悪い問題だけ。結果は outer.jsonl"""
import csv, gzip, itertools, json, re, sys, subprocess, time, os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent; W = D.parents[1]; S = Path(sys.argv[1])
def one(p):
    import detect as dt, highspy, scipy.sparse as sp
    f = S / "w" / f"{p}.o.mps"; f.write_bytes(gzip.open(S / "mps" / f"{p}.mps.gz").read()); q = dt.load(f); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); nm = list(h.getLp().col_names_); f.unlink(); t0 = time.time()
    free = q.up > q.lo; g = defaultdict(list); lens = np.diff(q.C.indptr)
    pre = [re.match(r"[^\d\[\(#_,]*", s).group(0) for s in nm]; many = len(set(pre[j] for j in np.flatnonzero(q.int & free))) > 1
    for j in np.flatnonzero(q.int & free):
        key = pre[j] if many else "/".join(map(str, np.unique(q.cls[q.C.indices[q.C.indptr[j]:q.C.indptr[j + 1]]])))
        g[key + ("b" if q.bin[j] else "i")].append(j)
    G = sorted(g.items(), key=lambda a: len(a[1])); 
    if len(G) > 10: r = [j for _, v in G[9:] for j in v]; G = G[:9] + [("ほか", r)]
    out = []
    for k in range(0, len(G) + 1):
        for co in itertools.combinations(range(len(G)), k):
            if time.time() - t0 > 60: break
            O = np.concatenate([np.array(G[i][1]) for i in co]).astype(int) if co else np.zeros(0, int); fr = free.copy(); fr[O] = False
            if any(set(o["co"]) <= set(co) for o in out): continue
            ln = np.bincount(q.R, fr[q.A.indices], q.m); R = np.flatnonzero(ln >= 2); ii = int((fr & q.int).sum())
            if ii == 0: out.append(dict(co=co, kind="連続", outer=len(O), inint=0, incont=int(fr.sum()))); continue
            r = dt.P(); r.A = q.A[R][:, fr]; r.C = r.A.tocsc(); r.m, r.n = r.A.shape; r.int = q.int[fr]; r.len = np.diff(r.A.indptr); r.eq = q.eq[R]; r.cls = q.cls[R]
            if not len(R): out.append(dict(co=co, kind="1 列ずつ", outer=len(O), inint=ii, incont=int((fr & ~q.int).sum()))); continue
            n = dt.net(r)
            if len(n["rows"]) == r.m: out.append(dict(co=co, kind="網", outer=len(O), inint=ii, incont=int((fr & ~q.int).sum()), **n["info"])); continue
            _, lab = sp.csgraph.connected_components(sp.bmat([[None, r.A != 0], [(r.A != 0).T, None]], format="csr"), directed=False); b = np.bincount(lab[r.m:])
            if b.max() <= 200 and (b > 1).sum() > 1: out.append(dict(co=co, kind="塊", outer=len(O), inint=ii, incont=int((fr & ~q.int).sum()), blocks=int((b > 1).sum()), maxcols=int(b.max())))
    for o in out: o["co"] = [G[i][0] for i in o["co"]]
    print(json.dumps(dict(problem=p, n=q.n, m=q.m, nint=int((q.int & free).sum()), groups={k: len(v) for k, v in G}, out=sorted(out, key=lambda o: o["outer"])[:6]), ensure_ascii=False))
if len(sys.argv) > 2: one(sys.argv[2]); sys.exit()
solu = json.load(open(W / "analysis/rel240g_20261228/solu.json")); bad = {}
for r in csv.DictReader(open(W / "analysis/rel240g_20261228/img_runs.csv")):
    v = (solu.get(r["problem"]) or {}).get("value")
    if r["threads"] == "4" and r["solver"] == "ours" and v is not None and float(r["gap"]) == 1e-4:
        try: o = float(r["objective"])
        except ValueError: o = float("inf")
        if not abs(o - v) <= 1e-4 * max(1, abs(v)): bad.setdefault(r["problem"], {})[r["order"]] = o
print(len(bad), "問", file=sys.stderr); F = D / "outer.jsonl"; done = {json.loads(l)["problem"] for l in open(F)} if F.exists() else set()
def go(p):
    try: q = subprocess.run([sys.executable, __file__, str(S), p], capture_output=True, text=True, timeout=240); l = q.stdout.strip() or json.dumps(dict(problem=p, err=q.stderr[-300:]))
    except subprocess.TimeoutExpired: l = json.dumps(dict(problem=p, err="timeout"))
    r = json.loads(l); r["bad"] = {k: (v if np.isfinite(v) else None) for k, v in bad[p].items()}; r["opt"] = solu[p]["value"]; open(F, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(1) as ex: list(ex.map(go, sorted((p for p in bad if p not in done), key=lambda p: (S / "mps" / f"{p}.mps.gz").stat().st_size)))
