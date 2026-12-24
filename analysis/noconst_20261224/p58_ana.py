"""束の P58 の比べの集計: python3 p58_ana.py [res ...] → p58_pre.md (引数があれば最初の res の名前の .md)。比 = (秒 + 10) の相乗平均 (時間切れは上限の秒)、区間は問題で引き直す
bootstrap (2000 回) の 2.5〜97.5%。「道筋 1」は、両腕とも解けてノード数・LP の根の値・値が同じ組を 1 と数えた比 (1T だけ意味がある)。"""
import glob, json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in sys.argv[1:] or sorted(glob.glob(str(D / "res_p58_*.jsonl"))):
    for l in open(f):
        r = json.loads(l); R[(r["threads"], r["seed"], r["problem"], r["tag"][4:])] = (r["result"], r["tl"])
OK = ("optimal", "infeasible"); DROP = ("mc11", "timtab1", "noswot")
def sec(x): r, tl = x; return min(r.get("time") or tl, tl) if r["status"] in OK else tl
def gm(v): return math.exp(sum(v) / len(v)) if v else float("nan")
def boot(byp):
    ps = list(byp); g = random.Random(1)
    v = sorted(gm([x for p in g.choices(ps, k=len(ps)) for x in byp[p]]) for _ in range(2000)) if ps else [float("nan")] * 2000
    return f"{gm([x for p in ps for x in byp[p]]):.3f} [{v[50]:.3f}, {v[1949]:.3f}]"
out = ["| 腕 | スレッド | 種 | 組 | 解けた 既定→束 | 比 | 道筋 1 | 3 問を除く比 | 同じ道筋 | 誤答・異常 |", "|---|--:|---|--:|---|---|---|---|--:|---|"]
detail = []
for a in sorted({k[3] for k in R} - {"def"}):
    for T in sorted({k[0] for k in R}):
        seeds = sorted({k[1] for k in R if k[0] == T and k[3] == a})
        for ss in [[s] for s in seeds] + ([seeds] if len(seeds) > 1 else []):
            A, B, C = {}, {}, {}; n = sd = sg = same = 0; bad = []
            for (t, s, p, x) in sorted(R):
                if t != T or x != a or s not in ss or (T, s, p, "def") not in R: continue
                d, g = R[(T, s, p, "def")], R[(T, s, p, a)]; dr, gr = d[0], g[0]; n += 1
                sd += dr["status"] in OK; sg += gr["status"] in OK
                for w, r in (("既定", dr), (a, gr)):
                    if r["status"] not in OK + ("time_limit",): bad.append(f"{p} s{s} {w} {r['status']}")
                lb = lambda r: r.get("bound"); obj = lambda r: r.get("objective")
                tol = 1e-6 * max(1, abs(obj(dr) or 0))
                if dr["status"] == gr["status"] == "optimal" and abs(obj(dr) - obj(gr)) > tol: bad.append(f"{p} s{s} 値 {obj(dr)} / {obj(gr)}")
                for q, r in ((dr, gr), (gr, dr)):  # 最小化の問題として、解けた側の値が他方の下界・解と矛盾しないか
                    if q["status"] == "optimal" and r["status"] == "time_limit":
                        if lb(r) is not None and lb(r) > obj(q) + tol: bad.append(f"{p} s{s} 下界 {lb(r)} > {obj(q)}")
                        if obj(r) is not None and obj(r) < obj(q) - tol: bad.append(f"{p} s{s} 解 {obj(r)} < {obj(q)}")
                e = dr["status"] == gr["status"] and dr["status"] in OK and dr.get("nodes") == gr.get("nodes") and obj(dr) == obj(gr)
                same += e; l = math.log((sec(g) + 10) / (sec(d) + 10))
                A.setdefault(p, []).append(l); B.setdefault(p, []).append(0.0 if e else l)
                if p not in DROP: C.setdefault(p, []).append(l)
                if len(ss) == 1 and abs(l) > math.log(1.2): detail.append((a, T, s, p, l, f"{sec(d):.1f}→{sec(g):.1f} ({dr.get('nodes')}→{gr.get('nodes')})"))
            out.append(f"| {a} | {T}T | {'・'.join(map(str, ss))} | {n} | {sd}→{sg} | {boot(A)} | {boot(B)} | {boot(C)} | {same} | {'、'.join(bad) or 'なし'} |")
out += ["", "1.2 倍より変わった組 (秒とノード数):", ""] + [f"- {a} {T}T 種 {s} {p}: ×{math.exp(l):.2f} {c}" for a, T, s, p, l, c in sorted(detail, key=lambda x: (x[0], -x[4]))]
(D / (Path(sys.argv[1]).stem[4:] + ".md" if sys.argv[1:] else "p58_pre.md")).write_text("\n".join(out) + "\n"); print("\n".join(out))
