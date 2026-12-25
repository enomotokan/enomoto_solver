"""LCGBANK_DBL の比べ: python dblsum.py res.jsonl 基準の札 札...  問題ごとの秒 (種の順)・比の幾何平均と、LCG の空振りの秒 (hit false の回) をログから出す"""
import gzip, json, math, re, sys
R = re.compile(r"LCGBANK: q .*?LCG for ([\d.]+)s \(bank ([\d.]+)s\), hit (\w+)")
rows = [json.loads(l) for l in open(sys.argv[1])]
tags = sys.argv[2:]
D = {(r["problem"], r["seed"], r["th"], r["tag"]): r for r in rows}
guard = {"30n20b8", "timtab1", "bnatt400", "bnatt500"}
def log(p, s, t, tag):
    miss = hit = 0.0; big = 0
    for l in gzip.open(f"logs/{tag}_{p}_t{t}_s{s}.log.gz", "rt", errors="replace"):
        m = R.search(l)
        if m:
            u = float(m[1])
            if m[3] == "true": hit += u
            else: miss += u; big = max(big, u)
    return miss, hit, big
keys = sorted({k[:3] for k in D}, key=lambda k: (k[0] in guard, k[0], k[2], k[1]))
probs = list(dict.fromkeys((k[0], k[2]) for k in keys))
tot = {}
for p, t in probs:
    ks = [k for k in keys if (k[0], k[2]) == (p, t) and all((*k, g) in D for g in tags)]
    for g in tags:
        rs = [D[(*k, g)]["result"] for k in ks]; b = [D[(*k, tags[0])]["result"] for k in ks]
        lr = [math.log((r["time"] + 1) / (q["time"] + 1)) for r, q in zip(rs, b)]
        L = [log(p, k[1], t, g) for k in ks]
        m, h = sum(x[0] for x in L), sum(x[1] for x in L)
        G = "守る" if p in guard else "空振り"
        a = tot.setdefault((G, g), [[], 0.0, 0.0]); a[0] += lr; a[1] += m; a[2] += h
        st = "".join("o" if r["status"] in ("optimal", "infeasible") else "x" for r in rs)
        print(f"{p:18} T{t} {g:9} {st} 秒 {' '.join('%6.1f' % r['time'] for r in rs)} 比 {math.exp(sum(lr)/len(lr)):.3f} 空振り {m:6.2f} (最長 {max(x[2] for x in L):5.2f}) 当たり {h:6.2f} 値 {sorted({str(r['objective']) for r in rs})}")
for (G, g), (lr, m, h) in tot.items(): print(f"計 {G} {g}: 比 {math.exp(sum(lr)/len(lr)):.3f} (sgm の足し 1 秒) 空振り {m:.1f} 当たり {h:.1f}")
