"""ticks (求解の手間の数え、ログの最後の `MIP: TICKS cpu`) での腕の比べ。両方最適の組だけ (時間切れの組は 1 とみて分母に入れる)。
python3 cmp_ticks.py 基準の札 札[,札...] res.jsonl [対象の外の組を 1 とみる全体の組の数]"""
import collections, gzip, json, math, random, re, sys
base, tags, R = sys.argv[1], sys.argv[2].split(","), {}
for r in map(json.loads, open(sys.argv[3])): R[r["problem"], r["seed"], r["tag"]] = r
def tk(p, s, t):
    m = [l for l in gzip.open(f"logs/{t}_{p}_s{s}_ours.log.gz", "rt") if l.startswith("MIP: TICKS cpu")]
    return float(re.search(r"cpu ([\d.]+)", m[-1])[1]) if m else None
for t in tags:
    d, n, miss, mv = collections.defaultdict(list), 0, 0, []
    for (p, s, g) in list(R):
        if g != t or (p, s, base) not in R: continue
        a, b = R[p, s, base]["result"], R[p, s, t]["result"]; x = 0.0
        if a["status"] == b["status"] == "optimal":
            u, v = tk(p, s, base), tk(p, s, t)
            if u is None or v is None: miss += 1; continue
            x = math.log((v + 10) / (u + 10)); n += 1
            if abs(x) > .1: mv.append((round(math.exp(x), 2), f"{p}/s{s}"))
        d[p].append(x)
    N = int(sys.argv[4]) if len(sys.argv) > 4 else sum(map(len, d.values()))
    f = lambda ps: math.exp(sum(x for p in ps for x in d[p]) / N)
    rnd = random.Random(1); b = sorted(f(rnd.choices(list(d), k=len(d))) for _ in range(4000))
    print(f"{t}: 両方最適 {n} 組、ticks なし {miss}、比 (ticks 秒 + 10) {f(list(d)):.4f} [{b[99]:.3f}, {b[3899]:.3f}] (分母 {N})\n   動いた {sorted(mv)}")
