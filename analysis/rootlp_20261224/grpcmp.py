"""組の形 (tpg) と既定 (def) の比べ。python3 grpcmp.py 結果.jsonl... (札・問題・種でそろった対だけ)。比は (組 + 1 秒)/(既定 + 1 秒) の幾何平均、
区間は問題を単位にした取り直し (2 万回) の 95%。最後の比は、働かない問題を 1 として 58 問に直したもの。ログは analysis/lcgol_20261224/logs。"""
import gzip, json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "lcgol_20261224" / "logs"
K = {"t": "ROOTLP_CRASH fired", "p": "POLISH_ROOT p:", "g": "LCGOBJSTEP g:"}
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); a, t = r["tag"].split("_"); R[t, r["problem"], r["seed"], a] = r
def fire(r):
    s = gzip.open(L / f"{r['tag']}_{r['problem']}_s{r['seed']}{'' if r['threads'] == 1 else '_t4'}_ours.log.gz", "rt").read()
    return {k: s.count(v) for k, v in K.items()}
G = {}
for (t, p, s, a), r in sorted(R.items()):
    if a != "tpg" or (t, p, s, "def") not in R: continue
    d = R[t, p, s, "def"]; x, y = d["result"], r["result"]; c = fire(r)
    q = (y.get("time", 0) + 1) / (x.get("time", 0) + 1); on = any(c.values())
    G.setdefault(t, []).append((p, s, q, on, x.get("status") == "optimal", y.get("status") == "optimal", c))
    ob = lambda z: z.get("obj", z.get("objective"))
    bad = x.get("status") == y.get("status") == "optimal" and abs(ob(x) - ob(y)) > 1e-6 * max(1, abs(ob(x)))
    print(f"{t} {p:18s} 種{s} t{c['t']} p{c['p']} g{c['g']} {x.get('status')[:7]} {x.get('time', 0):6.1f} → {y.get('status')[:7]} {y.get('time', 0):6.1f} 比 {q:.3f} ノード {x.get('nodes')} → {y.get('nodes')} 解 {ob(x)} → {ob(y)} 下界 {x.get('bound')} → {y.get('bound')} RSS {d['max_rss_mb']} → {r['max_rss_mb']}{' 食い違い' if bad else ''}")
random.seed(1)
for t, g in G.items():
    for nm, sel in (("働いた組", lambda e: e[3]), ("g だけ", lambda e: e[6]["g"] and not e[6]["p"]), ("p だけ", lambda e: e[6]["p"] and not e[6]["g"]), ("働かない組", lambda e: not e[3])):
        by = {}
        for e in g:
            if sel(e): by.setdefault(e[0], []).append(math.log(e[2]))
        if not by: continue
        ps = list(by); gm = lambda q: math.exp(sum(sum(by[p]) for p in q) / sum(len(by[p]) for p in q))
        b = sorted(gm(random.choices(ps, k=len(ps))) for _ in range(20000)); ns = len({e[1] for e in g})
        tot = sum(sum(v) for v in by.values())
        print(t, nm, "問題", len(ps), "組", sum(map(len, by.values())), f"比 {gm(ps):.3f} [{b[500]:.3f}, {b[-501]:.3f}]", f"58 問に直して {math.exp(tot / (58 * ns)):.4f}")
    print(t, "解けた回", sum(e[4] for e in g), "→", sum(e[5] for e in g))
