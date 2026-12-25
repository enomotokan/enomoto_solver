"""sf16 を外すと 1T で道筋の変わる P58 の問題を選び (res_x.jsonl の x20・x21)、4T の作業表 jobs_y2.json (種 2・3・300 秒) を作る。
変わったとみなすのは、解けたどうしで手間が 1e-5 を超えて違うか、SUBFIX の試しの行 (秒を除く、両方にある分) が違うとき。"""
import gzip, json, re
R = {(r["tag"], r["problem"], r["seed"]): r["result"] for r in map(json.loads, open("res_x.jsonl"))}; Q = {}
def rd(t, p, s):
    x = gzip.open(f"logs/{t}_{p}_s{s}.log.gz", "rt").read(); m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", x, re.M)
    return int(m[-1]) if m else 0, [re.sub(r"[\d.]+s\b", "", l) for l in re.findall(r"SUBFIX \S+ try.*", x)]
for p, s in sorted({k[1:] for k in R}):
    (a, la), (b, lb) = rd("x20", p, s), rd("x21", p, s); u, v = R["x20", p, s], R["x21", p, s]; n = min(len(la), len(lb)); w = []
    if u["status"] == v["status"] == "optimal" and (abs(a - b) > 1e-5 * max(a, 1) or u["nodes"] != v["nodes"]): w.append(f"手間 {b / max(a, 1):.3f}")
    if la[:n] != lb[:n] or (len(la) != len(lb) and u["status"] == v["status"] == "optimal"): w.append("SUBFIX")
    if w: Q.setdefault(p, []).append((s, *w))
print(len(Q), *Q.items(), sep="\n"); E20 = {"THREADS": "4", "ENOMOTO_MIP_NOCONST": "0,b1,b2,b6-sf16,b7"}; E21 = {"THREADS": "4"}
json.dump([[p, s, 300, t, E20 if t == "y20" else E21] for s in (2, 3) for i, p in enumerate(Q) for t in (("y20", "y21") if (i + s) % 2 else ("y21", "y20"))], open("jobs_y2.json", "w"))
