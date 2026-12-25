"""秒の比。道筋が同じ組 (ノード数と手間が一致) は比 1 とする。python3 same_s6.py <基準の札> <札> <上限の秒> res.jsonl [抜く問題 , 区切り]"""
import gzip, json, math, re, sys
b, a, tl, f = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]; ex = set(sys.argv[5].split(",")) if len(sys.argv) > 5 else set()
d = {(r["tag"], r["problem"], r["seed"]): r for r in map(json.loads, open(f))}
def tk(k):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"logs/{k[0]}_{k[1]}_s{k[2]}.log.gz", "rt").read(), re.M); return int(m[-1]) if m else -1
def sec(k): x = d[k]["result"]; return min(x["time"], tl) if x["status"] == "optimal" else tl
def out(name, L):
    V = [sum(v) / len(v) for v in L.values()]; m = sum(V) / len(V); se = (sum((v - m) ** 2 for v in V) / (len(V) - 1) / len(V)) ** .5
    return f"{name} {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]"
K = [k[1:] for k in d if k[0] == a and (b, *k[1:]) in d and k[1] not in ex]; same = 0; R = {(s, t): {} for s in (1, 10) for t in (0, 1)}
for k in K:
    x, y = (a, *k), (b, *k); ok = d[x]["result"]["status"] == d[y]["result"]["status"] == "optimal"
    sm = ok and d[x]["result"]["nodes"] == d[y]["result"]["nodes"] and abs(tk(x) - tk(y)) <= 1e-5 * tk(y); same += sm
    for (s, t), L in R.items(): L.setdefault(k[0], []).append(0.0 if t and sm else math.log((sec(x) + s) / (sec(y) + s)))
print(len(K), "組、道筋が同じ", same, *(out(f"+{s}{' 同=1' if t else ''}", L) for (s, t), L in R.items()), sep="\n  ")
