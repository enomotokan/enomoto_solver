"""ms の洗い出しで、当たった組・道筋の一致・答えの食い違いを数える。python3 hits.py res_u.jsonl u_ms res_k.jsonl k_def"""
import collections, gzip, json, re, sys
U = [r for r in map(json.loads, open(sys.argv[1])) if r["tag"] == sys.argv[2]]
K = {r["problem"]: r["result"] for r in map(json.loads, open(sys.argv[3])) if r["tag"] == sys.argv[4]}
H = collections.defaultdict(list); same = diff = 0; bad = []
for r in U:
    p, v, d = r["problem"], r["result"], K[r["problem"]]
    L = [l for l in gzip.open(f"logs/{sys.argv[2]}_{p}_s1.log.gz", "rt") if "RRPERM:" in l]
    hit = sum(int(h) for l in L for _, h in re.findall(r"\(\w+, (\d+), (\d+)\)", l)); q = p.split("__")
    if v["status"] == d["status"] == "optimal" and abs(v["objective"] - d["objective"]) > 1e-6 * max(1, abs(d["objective"])) or v["status"] in ("crash", "hang"): bad.append(p)
    if hit: H[q[0]].append((q[1] if len(q) > 1 else "x1", hit, round(d["time"], 1), round(v["time"], 1)))
    elif v["status"] == d["status"] == "optimal":
        if v["nodes"] == d["nodes"]: same += 1
        else: diff += 1; print("当たりなしで違う", p, d["nodes"], v["nodes"], d["time"], v["time"])
print("当たった問題", len(H), "組", sum(map(len, H.values())), "| 当たりなしで解けた組: 同じ", same, "違う", diff, "| 食い違い・異常", bad)
for k, v in sorted(H.items()): print(k, v)
