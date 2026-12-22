"""ROWKEEP の比べ、段 b の分担表: python analysis/rowkeep_20261222/plan_b.py [N] → shards_b.json。回すのは (作業木の根で)
  python analysis/rowkeep_20261222/run.py K analysis/rowkeep_20261222/shards_b.json analysis/rowkeep_20261222/res_bK.jsonl
- HEAD5 の依頼 (2026-12-22): 形 t (戻して次の LP で張り付いたときに「戻った」と数える。ENOMOTO_MIP_ROWKEEP=1 で入る) を広い問題で測る。
  - 段 a の 13 問 (gaula は 900 秒で TRGCUT なし・あり) は t の腕 (rkt) だけ。def・off3 は段 a の結果 (版 90d73c851) を使う。
  - sct2・csched008・tr12-30 は def と rkt の 2 腕。
  - 1T・種 1〜3・600 秒。
- 同じ (問題, 種) の腕は続けて解き、腕の順は (問題, 種) ごとにずらす。N 分担 (既定 2) に、過去の既定の 600 秒の結果
  (analysis/*/res*.jsonl の中央値) から見積もった秒でそろえて分ける。build は作業木の HEAD。"""
import collections, glob, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
N = int(sys.argv[1]) if len(sys.argv) > 1 else 2
RKT = {"ENOMOTO_MIP_ROWKEEP": "1"}
CFGS = {"def_t1": {}, "rkt_t1": RKT, "rktg_t1": {**RKT, "ENOMOTO_MIP_TRGCUT": "1"}}
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
OLD = ["neos-911970", "neos6", "sp98ir", "k16x240b", "bienst2", "neos-3627168-kasai", "binkar10_1", "neos5", "markshare_4_0", "pk1", "mas76", "misc07"]
NEW = ["sct2", "csched008", "tr12-30"]
seen = collections.defaultdict(list)
for f in glob.glob(str(WT / "analysis/*/res*.jsonl")):
    for l in open(f):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if d.get("problem") not in OLD + NEW or d.get("tl") != 600 or str(d.get("cfg", "")) not in ("def_t1", "def"):
            continue
        t = (d.get("result") or {}).get("time")
        if isinstance(t, (int, float)):
            seen[d["problem"]].append(min(t, 600.0))
def est(p):
    v = sorted(seen.get(p, []))
    return v[len(v) // 2] if v else 600.0
groups = []
i = 0
for p in OLD:
    for s in (1, 2, 3):
        groups.append((est(p) + 10, [[p, "rkt_t1", s, 600, "rkb"]]))
for s in (1, 2, 3):
    for c in ("rkt_t1", "rktg_t1"):
        groups.append((900 + 10, [["neos-3530905-gaula", c, s, 900, "rkb"]]))
for p in NEW:
    for s in (1, 2, 3):
        arms = ["def_t1", "rkt_t1"] if i % 2 == 0 else ["rkt_t1", "def_t1"]; i += 1
        groups.append((2 * est(p) + 20, [[p, a, s, 600, "rkb"] for a in arms]))
groups.sort(key=lambda x: -x[0])
shs = [[] for _ in range(N)]; load = [0.0] * N
for e, rows in groups:
    k = min(range(N), key=lambda j: load[j])
    shs[k] += rows; load[k] += e
(D / "shards_b.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "est_hours": [round(x / 3600, 2) for x in load], "shards": shs}, ensure_ascii=False, indent=1))
print(build, [len(s) for s in shs], [round(x / 3600, 2) for x in load], {p: est(p) for p in OLD + NEW})
