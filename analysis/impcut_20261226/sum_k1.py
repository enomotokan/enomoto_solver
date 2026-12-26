"""木の走 (res_k1.jsonl) の集計。python3 sum_k1.py [res.jsonl]
閉 = (下界 - 根の下界) / (知られた最良の解 - 根の下界) の割合 (%)。根の下界は同じ種の腕 icoff_t1 のもの、最良の解は全部の腕・種を通した最良。
15s・30s・60s の「閉」は同じ秒での下界の比べ (先取りにすぎないかを見る)。種 1〜3 の平均。"""
import collections, gzip, json, math, os, re, sys
D = os.path.dirname(os.path.abspath(__file__))
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D + "/res_k1.jsonl")]
T = sorted({r["tag"] for r in R}, key=lambda t: (not t.startswith("icoff"), t)); BASE = T[0]
d = collections.defaultdict(dict)
for r in R: d[(r["problem"], r["seed"])][r["tag"]] = r["result"]
P = list(dict.fromkeys(r["problem"] for r in R))
KNOWN = {"csched007": 351.0, "neos-4413714-turia": 45.370167}  # 解が出ない・悪い問題は MIPLIB の最良値
best = {p: min([x["objective"] for (q, _), v in d.items() if q == p for x in v.values() if x.get("objective") is not None] + [KNOWN.get(p, math.inf)]) for p in P}
def log(t, p, s):
    th = "" if t.endswith("_t1") else "_t4"
    try: return gzip.open(f"{D}/logs/{t}_{p}_s{s}{th}_ours.log.gz", "rt", errors="replace").read()
    except OSError: return ""
def lb_at(txt, sec):
    b = None
    for m in re.finditer(r"MIP:\s+([\d.]+)s nodes .*? lb (\S+) ub", txt):
        if float(m[1]) > sec: break
        try: b = float(m[2])
        except ValueError: pass
    return b if b is not None and math.isfinite(b) else None
def pct(b, r0, z): return 100 * (b - r0) / (z - r0) if z > r0 else 100.0
print("| 問題 | 腕 | 解けた | 秒 (SGM1) | 解 (平均の差 %) | 閉 15s | 閉 30s | 閉 60s | ノード (幾何平均) | IMPCUT の秒 / 行 |"); print("|---|---|---|---|---|---|---|---|---|---|")
sgm = lambda v: math.exp(sum(math.log(x + 1) for x in v) / len(v)) - 1
tot = collections.defaultdict(list)
for p in P:
    S = [s for (q, s), v in d.items() if q == p and all(t in v for t in T)]
    if not S: continue
    for t in T:
        X = [d[(p, s)][t] for s in S]; cl = {15: [], 30: [], 60: []}; ic = []
        for s, x in zip(S, X):
            r0 = d[(p, s)][BASE]["root_bound"]; txt = log(t, p, s)
            for c in cl:
                b = x["bound"] if c == 60 or x["time"] <= c else lb_at(txt, c)
                cl[c].append(pct(r0 if b is None else max(b, r0), r0, best[p]))
            m = re.search(r"IMPCUT: end .* rows (\d+) .* ([\d.]+)s\s*$", txt, re.M)
            ic.append((float(m[2]), int(m[1])) if m else (0.0, 0))
        g = [100 * (x["objective"] - best[p]) / max(1e-9, abs(best[p])) for x in X if x.get("objective") is not None]
        k = sum(x["status"] == "optimal" for x in X); m3 = lambda v: sum(v) / len(v)
        tot[t].append((sgm([x["time"] for x in X]), k, m3(cl[15]), m3(cl[30]), m3(cl[60]), m3(g) if len(g) == len(X) else None))
        print(f"| {p} | {t} | {k}/{len(S)} | {sgm([x['time'] for x in X]):.1f} | " + (f"{m3(g):.2f}" if g else "なし") + (f" ({len(g)}/{len(S)})" if len(g) < len(S) else "") +
              " | " + " | ".join(f"{m3(cl[c]):.1f}" for c in cl) + f" | {sgm([x['nodes'] for x in X]):.0f} | {m3([a for a, _ in ic]):.1f} / {m3([b for _, b in ic]):.0f} |")
print()
for t in T:
    v = tot[t]; o = [(x[5], y[5]) for x, y in zip(v, tot[BASE]) if x[5] is not None and y[5] is not None]
    print(f"- {t}: 解けた {sum(x[1] for x in v)}、秒 SGM1 {sgm([x[0] for x in v]):.2f}、閉の平均 15s {sum(x[2] for x in v)/len(v):.1f} / 30s {sum(x[3] for x in v)/len(v):.1f} / 60s {sum(x[4] for x in v)/len(v):.1f}、解の差の平均 {sum(a for a,_ in o)/len(o):.2f}%")
F = {}
for (p, s), v in d.items():
    z = [x["objective"] for x in v.values() if x["status"] == "optimal"]
    if z and (max(z) - min(z) > 1e-6 * max(1, abs(z[0])) or any((x.get("bound") or -math.inf) > min(z) + 1e-5 * max(1, abs(z[0])) for x in v.values())): F[(p, s)] = z
print("- 答えの食い違い:", F or "なし")
