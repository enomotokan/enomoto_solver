"""分担表を作る: python plan.py 段 分担の数 → shards.json (段 1) / shards2.json (段 2)。
- 段 1: 問題 (P1) × 種 1〜3 × {old_t1, new_t1}、上限 600 秒。同じ (問題, 種) の old と new は同じ分担で続けて回す (組)。
- 段 2: 段 1 で差が種をまたいで出た問題 (P2、README に書く) × 種 1〜3 × {new_t1, new-<外すもの>_t1 …}。同じ (問題, 種) の回は同じ分担。
- 見積り: analysis/newold_20261129 の old_t1・new_t1 の wall (種 1)。組を見積りの大きい順に、いちばん軽い分担へ (LPT)。"""
import glob, json, sys
from pathlib import Path
from cfg import CFGS
D = Path(__file__).resolve().parent
stage, K = int(sys.argv[1]), int(sys.argv[2])
P1 = ["ns1208400", "neos-933966", "pg5_34", "traininstance6", "mushroom-best", "rococoC10-001000", "fast0507", "dano3_5", "neos-1456979",
      "swath3", "n2seq36q", "qap10", "rail507", "neos-3627168-kasai"]
P2 = json.loads((D / "p2.json").read_text()) if stage == 2 else []
W = {}
for f in glob.glob(str(D.parent / "newold_20261129" / "res_s*.jsonl")):
    for l in open(f):
        if l.strip():
            r = json.loads(l)
            if r["cfg"] in ("old_t1", "new_t1"): W[(r["problem"], r["cfg"])] = r["wall"]
units = []
for p in (P1 if stage == 1 else P2):
    cf = ["old_t1", "new_t1"] if stage == 1 else [c for c in CFGS if c.startswith("new-")]
    for s in (1, 2, 3):
        w = sum(W.get((p, c if stage == 1 else "new_t1"), 630) for c in cf)
        units.append((w, [[p, c, s, 600] for c in (cf if s % 2 else cf[::-1])]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: load[j]); sh[k] += runs; load[k] += w
out = D / ("shards.json" if stage == 1 else "shards2.json")
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, open(out, "w"))
print(f"段 {stage}: {K} 分担、{sum(len(s) for s in sh)} 回、見積り (時間) {[round(x / 3600, 2) for x in load]}")
