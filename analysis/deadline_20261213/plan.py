"""LINMIR_TICK (c-MIR と線形の解析の遡りの手間を LCG の時計に数える、既定) と前の形 (=0) の比べの分担表: python analysis/deadline_20261213/plan.py [shards.json]
→ 回すのは analysis/earlyheur_20261213/run.py K analysis/deadline_20261213/shards.json analysis/deadline_20261213/res_sK.jsonl。集計は analysis/earlyheur_20261213/summ.py --arms def,lm0 res_s*.jsonl。
- 腕: def (今の既定、LINMIR_TICK 入り)、lm0 (ENOMOTO_MIP_LINMIR_TICK=0、前の形)。
- 集合 p58: P58 (analysis/lcggain_20261208/p58.json) の 1T と 4T、種 1、60 秒。分担 0 (1T)・1 (4T) (1 分担 = 58 問 × 2 腕)。
- 集合 proof: lcgproof の 19 問 (analysis/lcggain_20261208/picked.json) の 1T と 4T、種 1、300 秒。分担 2〜 (1 分担 = 6 組 = 12 回、約 1 時間)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は組ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
PROOF = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"lm0_{t}"] = {"ENOMOTO_MIP_LINMIR_TICK": "0"}
    CFGS[f"def_{t}"] = {}
arms = ["def", "lm0"]
shs = []
for t in ("t1", "t4"):
    rows = []
    for j, p in enumerate(P58):
        r = j % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_{t}", 1, 60, "p58"])
    shs.append(rows)
pairs = [(p, t) for t in ("t1", "t4") for p in PROOF]
for i in range(0, len(pairs), 6):
    rows = []
    for j, (p, t) in enumerate(pairs[i:i + 6]):
        r = (i + j) % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_{t}", 1, 300, "proof"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
