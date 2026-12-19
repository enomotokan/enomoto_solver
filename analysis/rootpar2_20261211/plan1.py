"""ROOTPAR2 の段 1 (既定と w の比べ) の分担表 shards1.json: python analysis/rootpar2_20261211/plan1.py <build> <分担の数>
- 仕事: P58 (analysis/cbcimpl_20261029/probs.py) の 4T × 種 1〜3 × 60 秒と、lcgproof 19 問の 4T × 種 1・2 × 300 秒。腕は def と w (ENOMOTO_MIP_ROOTPAR2=w)。
- 同じ (問題, 種) の 2 腕は同じ分担で続けて回す (腕の順は組の通し番号でずらす)。見積りは analysis/parscale_20261211 の def_t4 の実時間の平均、LPT。"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
LCGP = [r["problem"] for r in json.loads((D.parent / "lcgproof_20261207/picked.json").read_text())["picked"]]
build, n = sys.argv[1], int(sys.argv[2])
W = defaultdict(list)
for f in sorted((D.parent / "parscale_20261211").glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        r = json.loads(l)
        if r["cfg"] == "def_t4" and r.get("wall"):
            W[r["problem"]].append(r["wall"])
est = lambda p, tl: (sum(W[p]) / len(W[p])) if W[p] else tl + 3
CF = ["def", "w"]
units = []
i = 0
for ps, seeds, tl, st in [(_p58.PROBS, (1, 2, 3), 60, "p58"), (LCGP, (1, 2), 300, "lcgproof")]:
    for p in ps:
        for s in seeds:
            cf = CF[i % 2:] + CF[:i % 2]; i += 1
            units.append((2 * est(p, tl), [[p, f"{c}_t4", s, tl, st] for c in cf]))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(n)]; load = [0.0] * n
for w, runs in units:
    k = min(range(n), key=lambda j: load[j])
    sh[k] += runs; load[k] += w
cfgs = {"def_t4": {}, "w_t4": {"ENOMOTO_MIP_ROOTPAR2": "w"}}
(D / "shards1.json").write_text(json.dumps({"build": build, "cfgs": cfgs, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load])
