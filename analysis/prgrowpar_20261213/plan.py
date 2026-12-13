"""PRGROW を 4T の並列の試作 (PRBPAR・PARHOLD・PARLCG、analysis/parlcg_20261213) と組んだ比べの分担表 (親 HEAD5 の依頼):
python analysis/prgrowpar_20261213/plan.py [shards.json] → 回すのは run.py (analysis/prgrow_20261213/run.py の写し)、集計は summ.py。
- 腕 (どれも 4T):
  def (今の既定)、hold (PRBPAR=1 PARHOLD=pr)、holdpg (hold + PRGROW=1)、par (hold + PARLCG=p)、parpg (par + PRGROW=1)。
  PARLCG を除いた組 hold は HJZ2 の勧め (PARLCG=p は plan2 で何も閉じず、bnatt400・noswot を遅くした)。
- PARLCG=p は 7cca74c644 より前の版では traininstance2 で落ちるので、それ以降の版で回す。
- 集合 p58: P58 (analysis/lcggain_20261208/p58.json)、種 1、60 秒。分担 0・1 (29 問ずつ × 5 腕)。
- 集合 proof: lcgproof の 19 問 (analysis/lcggain_20261208/picked.json)、種 1、300 秒。分担 2〜 (1 分担 = 3 問 × 5 腕)。
- 同じ問題の腕は続けて解く。腕の順は問題ごとにずらす。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
PROOF = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
HOLD = {"ENOMOTO_MIP_PRBPAR": "1", "ENOMOTO_MIP_PARHOLD": "pr"}
PAR = {**HOLD, "ENOMOTO_MIP_PARLCG": "p"}
PG = {"ENOMOTO_MIP_PRGROW": "1"}
CFGS = {"def_t4": {}, "hold_t4": HOLD, "holdpg_t4": {**HOLD, **PG}, "par_t4": PAR, "parpg_t4": {**PAR, **PG}}
arms = list(CFGS)


def rows_of(probs, tl, g, off):
    rows = []
    for j, p in enumerate(probs):
        r = (off + j) % len(arms)
        for a in arms[r:] + arms[:r]:
            rows.append([p, a, 1, tl, g])
    return rows


shs = [rows_of(P58[:29], 60, "p58", 0), rows_of(P58[29:], 60, "p58", 29)]
for i in range(0, len(PROOF), 3):
    shs.append(rows_of(PROOF[i:i + 3], 300, "proof", i))
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
