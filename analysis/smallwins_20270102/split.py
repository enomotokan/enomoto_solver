"""4 台への割り振り。python3 split.py → jobs3b_m{1..4}.json・jobs4_m{1..4}_t{1,4}.json
同じ問題の全部の腕・並びは同じ台。見込みの秒 (rel240g の既定の記録を 300 秒で切った平均。なければ 3a の既定、それもなければ 300) の合計が揃うように、重い順に、いちばん軽い台へ入れる。
段 3b: jobs3b.json の前の方 (1 台目が割る前から回している分。見込みで 80 分ぶん。実際は 64 分で止まる。はみ出して重なった分は割り当てられた台の結果を使う) に出る問題は 1 台目に置く。
段 4: 1T は当たる手だけの組に縮めて重なりを除く (M は 1T で働かないので落とす)。4T は 16 走の組をそのまま。どちらも既定 2 回を足す。
traininstance6 には H だけの腕も足す (README 4.7)。"""
import glob, json, random
import doe
T = {}
for f in glob.glob("../rel240g_20261228/res_*.jsonl"):
    for d in map(json.loads, open(f)):
        if d.get("solver") == "ours" and "time" in d: T.setdefault((d["problem"], d["th"]), []).append(min(300, d["time"]) if d["status"] in ("optimal", "infeasible") else 300)
D = {d["p"]: d for d in map(json.loads, open("path1.jsonl")) if d["arm"] == "def"}; hit = json.load(open("hit.json"))["hit"]
def est(p, t):
    for k in ((p, t), (p, 1)):
        if k in T: return sum(T[k]) / len(T[k]) + 1
    return (D[p]["r"] or {"time": 300})["time"] + 1
def share(cost, load):
    M = {}
    for p in sorted(cost, key=lambda p: (-cost[p], p)): m = min(load, key=lambda m: (load[m], m)); M[p] = m; load[m] += cost[p]
    return M
J = json.load(open("jobs3b.json")); c3 = {}; first = set(); s = 0
for p, q, a in J:
    c3[p] = c3.get(p, 0) + est(p, 1) * len(a)
    if s < 80 * 60: first.add(p); s += est(p, 1) * len(a)
load = {1: sum(c3[p] for p in first), 2: 0, 3: 0, 4: 0}; M3 = {**{p: 1 for p in first}, **share({p: c for p, c in c3.items() if p not in first}, load)}
print("段 3b 時間", {m: round(v / 3600, 1) for m, v in load.items()}, "1 台目に固定", len(first))
for m in load: json.dump([j for j in J if M3[j[0]] == m], open(f"jobs3b_m{m}.json", "w"))
P = sorted({p for p, _, a in J if p != "neos-5195221-niemur"}); red = lambda x, p: "".join(a for a in x if a != "M" and p in hit[a]) or "def"
A1 = {p: sorted({red(x, p) for x in doe.runs} | {"def"}) + ["def2"] for p in P}; A4 = doe.runs + ["def", "def2"]
c4 = {p: 2 * (len(A1[p]) * est(p, 1) + len(A4) * est(p, 4)) for p in P}; load = {m: 0 for m in load}; M4 = share(c4, load)
print("段 4 時間 (1T + 4T)", {m: round(v / 3600, 1) for m, v in load.items()}, "1T の走", 2 * sum(map(len, A1.values())), "4T の走", 2 * len(P) * len(A4))
for t, A in ((1, A1), (4, {p: A4 for p in P})):
    for m in load:
        K = [[p, q, A[p] + (["H"] if p == "traininstance6" else [])] for p in P if M4[p] == m for q in ("q33", "q34")]; random.Random(t * 10 + m).shuffle(K); json.dump(K, open(f"jobs4_m{m}_t{t}.json", "w"))
        print(f"  段 4 {t}T 台 {m}: 組 {len(K)} 走 {sum(len(k[2]) for k in K)} 見込み {sum(est(k[0], t) * len(k[2]) for k in K) / 3600:.1f} 時間")
json.dump(dict(s3b=M3, s4=M4), open("share.json", "w"), indent=0, sort_keys=True)
for m in load: print(f"台 {m} 3b:", " ".join(sorted(p for p in M3 if M3[p] == m)), "\n     4:", " ".join(sorted(p for p in M4 if M4[p] == m)))
