"""ROWKEEP の比べの分担表: python analysis/rowkeep_20261222/plan.py [N] → shards_a.json。回すのは (作業木の根で)
  python analysis/rowkeep_20261222/run.py K analysis/rowkeep_20261222/shards_a.json analysis/rowkeep_20261222/res_aK.jsonl
- 腕 (HEAD5 の依頼 2026-12-22):
  - def: 今の既定 (年齢の上限・NODEROWS_ADAPT r0k23pu・TREEROWS abc)
  - off3: 3 つを全部切った形 (ENOMOTO_MIP_NODEROWS_ADAPT=0、ENOMOTO_MIP_TREEROWS=bc (a を切る)、年齢の上限を外す
    (ENOMOTO_T_MIP_CUT_AGE_PER_ROW=0 と ENOMOTO_T_MIP_CUT_AGE_LIMIT=1000000000))
  - rk: ENOMOTO_MIP_ROWKEEP=1 (3 つの判定を止めて、まとめた形だけにする)
  - gaula だけ、それぞれに ENOMOTO_MIP_TRGCUT=1 を足した腕 (名前に g) も、900 秒で回す。
- 問題 (1T・種 1〜3・600 秒): neos-911970・neos6・sp98ir・k16x240b・bienst2・neos-3627168-kasai・binkar10_1・neos5・markshare_4_0・
  pk1・mas76・misc07。gaula は 900 秒。
- 同じ (問題, 種) の腕は続けて解き、腕の順は (問題, 種) ごとにずらす。N 分担 (既定 3) に、過去の既定の 600 秒の結果
  (analysis/*/res*.jsonl の中央値) から見積もった秒でそろえて分ける。
- build は作業木の HEAD (試作を入れた先端)。"""
import collections, glob, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
OFF3 = {"ENOMOTO_MIP_NODEROWS_ADAPT": "0", "ENOMOTO_MIP_TREEROWS": "bc", "ENOMOTO_T_MIP_CUT_AGE_PER_ROW": "0", "ENOMOTO_T_MIP_CUT_AGE_LIMIT": "1000000000"}
ARMENV = {"def": {}, "off3": OFF3, "rk": {"ENOMOTO_MIP_ROWKEEP": "1"}}
CFGS = {}
for a, e in ARMENV.items():
    CFGS[f"{a}_t1"] = e
    CFGS[f"{a}g_t1"] = {**e, "ENOMOTO_MIP_TRGCUT": "1"}
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
PROBS = ["neos-911970", "neos6", "sp98ir", "k16x240b", "bienst2", "neos-3627168-kasai", "binkar10_1", "neos5", "markshare_4_0", "pk1", "mas76", "misc07"]
seen = collections.defaultdict(list)
for f in glob.glob(str(WT / "analysis/*/res*.jsonl")):
    for l in open(f):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if d.get("problem") not in PROBS or d.get("tl") != 600 or str(d.get("cfg", "")) not in ("def_t1", "def"):
            continue
        t = (d.get("result") or {}).get("time")
        if isinstance(t, (int, float)):
            seen[d["problem"]].append(min(t, 600.0))
def est(p):
    v = sorted(seen.get(p, []))
    return v[len(v) // 2] if v else 600.0
arms = list(ARMENV)
groups = []
i = 0
for p in PROBS:
    for s in (1, 2, 3):
        r = i % 3; i += 1
        groups.append((3 * est(p) + 30, [[p, f"{a}_t1", s, 600, "rk"] for a in arms[r:] + arms[:r]]))
for s in (1, 2, 3):
    for suf in ("", "g"):
        r = i % 3; i += 1
        groups.append((3 * 900 + 30, [["neos-3530905-gaula", f"{a}{suf}_t1", s, 900, "rk"] for a in arms[r:] + arms[:r]]))
groups.sort(key=lambda x: -x[0])
shs = [[] for _ in range(N)]; load = [0.0] * N
for e, rows in groups:
    k = min(range(N), key=lambda j: load[j])
    shs[k] += rows; load[k] += e
(D / "shards_a.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "est_hours": [round(x / 3600, 2) for x in load], "shards": shs}, ensure_ascii=False, indent=1))
print(build, [len(s) for s in shs], [round(x / 3600, 2) for x in load], {p: est(p) for p in PROBS})
