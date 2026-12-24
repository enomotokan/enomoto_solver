"""候補 5 (PIVOT_SEARCH_LIMIT) の実走の集計: LP 1 反復あたりの秒・分解などの割合・非零の増え・同じ道筋の組。python3 ana.py res_s*.jsonl"""
import json, math, sys, collections
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[r["problem"], r["seed"], r["tag"][4:]] = r
# 境界の反転 (DUAL_RANGE_CHECK) の後の仕上げの反復 (lp_iters に入らない)。ログは台の中だけにあるので pivlimit/flip.json に写しておく
import gzip, re, os
D = os.path.dirname(os.path.abspath(__file__)); FJ = os.path.join(D, "flip.json")
if os.path.exists(FJ): FL = json.load(open(FJ))
else:
    FL = {}
    for (p, s, a) in R:
        t = gzip.open(f"{D}/../logs/LP5_{a}_{p}_s{s}_ours.log.gz", "rt").read()
        m = re.findall(r"RANGECHK: dual simplex iterations (\d+) \(polish calls \d+, polish iterations (\d+)\); range-check flips: polish calls with flips (\d+), columns flipped (\d+), polish iterations after a flip (\d+)", t)
        FL[f"{p}|{s}|{a}"] = [int(x) for x in m[-1]] if m else None
    json.dump(FL, open(FJ, "w"))
P = sorted({k[0] for k in R}); A = ["l8", "l16", "def"]; S = [1, 2, 3]
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x)) if x else float("nan")
print("版", collections.Counter(r["src"] for r in R.values()), "状態", collections.Counter(r["result"]["status"] for r in R.values()), "数えなし", sum(not r["dyncount"] for r in R.values()))
print("\n| 問題 | 種 | 腕 | 秒 | ノード | LP の秒 | 反復 | µs/反復 | 分解% | 再利用% | BTRAN% | FTRAN% | tau% | LU/入力 | 分解の回/1000反復 | µs/分解 |"); print("|" + "---|" * 16)
M = {}
for p in P:
    for s in S:
        for a in A:
            r = R[p, s, a]; d = r["dyncount"]; q = r["result"]; lp = d["lp_us"]; it = d["lp_iters"]
            full = d.get("full_n") or d.get("lu_full") or 0
            m = dict(t=q["time"], n=q["nodes"], it=it, per=lp / max(it, 1), fz=d["full_nnz_lu"] / max(d["full_nnz_in"], 1), fu=d["full_us"], lp=lp, full=full, ftb=(d["btran_us"] + d["ftran_us"] + d["tau_us"]) / max(it, 1), fper=d["full_us"] / max(it, 1)); M[p, s, a] = m
            pc = lambda k: f"{100 * d[k] / max(lp, 1):.1f}"
            print(f"| {p} | {s} | {a} | {q['time']:.1f} | {q['nodes']} | {lp/1e6:.1f} | {it} | {m['per']:.1f} | {pc('full_us')} | {pc('reu_us')} | {pc('btran_us')} | {pc('ftran_us')} | {pc('tau_us')} | {m['fz']:.3f} | {1000*full/max(it,1):.1f} | {d['full_us']/max(full,1):.0f} |")
print("\n| 問題 | 腕 | 秒の比 (種 1・2・3) | 反復あたりの比 (種 1・2・3) | 相乗平均 | 反復の数の比 | 分解/反復の比 | BTRAN+FTRAN+tau/反復の比 | LU/入力の比 |"); print("|" + "---|" * 9)
tot = collections.defaultdict(list)
for p in P:
    for a in ("l8", "l16"):
        if not all(M[p, s, x]["it"] for s in S for x in A): continue  # LP の反復がない (ns1116954)
        g = lambda k: [M[p, s, a][k] / max(M[p, s, "def"][k], 1e-9) for s in S]
        j = lambda x: "・".join(f"{v:.3f}" for v in x); tot[a].append((p, gm(g("per"))))
        print(f"| {p} | {a} | {j(g('t'))} | {j(g('per'))} | {gm(g('per')):.3f} | {gm(g('it')):.3f} | {gm([max(v,1e-9) for v in g('fper')]):.3f} | {gm(g('ftb')):.3f} | {gm(g('fz')):.3f} |")
for a, v in tot.items(): print(a, "反復あたりの相乗平均:", len(v), "問", round(gm([x for _, x in v]), 4), "/ mzzv42z を除く", round(gm([x for q, x in v if q != "mzzv42z"]), 4))
print("\n反転の後の仕上げの反復が双対の反復の 1% を超えた走:", [(k, v[4], round(v[4] / max(v[0], 1), 3)) for k, v in FL.items() if v and v[4] > 0.01 * v[0]])
# 天井: 1T の既定の腕の分解の割合 × 同じ行列での分解の減り (bench.txt)、LP の秒と全体の秒に対して。非零の増えの分は引いていない
B = {}; cur = None
for l in open(os.path.join(D, "bench.txt")):
    if l.startswith("== "): cur = l[3:].strip()
    elif l.startswith("LU_LIMIT"):
        k = dict(x.split("=") for x in l.split()[1:]); B[cur, k["limit"]] = (float(k["factor_ms"]), int(k["nnz_lu"]))
print("\n| 問題 | 既定の分解の割合 (LP の秒に対して、3 種の平均) | LP / 全体 | 分解の減り 16 / 8 | 天井 (LP) 16 / 8 | 天井 (全体) 16 / 8 | (BTRAN+FTRAN) の割合 × 非零の増え 16 / 8 |"); print("|" + "---|" * 7)
for p in P:
    ds = [R[p, s, "def"] for s in S]
    if not ds[0]["dyncount"]["lp_us"]: continue
    av = lambda f: sum(f(r["dyncount"], r["result"]) for r in ds) / 3
    fu = av(lambda d, q: d["full_us"] / d["lp_us"]); sh = av(lambda d, q: d["lp_us"] / 1e6 / q["time"]); bf = av(lambda d, q: (d["btran_us"] + d["ftran_us"]) / d["lp_us"])
    r = {k: 1 - B[p, k][0] / B[p, "64"][0] for k in ("16", "8")}; z = {k: B[p, k][1] / B[p, "64"][1] - 1 for k in ("16", "8")}
    two = lambda f: " / ".join(f"{100*f(k):.2f}%" for k in ("16", "8"))
    print(f"| {p} | {100*fu:.1f}% | {100*sh:.0f}% | {two(lambda k: r[k])} | {two(lambda k: fu*r[k])} | {two(lambda k: fu*r[k]*sh)} | {two(lambda k: bf*z[k])} |")
print("\n同じ道筋の組 (ノード・反復が def と同じ):", [(p, s, a, round(M[p,s,a]['t'] / M[p,s,'def']['t'], 3)) for p in P for s in S for a in ("l8", "l16") if (M[p,s,a]['n'], M[p,s,a]['it']) == (M[p,s,'def']['n'], M[p,s,'def']['it'])])
# 秒の比 (秒 + 10): そのまま / 同じ道筋の組を 1 とみる / さらに mzzv42z を除く
import random
def ci(a, one, drop):
    by = {}
    for p in P:
        if p in drop: continue
        by[p] = [0.0 if one and ((M[p,s,a]["n"], M[p,s,a]["it"]) == (M[p,s,"def"]["n"], M[p,s,"def"]["it"])) and R[p,s,a]["result"]["status"] == R[p,s,"def"]["result"]["status"] else math.log((min(M[p,s,a]["t"],300) + 10) / (min(M[p,s,"def"]["t"],300) + 10)) for s in S]
    random.seed(1); ps = list(by); f = lambda q: math.exp(sum(x for p in q for x in by[p]) / (3 * len(q))); b = sorted(f(random.choices(ps, k=len(ps))) for _ in range(2000))
    return f"{f(ps):.3f} [{b[50]:.3f}, {b[1949]:.3f}]"
print()
for a in ("l16", "l8"): print(f"{a}/def: そのまま {ci(a, 0, ())} / 同じ道筋を 1 {ci(a, 1, ())} / 同、mzzv42z を除く {ci(a, 1, ('mzzv42z',))} / 同、10teams も除く {ci(a, 1, ('mzzv42z', '10teams'))}")
