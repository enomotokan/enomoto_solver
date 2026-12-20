"""TCUTPROMO (木の LP で張り付き続ける大域のカットの行を捨てない行に格上げする試作) の比べの分担表: python analysis/tcutpromo_20261220/plan.py
[N] [作る表] → shards_a.json (4 腕 × 4 問)・shards_a2.json (足した 2 腕 × 4 問)・shards_b.json (P58) を作る。回すのは (作業木の根で)
  python analysis/tcutpromo_20261220/run.py K analysis/tcutpromo_20261220/shards_a.json analysis/tcutpromo_20261220/res_aK.jsonl
  python analysis/tcutpromo_20261220/run.py K analysis/tcutpromo_20261220/shards_b.json analysis/tcutpromo_20261220/res_bK.jsonl
- 腕: def (新しい既定)、rrc (ENOMOTO_MIP_ROOTRECUT=1)、tcp (ENOMOTO_MIP_TCUTPROMO=1)、both (両方)。
- A: HEAD5 の指定の 4 問 (gaula・supportcase20・umts・k16x240b) を 4 腕で、1T・種 1・600 秒。分担 0 (Ewwj) が gaula・supportcase20、
  分担 1 (Gzxc) が umts・k16x240b。同じ問題の 4 腕は続けて解き、腕の順は問題ごとにずらす。
- B: P58 (analysis/lcggain_20261208/p58.json) を def と tcp で、1T と 4T、種 1、600 秒。N 分担 (既定 3: Ewwj・Gzxc・FcsJ) に、
  過去の def の 600 秒の結果 (analysis/*/res*.jsonl の中央値) から見積もった秒でそろえて分ける (analysis/rootrecut_20261220/plan.py と同じ)。
- build は作業木の HEAD (試作を入れた先端)。"""
import collections, glob, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3
# 作る表 (a: shards_a.json、2: shards_a2.json、b: shards_b.json)。既に配った表を作り直さないように選ぶ
MODE = sys.argv[2] if len(sys.argv) > 2 else "a2b"
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
ARMENV = {"def": {}, "rrc": {"ENOMOTO_MIP_ROOTRECUT": "1"}, "tcp": {"ENOMOTO_MIP_TCUTPROMO": "1"},
          "both": {"ENOMOTO_MIP_ROOTRECUT": "1", "ENOMOTO_MIP_TCUTPROMO": "1"},
          "tcp2": {"ENOMOTO_MIP_TCUTPROMO": "2"}, "both2": {"ENOMOTO_MIP_ROOTRECUT": "1", "ENOMOTO_MIP_TCUTPROMO": "2"}}
CFGS = {f"{a}_{t}": e for t in ("t1", "t4") for a, e in ARMENV.items()}
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()

# A
arms = ["def", "rrc", "tcp", "both"]
sha = [[], []]
for i, p in enumerate(["neos-3530905-gaula", "supportcase20", "umts", "k16x240b"]):
    sha[i // 2] += [[p, f"{a}_t1", 1, 600, "four"] for a in arms[i % 4:] + arms[:i % 4]]
if "a" in MODE:
    (D / "shards_a.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": sha}, ensure_ascii=False, indent=1))
# A2 (HEAD5 の依頼で足した腕): tcp2 (TCUTPROMO=2、LP から外れていたノードも数える) と both2 (rrc + tcp2) を同じ 4 問・同じ分担で
sha2 = [[], []]
for i, p in enumerate(["neos-3530905-gaula", "supportcase20", "umts", "k16x240b"]):
    sha2[i // 2] += [[p, f"{a}_t1", 1, 600, "four"] for a in (["tcp2", "both2"] if i % 2 == 0 else ["both2", "tcp2"])]
if "2" in MODE:
    (D / "shards_a2.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": sha2}, ensure_ascii=False, indent=1))

# B
seen = collections.defaultdict(list)
names = set(P58)
for f in glob.glob(str(WT / "analysis/*/res*.jsonl")):
    for l in open(f):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if d.get("problem") not in names or d.get("tl") != 600 or not str(d.get("cfg", "")).startswith("def"):
            continue
        t = (d.get("result") or {}).get("time")
        if isinstance(t, (int, float)):
            seen[(d["problem"], "t4" if d["cfg"].endswith("t4") else "t1")].append(min(t, 600.0))
def est(p, t):
    v = sorted(seen.get((p, t), []))
    return v[len(v) // 2] if v else 600.0
arms = ["def", "tcp"]
groups = []
i = 0
for t in ("t1", "t4"):
    for p in P58:
        r = i % 2; i += 1
        rows = [[p, f"{a}_{t}", 1, 600, "p58"] for a in arms[r:] + arms[:r]]
        groups.append((2 * est(p, t) + 20, rows))
groups.sort(key=lambda x: -x[0])
shs = [[] for _ in range(N)]; load = [0.0] * N
for e, rows in groups:
    k = min(range(N), key=lambda j: load[j])
    shs[k] += rows; load[k] += e
if "b" in MODE:
    (D / "shards_b.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "est_hours": [round(x / 3600, 2) for x in load], "shards": shs}, ensure_ascii=False, indent=1))
print(build, MODE, "A", [len(s) for s in sha], "A2", [len(s) for s in sha2], "B", [len(s) for s in shs], [round(x / 3600, 2) for x in load])
