"""P58 の秒の比べ: python3 ratio.py 走.jsonl 札なしの腕 守りの腕 [記録の置き場 (検算の数を足す)]"""
import glob, gzip, json, math, random, re, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["problem"], r["tag"]] = r["result"]
A, B = sys.argv[2:4]; P = sorted({p for p, _ in R}); T = lambda p, t: min(60, R[p, t]["time"]) if R[p, t]["status"] == "optimal" else 60
print("問題", len(P), "解けた", *[sum(R[p, t]["status"] == "optimal" for p in P) for t in (A, B)], "計", *[round(sum(T(p, t) for p in P)) for t in (A, B)])
for sh in (10, 1):
    d = [math.log((T(p, B) + sh) / (T(p, A) + sh)) for p in P]; g = random.Random(1); b = sorted(sum(g.choices(d, k=len(d))) / len(d) for _ in range(4000))
    print(f"比 (秒 + {sh})", round(math.exp(sum(d) / len(d)), 4), [round(math.exp(b[i]), 4) for i in (100, 3899)])
for p in P:
    a, b = R[p, A], R[p, B]
    if a["status"] != b["status"] or a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-6 * max(1, abs(a["objective"])): print("答えの違い", p, *[(x["status"], x["objective"], x["bound"], x["time"]) for x in (a, b)])
    lo, hi = max(a["bound"] or -9e99, b["bound"] or -9e99), min(x["objective"] if x["objective"] is not None else 9e99 for x in (a, b))
    if lo > hi + 1e-6 * max(1, abs(hi)): print("矛盾", p, a["objective"], a["bound"], b["objective"], b["bound"])
    if abs(math.log((T(p, B) + 1) / (T(p, A) + 1))) > .25: print("差", p, round(T(p, A), 1), round(T(p, B), 1))
if len(sys.argv) > 4:
    s = [0.0] * 40
    for f in glob.glob(f"{sys.argv[4]}/{B}_*.gz"):
        m = [l for l in gzip.open(f, "rt") if l.startswith("MIP: PRUNECHK")]
        if m: v = [float(x) for x in re.findall(r"(?<![\w-])\d+(?:\.\d+)?", m[-1].split("cumulative):")[1])]; s = [x + y for x, y in zip(s, v + [0] * 40)]; v[3] + v[4] + v[5] and print("落ち", f.split("/")[-1], v)
    print("検算の計", [round(x, 3) for x in s[:20]])
