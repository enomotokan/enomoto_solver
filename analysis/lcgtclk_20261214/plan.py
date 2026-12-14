"""LCGTCLK=a (専用スレッドの区切りを木の手間の進みで止める試作) と既定の 4T の比べの分担表 (HEAD5 経由の利用者の決定、2026-12-14):
python analysis/lcgtclk_20261214/plan.py [shards.json]
→ 回すのは python analysis/earlyheur_20261213/run.py K analysis/lcgtclk_20261214/shards.json analysis/lcgtclk_20261214/res_sK.jsonl。
種 1・2。
- 腕: def (今の既定)、tca (ENOMOTO_MIP_LCGTCLK=a)。4T だけ。
- 分担 0・1: P58 (analysis/lcggain_20261208/p58.json) の種 1・種 2、60 秒 (1 分担 = 58 問 × 2 腕)。
- 分担 2〜: lcgproof の 19 問 (analysis/lcggain_20261208/picked.json) × 種 1・2、300 秒。1 分担 = 6 組 = 12 回 (約 1 時間)。
- 同じ (問題, 種) の 2 腕は同じ分担で続けて解く (同じ機械)。腕の順は組ごとに入れ替える。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
PROOF = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
CFGS = {"def_t4": {}, "tca_t4": {"ENOMOTO_MIP_LCGTCLK": "a"}}
arms = ["def", "tca"]
shs = []
for s in (1, 2):
    rows = []
    for j, p in enumerate(P58):
        r = (j + s) % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_t4", s, 60, "p58"])
    shs.append(rows)
pairs = [(p, s) for s in (1, 2) for p in PROOF]
for i in range(0, len(pairs), 6):
    rows = []
    for j, (p, s) in enumerate(pairs[i:i + 6]):
        r = (i + j) % 2
        for a in arms[r:] + arms[:r]:
            rows.append([p, f"{a}_t4", s, 300, "proof"])
    shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
