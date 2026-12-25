"""札ごとの比べ: python3 cmpn.py res.jsonl [札 ...]。解けた数・目的値の良し悪し (def 対)・(秒 + 10) の比・問題ごとの表"""
import json, math, sys
d = {}
for l in open(sys.argv[1]): r = json.loads(l); d.setdefault((r["problem"], r["seed"], r["nt"]), {})[r["tag"]] = r
T = sys.argv[2:] or list(dict.fromkeys(t for v in d.values() for t in v))
ok = lambda r: r["result"].get("status", "").lower() == "optimal"
z = lambda r: r["result"].get("objective") if r["result"].get("objective") not in (None, float("inf")) else 1e99
bp = lambda k: k[0].startswith("bp") and k[0][2:].isdigit()
for nm, K in (("箱詰め", [k for k in d if bp(k)]), ("手元の MIPLIB", [k for k in d if not bp(k)])):
    for t in T:
        k2 = [k for k in K if t in d[k] and "def" in d[k]]
        if not k2: continue
        w = [z(d[k][t]) - z(d[k]["def"]) for k in k2]
        g = math.exp(sum(math.log((d[k][t]["result"]["time"] + 10) / (d[k]["def"]["result"]["time"] + 10)) for k in k2) / len(k2))
        print(nm, t, "組", len(k2), "最適", sum(ok(d[k][t]) for k in k2), "解なし", sum(z(d[k][t]) > 1e98 for k in k2), "切より良い", sum(x < -1e-6 for x in w), "悪い", sum(x > 1e-6 for x in w), "(秒+10) の比 %.3f" % g)
for k, v in d.items():
    s = {(r["result"].get("status"), r["result"].get("objective"), r["result"].get("nodes")) for t, r in v.items() if t != "highs"}
    print("同" if len(s) == 1 else "違", *k, *(f'| {t} {"最適" if ok(v[t]) else "切れ"} {v[t]["result"].get("objective")} 下界 {v[t]["result"].get("bound", 0):.6g} n{v[t]["result"].get("nodes")} {v[t]["result"].get("time", 0):.1f}s {",".join(v[t]["packdp"])} {(v[t]["last_inc"] or [["", "", "", ""]])[0][3]}' for t in T if t in v))
