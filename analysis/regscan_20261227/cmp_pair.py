"""旧/新の組の比べ: python3 cmp_pair.py res.jsonl[,res2.jsonl...] [種,種...]。問題ごとの秒 (ノード) と (秒+10) の比、全体の幾何平均と問題ごとの bootstrap の 95%。
時間切れは上限の秒。種を渡すとその種だけを使い、問題ごとに種の幾何平均を取る"""
import json, math, random, sys
seeds = set(map(int, sys.argv[2].split(","))) if len(sys.argv) > 2 else None
R = {}
for f in sys.argv[1].split(","):
    for r in map(json.loads, open(f)):
        if seeds and r["seed"] not in seeds or r["arm"] not in ("old", "new"): continue
        x = r["result"]; ok = x["status"] == "optimal"
        R.setdefault(r["problem"], {}).setdefault((r["seed"], r.get("perm", 0)), {})[r["arm"]] = (x["time"] if ok else r["tl"], ok, x["nodes"], x["objective"], x["status"])
L = []; so = sn = 0
for p, d in sorted(R.items()):
    l = []; o = []
    for k, v in sorted(d.items()):
        if len(v) < 2: continue
        a, b = v["old"], v["new"]; l.append(math.log((b[0] + 10) / (a[0] + 10))); so += a[1]; sn += b[1]
        bad = a[1] and b[1] and abs(a[3] - b[3]) > 1e-4 * max(1, abs(a[3]))
        o.append(f"s{k[0]} " + " → ".join(f"{y[0]:.1f}{'' if y[1] else '*'} ({y[2]})" for y in (a, b)) + (" 食い違い" if bad else "") + "".join(" " + y[4] for y in (a, b) if y[4] not in ("optimal", "time_limit")))
    if l: L.append(sum(l) / len(l)); print(f"{p:28s} {math.exp(L[-1]):5.2f}  " + " / ".join(o))
random.seed(1); B = sorted(sum(random.choices(L, k=len(L))) / len(L) for _ in range(10000))
print(f"新/旧 {math.exp(sum(L) / len(L)):.3f} [{math.exp(B[250]):.3f}, {math.exp(B[9749]):.3f}] ({len(L)} 問) 解けた数 {so} → {sn}")
