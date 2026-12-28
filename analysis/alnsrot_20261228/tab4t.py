"""4T の 4 問 (gen-ip054・mas74・pk1・gen-ip002) の、既定 = 1 とした試作の (秒 + 10) の比を種・並べ替えごとに。python3 tab4t.py"""
import json, math, re, statistics as st
D = {}
for l in open("res.jsonl"):
    r = json.loads(l); m = re.search(r"/([^/]*)_q(\d)\.mps", r["problem"]); p, q = (m[1], int(m[2])) if m else (r["problem"], 0)
    if r["nt"] == 4: D[(r["tag"], p, q, r["seed"])] = r["result"]
def ci(v):
    if len(v) < 2: return "-"
    m = st.mean(v); s = 1.96 * st.stdev(v) / math.sqrt(len(v)); return f"{math.exp(m):.3f} ({math.exp(m-s):.3f}〜{math.exp(m+s):.3f})"
for p in ("gen-ip054", "mas74", "pk1", "gen-ip002"):
    K = sorted((q, s) for t, a, q, s in D if t == "def" and a == p and ("rot", p, q, s) in D)
    L = {k: math.log((D[("rot", p, *k)]["time"] + 10) / (D[("def", p, *k)]["time"] + 10)) for k in K}
    n = [k for k in K if not (k[0] == 0 and k[1] <= 3)]
    print(f"## {p}: 全部 {len(K)} 組 {ci(list(L.values()))} | 足した分だけ {len(n)} 組 {ci([L[k] for k in n])} | 解けた", *(sum(D[(t, p, *k)]["status"] == "optimal" for k in K) for t in ("def", "rot")))
    print("  ", " ".join(f"{'×1' if not q else f'q{q}'}種{s}:{math.exp(L[(q, s)]):.2f}" for q, s in K))
