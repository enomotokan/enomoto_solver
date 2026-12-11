"""ROOTPAR2 の段 0 (根の段の CPU の内訳) の分担表 shards0.json: python analysis/rootpar2_20261211/plan0.py <build> <分担の数>
- 仕事: P58 (60 秒) と lcgproof 19 問 (300 秒) の 4T × 種 1、既定だけ。診断 ENOMOTO_MIP_ROOTCPU_DIAG で根の段の CPU を数える (解き方は変えない)。
- 見積りは analysis/parscale_20261211 の def_t4 の実時間 (同じ問題の平均)。LPT。"""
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
units = [((sum(W[p]) / len(W[p])) if W[p] else 63, [[p, "def_t4", 1, 60, "p58"]]) for p in _p58.PROBS]
units += [((sum(W[p]) / len(W[p])) if W[p] else 303, [[p, "def_t4", 1, 300, "lcgproof"]]) for p in LCGP]
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(n)]; load = [0.0] * n
for w, runs in units:
    k = min(range(n), key=lambda j: load[j])
    sh[k] += runs; load[k] += w
(D / "shards0.json").write_text(json.dumps({"build": build, "cfgs": {"def_t4": {}}, "shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, ensure_ascii=False, indent=1))
print(sum(len(s) for s in sh), "回, 見積り (時間):", [round(x / 3600, 2) for x in load])
