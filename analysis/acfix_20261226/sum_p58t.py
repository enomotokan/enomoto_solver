"""python3 sum_p58t.py res_p58t_4t.jsonl [...]: RMB5 の t なし ÷ 既定の (秒 + 10) の幾何平均 (時間切れは制限時間) と、問題を引き直した 95% 区間・解けた数・目的値の食い違いを、並びごとと全体で出す"""
import collections, json, math, random, re, sys
d = collections.defaultdict(dict); obj = collections.defaultdict(list)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); q = r["result"]; p, k = re.fullmatch(r"(.+?)(?:_+(q\d))?", r["problem"]).groups()
        d[r["threads"], p, k or "x1", r["seed"]][r["tag"].split("_")[1]] = (min(q["time"], r["tl"]) if q["status"] == "optimal" else r["tl"], q["status"], q.get("nodes"))
        if q["status"] == "optimal": obj[p].append((q["objective"], k, r["tag"]))
def out(lab, S):
    by = collections.defaultdict(list)
    for (t, p, k, s), v in S: by[p].append(math.log((v["not"][0] + 10) / (v["def"][0] + 10)))
    v = [sum(x) / len(x) for x in by.values()]; g = random.Random(1)
    b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
    n = lambda a: sum(v[a][1] == "optimal" for _, v in S)
    print(f"{lab}: {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}] 問題 {len(v)}・組 {len(S)}、解けた数 {n('def')} → {n('not')}")
P = [(k, v) for k, v in sorted(d.items()) if len(v) == 2]
for t in sorted({k[0] for k, _ in P}):
    Q = [x for x in P if x[0][0] == t]
    for k in sorted({x[0][2] for x in Q}): out(f"{t}T {k}", [x for x in Q if x[0][2] == k])
    out(f"{t}T 全体", Q)
    for (_, p, k, s), v in sorted(Q, key=lambda x: (x[1]["not"][0] + 10) / (x[1]["def"][0] + 10)):
        r = (v["not"][0] + 10) / (v["def"][0] + 10)
        if abs(math.log(r)) > 0.1 or v["def"][1] != v["not"][1]: print(f"  {p} {k}: {v['def'][0]:.1f} → {v['not'][0]:.1f} 秒 ({r:.2f})、{v['def'][1]} → {v['not'][1]}、節 {v['def'][2]} → {v['not'][2]}")
for p, v in obj.items():
    a = [x[0] for x in v]
    if max(a) - min(a) > 1e-6 * max(1, abs(a[0])): print("目的値の食い違い", p, v)
