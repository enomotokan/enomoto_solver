"""問題ごとに、種をまたいだ B / A の比を (秒+10)・ノード数・ノード/秒に分けて出す: python3 slow.py 結果.jsonl ... 。
種で引き直す bootstrap の 95% 区間。時間切れは制限の秒 (その組のノード数は途中の数なので、ノード数の比は両方解けた組だけ、ノード/秒は全部の組)。"""
import json, math, random, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f): r = json.loads(l); R[r["problem"], r["seed"], r["tag"]] = r
def ci(v):
    if not v: return "-"
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(10000))
    return f"{math.exp(sum(v)/len(v)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9749]):.3f}] ({len(v)})"
ref = "A"
for p in dict.fromkeys(k[0] for k in R):
    for t in sorted({k[2] for k in R if k[0] == p} - {ref}):
        T, N, S, raw = [], [], [], []
        for s in sorted({k[1] for k in R if k[0] == p}):
            if (p, s, ref) not in R or (p, s, t) not in R: continue
            a, b = R[p, s, ref]["result"], R[p, s, t]["result"]; oa, ob = a["status"] == "optimal", b["status"] == "optimal"
            ta, tb = min(a["time"], 300) if oa else 300, min(b["time"], 300) if ob else 300
            T.append(math.log((tb + 10) / (ta + 10)))
            if oa and ob and a["nodes"] and b["nodes"]: N.append(math.log(b["nodes"] / a["nodes"]))
            if a["nodes"] > 1000 and b["nodes"] > 1000: S.append(math.log(b["nodes"] / b["time"] / (a["nodes"] / a["time"])))
            raw.append(f"s{s} {ta:.0f}{'' if oa else '*'}→{tb:.0f}{'' if ob else '*'} ({a['nodes']}→{b['nodes']})")
        print(f"{p} {t}/{ref}: 秒+10 {ci(T)}  ノード数 {ci(N)}  ノード/秒 {ci(S)}\n    " + "、".join(raw))
