"""HYNORM の広げた計測の分担を作る: python plan.py <分担の数> → shards.json
問題 = lcgtree の 71 問 (lcgproof 19 + P50 + neos-957323・bnatt400) + rel240c で既定の 1T が 60〜600 秒の問題 (重なりを除く)。
見積り (1 回の秒): lcgtree の r3t1 (1T)・r4t4 (4T) で 60 秒未満で解けた時間、それ以外は 120 秒。足し 8 秒 (読み込み)。
問題ごとに def・norm × 種 1〜3 × {1T, 4T} の 12 回を同じ分担で回す (台の速さの違いが比に入らない)。見積りの大きい順に軽い分担へ入れる。"""
import json, sys, glob
from pathlib import Path
D = Path(__file__).resolve().parent
L = D.parent / "lcgtree_20261209"
P71 = "10teams,assign1-5-8,bnatt500,chromaticindex1024-7,chromaticindex512-7,glass-sc,mas74,mas76,mik-250-20-75-4,milo-v12-6-r2-40-1,misc07,neos-2978193-inde,neos-3555904-turama,neos5,neos859080,net12,noswot,ns1208400,wachplan,drayage-100-23,drayage-25-23,exp-1-500-5-5,h80x6320d,hypothyroid-k1,mc11,mzzv42z,neos-3083819-nubu,neos-827175,neos-860300,neos-911970,neos-960392,neos17,neos8,ns1116954,nu25-pr12,p200x1188c,physiciansched6-2,roll3000,sp150x300d,swath1,gen-ip002,gen-ip054,pk1,gr4x6,markshare_4_0,p0201,flugpl,dcmulti,gt2,khb05250,qnet1,rout,air03,blend2,fiber,qiu,30n20b8,binkar10_1,eil33-2,nw04,beavma,blp-ar98,ran14x18-disj-8,supportcase26,timtab1,bppc4-08,cvs16r128-89,neos-1456979,graph20-20-1rand,neos-957323,bnatt400".split(",")
rc = {}
for f in glob.glob(str(D.parent / "rel240c_20261204" / "res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] == "def_t1": rc[r["problem"]] = r["result"]
extra = sorted(p for p, r in rc.items() if r.get("status") == "optimal" and 60 <= r["time"] <= 600 and p not in P71)
probs = P71 + extra
est = {p: 0.0 for p in probs}
for nm in ("r3t1", "r4t4"):
    seen = {}
    for l in open(L / f"res_{nm}.jsonl"):
        r = json.loads(l)
        if r["cfg"] == "def": seen.setdefault(r["problem"], []).append(r["time"] if r["status"] == "optimal" else 120)
    for p in probs:
        t = sum(seen[p]) / len(seen[p]) if p in seen else 120
        est[p] += 6 * (t + 8)  # def・norm × 種 3
n = int(sys.argv[1])
sh = [[] for _ in range(n)]; load = [0.0] * n
for p in sorted(probs, key=lambda p: -est[p]):
    k = load.index(min(load)); sh[k].append(p); load[k] += est[p]
json.dump({"probs": probs, "extra": extra, "shards": sh, "est_h": [round(x / 3600, 2) for x in load]}, open(D / "shards.json", "w"), indent=1)
print(len(probs), "問 (追加", len(extra), ")", "見積り (時間)", [round(x / 3600, 2) for x in load])
