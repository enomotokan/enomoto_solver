"""PRBSIMPLE=fn (c を外す) と今の既定 (fcn) の比べの分担表: python analysis/slow240e_20261219/plan.py [N] [shards.json]
(HEAD5 の依頼 2026-12-19、top3.md の案 1 の確かめ。既定の変更は利用者が決めるので、ここでは測るだけ)
→ 回すのは analysis/earlyheur_20261213/run.py K analysis/slow240e_20261219/shards.json analysis/slow240e_20261219/res_sK.jsonl。
  集計は analysis/earlyheur_20261213/summ.py --arms def,fn res_s*.jsonl。
- 腕: def (今の既定 PRBSIMPLE=fcn)、fn (ENOMOTO_MIP_PRBSIMPLE=fn)。
- 問題: P58 (analysis/lcggain_20261208/p58.json) と lcgproof の 19 問 (analysis/lcggain_20261208/picked.json) の和 69 問 (重なり 8 問は 1 回)。
  集合の印は p58 / proof (両方に入る問題は p58)。
- 1T と 4T、種 1・2、600 秒。同じ (問題, スレッド数, 種) の 2 腕は続けて解く (同じ機械)。腕の順は組ごとに入れ替える。
- N 分担 (既定 8) に、過去の def の 600 秒の結果 (analysis/*/res*.jsonl の中央値) から見積もった秒でそろえて分ける (重い組から軽い分担へ)。"""
import collections, glob, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
PROOF = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = [(p, "p58") for p in P58] + [(p, "proof") for p in PROOF if p not in P58]
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"def_{t}"] = {}
    CFGS[f"fn_{t}"] = {"ENOMOTO_MIP_PRBSIMPLE": "fn"}
# 見積り: 過去の def の 600 秒の結果の中央値 (なければ 600)
seen = collections.defaultdict(list)
names = {p for p, _ in PROBS}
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
arms = ["def", "fn"]
groups = []
i = 0
for t in ("t1", "t4"):
    for seed in (1, 2):
        for p, g in PROBS:
            r = i % 2; i += 1
            rows = [[p, f"{a}_{t}", seed, 600, g] for a in arms[r:] + arms[:r]]
            groups.append((2 * est(p, t) + 20, rows))
groups.sort(key=lambda x: -x[0])
shs = [[] for _ in range(N)]; load = [0.0] * N
for e, rows in groups:
    k = min(range(N), key=lambda j: load[j])
    shs[k] += rows; load[k] += e
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "est_hours": [round(x / 3600, 2) for x in load], "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs], [round(x / 3600, 2) for x in load])
