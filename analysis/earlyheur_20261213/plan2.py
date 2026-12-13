"""木で LP 解からの軽いヒューリスティクス (SHIFT_HEURS) を回す比べの分担表: python analysis/earlyheur_20261213/plan2.py [shards2.json]
→ 回すのは run.py (python analysis/earlyheur_20261213/run.py K analysis/earlyheur_20261213/shards2.json analysis/earlyheur_20261213/res2_sK.jsonl)。
  集計は summ.py --arms sh1,def res2_s*.jsonl と summ.py --arms noinc,def res2_s*.jsonl。
- 腕: def (今の既定、ENOMOTO_MIP_SHIFT_HEURS=root と同じ。根だけ)、sh1 (ENOMOTO_MIP_SHIFT_HEURS=1、根と木のすべての節)、
  noinc (ENOMOTO_MIP_SHIFT_HEURS=noinc、根と、木では暫定解がない間だけ)。EARLYHEUR は付けない。
- 集合 p58: P58 の 1T と 4T、種 1、60 秒。1T・4T それぞれ 2 分担 (29 問 × 3 腕 = 87 回、約 1.5 時間)。分担 0・1 (1T)、2・3 (4T)。
- 集合 proof: lcgproof の 19 問の 1T と 4T、種 1、300 秒。分担 4〜 (1 分担 = 4 組 = 12 回、約 1 時間)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は組ごとにずらす。
- build は作ったときのチェックアウトの HEAD (71fb96fbe の noinc を含むこと)。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
PROOF = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"def_{t}"] = {}
    CFGS[f"sh1_{t}"] = {"ENOMOTO_MIP_SHIFT_HEURS": "1"}
    CFGS[f"noinc_{t}"] = {"ENOMOTO_MIP_SHIFT_HEURS": "noinc"}
arms = ["def", "sh1", "noinc"]
def rot(j):
    r = j % 3
    return arms[r:] + arms[:r]
shs = []
for t in ("t1", "t4"):
    for h in range(2):
        rows = []
        for j, p in enumerate(P58):
            if j % 2 != h: continue
            for a in rot(j):
                rows.append([p, f"{a}_{t}", 1, 60, "p58"])
        shs.append(rows)
pairs = [(p, t) for t in ("t1", "t4") for p in PROOF]
for i in range(0, len(pairs), 4):
    rows = []
    for j, (p, t) in enumerate(pairs[i:i + 4]):
        for a in rot(i + j):
            rows.append([p, f"{a}_{t}", 1, 300, "proof"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
ok = subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", "71fb96fbe", "HEAD"]).returncode == 0
if not ok:
    sys.exit(f"HEAD {build} が 71fb96fbe (SHIFT_HEURS の noinc) を含まない")
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards2.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
