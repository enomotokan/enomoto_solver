"""LCGBANK_DBL の `d` の P58 4T のまとめ: python dblp4.py res.jsonl [基準の札 札]
4T は回ごとに道筋が変わるので組では見分けず、問題ごとに種の平均を取り、58 問の幾何平均と問題の選び直し (1 万回) の 95% 区間を出す。"""
import gzip, json, math, random, re, sys
R = re.compile(r"LCGBANK: q .*?LCG for ([\d.]+)s \(bank .*?hit (\w+)")
A, B = sys.argv[2:4] if len(sys.argv) > 3 else ("p58def", "p58d")
D = {(r["problem"], r["seed"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}
K = [k for k in dict.fromkeys(k[:2] for k in D) if (*k, A) in D and (*k, B) in D]
ok = lambda r: r["status"] in ("optimal", "infeasible")
def bank(k, g):
    u = [(float(m[1]), m[2]) for l in gzip.open(f"logs/{g}_{k[0]}_t{D[*k, g]['th']}_s{k[1]}.log.gz", "rt", errors="replace") if (m := R.search(l))]
    return sum(x for x, h in u if h == "false"), sum(x for x, h in u if h == "true"), len(u)
def ci(v):
    if not v: return "なし"
    random.seed(1); b = sorted(sum(random.choices(v, k=len(v))) / len(v) for _ in range(10000)); return "%.3f [%.3f, %.3f]" % tuple(math.exp(x) for x in (sum(v) / len(v), b[250], b[9750]))
P = {}; tot = [0.0] * 4; sol = [0, 0]; bad = []; nb = 0
for k in K:
    x, y = D[*k, A]["result"], D[*k, B]["result"]; b, c = bank(k, A), bank(k, B); nb += b[2] + c[2] > 0
    sol[0] += ok(x); sol[1] += ok(y)
    if not all(r["status"] in ("optimal", "infeasible", "time_limit") for r in (x, y)): bad.append((k, x["status"], y["status"]))
    if ok(x) and ok(y) and (x["status"] != y["status"] or abs((x["objective"] or 0) - (y["objective"] or 0)) > 1e-6 * max(1, abs(x["objective"] or 0))): bad.append((k, x["objective"], y["objective"]))
    if ok(x) != ok(y): print("解けた・解けないが違う", k, x["status"], round(x["time"], 1), y["status"], round(y["time"], 1))
    tot = [t + u for t, u in zip(tot, (b[0], b[1], c[0], c[1]))]
    P.setdefault(k[0], []).append((math.log((y["time"] + 1) / (x["time"] + 1)), x["time"], y["time"], b[0], c[0], b[2]))
m = {p: sum(z[0] for z in v) / len(v) for p, v in P.items()}
print(f"{len(K)} 組・{len(P)} 問 解けた回 {sol[0]}・{sol[1]} おかしい回 {bad} LCGBANK の働いた組 {nb}")
print("秒の比 (秒 + 1)", ci(list(m.values())), " LCGBANK の働く問題だけ", ci([m[p] for p, v in P.items() if any(z[5] for z in v)]))
print("空振り %.1f → %.1f 当たり %.1f → %.1f" % (tot[0], tot[2], tot[1], tot[3]))
for p in sorted(m, key=m.get):
    if abs(m[p]) > math.log(1.08): print(f"{p:22} {math.exp(m[p]):.3f} 秒 {[(round(z[1], 1), round(z[2], 1)) for z in P[p]]} 空振り {[(round(z[3], 1), round(z[4], 1)) for z in P[p]]}")
