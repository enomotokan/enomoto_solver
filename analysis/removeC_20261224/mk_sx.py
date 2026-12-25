"""b6 と b6-lmrow で道筋が違う組 (手間・ノード数・状態) だけの直列の作業表を作る。両方時間切れの組は除く。
台の速さのずれを見る既定の測り直し (t0r) を、既定で 5〜60 秒の組から 12 本足す。python3 mk_sx.py > jobs_sx.json"""
import gzip, json, re, sys
g = {}
for f in ("res_s1t.jsonl", "res_b6x.jsonl"):
    for l in open(f):
        r = json.loads(l); g[r["tag"], r["problem"], r["seed"]] = r["result"]
def tk(t, p, s): return re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"logs/{t}_{p}_s{s}.log.gz", "rt").read(), re.M)[-1:]
E = "ENOMOTO_MIP_NOCONST"; J = []; same = tl = 0
for (t, p, s), r in sorted(g.items()):
    if t != "b6-lmrow" or s > 4: continue
    a = g["tb6", p, s]
    if a["status"] == r["status"] == "time_limit": tl += 1
    elif a["nodes"] == r["nodes"] and a["status"] == r["status"] and tk("tb6", p, s) == tk(t, p, s): same += 1
    else: J.append([p, s, 300, "tb6x", {E: "b6-lmrow"}])
C = sorted((r["time"], p, s) for (t, p, s), r in g.items() if t == "t0" and r["status"] == "optimal" and 5 <= r["time"] <= 60)
C = [C[i * len(C) // 12] for i in range(12)] if len(C) >= 12 else C
k = max(1, len(J) // max(1, len(C)))
for i, (_, p, s) in enumerate(C): J.insert(min(len(J), i * (k + 1)), [p, s, 300, "t0r", {}])
print(json.dumps(J)); print("同じ", same, "両方時間切れ", tl, "直列", len(J), file=sys.stderr)
