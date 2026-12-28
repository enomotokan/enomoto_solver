"""knobs.sh のまとめ: python3 knobtab.py  (反復/LP・ms/LP。当方は潜りの子 + 兄弟 + 待ち行列、HiGHS は木の LP (rec=0・heur=0))"""
import gzip, re, glob, math, json
R = {}
for f in sorted(glob.glob("logs_k/*.log.gz")):
    m = re.match(r"logs_k/(.+?)_(hp(?:_q\d)?)_(ours|highs)_(.+)\.log\.gz", f); p, v, s, t = m.groups(); n = it = sec = 0; res = ""
    for l in gzip.open(f, "rt", errors="replace"):
        if s == "ours":
            m = re.search(r"MIP: nodelp tid 0 (dive|queue|pool|sibling): n (\d+) .*total iters (\d+) secs ([\d.]+)", l)
            if m: n += int(m[2]); it += int(m[3]); sec += float(m[4])
            if l.startswith("{"): r = json.loads(l); res = f"{r['status']} {r['objective']} lb {r['bound']:.1f} {r['time']:.0f}s"
        else:
            i = l.find("NLP d ")
            if i >= 0:
                t2 = l[i:].split(); d = dict(zip(t2[1::2], t2[2::2]))
                if d.get("sub") == "0" and d["heur"] == "0" and d["rec"] == "0": n += 1; it += int(d["it"]); sec += float(d["secs"])
            if l.startswith("HDIAG"): q = l.split(); res = f"st {q[2]} {q[4]} lb {float(q[6]):.1f} {float(q[10]):.0f}s"
    R[s, t, p, v] = (it / max(n, 1), 1e3 * sec / max(n, 1), n, res)
K = sorted({(p, v) for _, _, p, v in R}); A = sorted({(s, t) for s, t, _, _ in R})
for a in A:
    L = [R.get(a + k) for k in K]; B = [R.get(("highs", "def") + k) for k in K]
    g = lambda i: math.exp(sum(math.log(x[i] / b[i]) for x, b in zip(L, B) if x and b) / len(L))
    print(f"{a[0]} {a[1]:8s} 反復 対 HiGHS {g(0):.2f} ms {g(1):.2f} |", " ".join(f"{x[0]:.0f}" for x in L if x), "|", " ; ".join(x[3] for x in L if x))
print(K)
