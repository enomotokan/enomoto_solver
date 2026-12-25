"""道筋の一致: python3 cmp_on.py <札a> <札b> res…  (状態・ノード数・目的値・下界・手間。手間は 1e-5 までの違いを一致とみなし、数だけ出す)"""
import gzip, json, re, sys
a, b = sys.argv[1:3]; R = {(r["tag"], r["problem"], r["seed"]): r for f in sys.argv[3:] for r in map(json.loads, open(f))}
def tk(k): m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"logs/{k[0]}_{k[1]}_s{k[2]}.log.gz", "rt").read(), re.M); return int(m[-1]) if m else 0
def v(k): r = R[k]["result"]; return [r[x] for x in ("status", "nodes", "objective", "bound")]
same = near = tl = 0; diff = []
for k in sorted(k[1:] for k in R if k[0] == a and (b, *k[1:]) in R):
    x, y = (a, *k), (b, *k); s, t = tk(x), tk(y)
    if v(x) == v(y) and abs(s - t) <= 1e-5 * max(s, 1): same += 1; near += s != t
    elif "time_limit" in (v(x)[0], v(y)[0]): tl += 1
    else: diff.append((k[0], v(x)[1:3], v(y)[1:3], round(t / max(s, 1), 3)))
print(f"{a} と {b}: 一致 {same} (うち手間がわずかに違う {near})、時間切れで比べられない {tl}、違い {len(diff)}", *diff, sep="\n  ")
