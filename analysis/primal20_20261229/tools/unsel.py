"""HEURSHARE の選んでいない 24 問を引く。母集団: rel240g の 4T・元の並び・当方の走 (1e-4) が 300 秒で最適に届いていない問題。
除く: このフォルダーの 20 問 (E5・HEURSHARE の 8 問と 50v-10 を含む) と P58。既知の最良 (solu.json) がない問題・不能の問題も除く。
リポジトリの根から: python3 unsel.py P58の一覧 → unsel24.json"""
import json, glob, random, sys
B = "analysis/rel240g_20261228/"; R = {}
for f in sorted(glob.glob(B + "res_s?.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["th"] == 4 and r["perm"] == 0 and r["solver"] == "ours" and r["gap"] == 1e-4: R.setdefault(r["problem"], r)
S = json.load(open(B + "solu.json"))
T20 = "proteindesign122trx11p8 neos-2746589-doon neos-3216931-puriri brazil3 nexp-150-20-8-5 supportcase19 neos-848589 buildingenergy square41 rail02 rail01 50v-10 leo2 sing326 ns1644855 ns1952667 radiationm18-12-05 neos-1354092 supportcase12 cryptanalysiskb128n5obj16".split()
P58 = open(sys.argv[1]).read().split()
U = sorted(p for p, r in R.items() if not (r["status"] == "optimal" and r["time"] <= 300) and r["status"] != "infeasible")
V = [p for p in U if p not in T20 and p not in P58 and S.get(p, {}).get("value") is not None]
D = sorted(random.Random(20261229).sample(V, 24))
json.dump(D, open("analysis/primal20_20261229/unsel24.json", "w"), indent=0)
print("走", len(R), "300 秒で未決着", len(U), "母集団", len(V), "除いた (既知の値なし)", [p for p in U if S.get(p, {}).get("value") is None])
for p in D: r = R[p]; print(p, r["status"], r["objective"], S[p], r["time"], r["rss_mb"])
