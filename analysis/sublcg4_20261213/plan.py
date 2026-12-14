"""SUBLCG の推論だけの形 (文字 `p`) の比べの分担表: python analysis/sublcg4_20261213/plan.py [shards.json]
→ 回すのは run.py (分担 K ずつ)。集計は analysis/primalset_20261211/summ.py (集合 ps) と P58 の時間比。
- 腕: def (今の既定)、slc (ENOMOTO_MIP_SUBLCG=1、探索と修理つきの今の形)、slp (ENOMOTO_MIP_SUBLCG=xp、推論だけの形を共通の入口を通る全部のサブ MIP に)。
  どの組も ENOMOTO_MIP_SUBMIP_STAT=1 (ヒューリスティクスごとのサブ MIP の数え。振る舞いは変えない)。
- 集合 ps: 解探しの組 (analysis/primalset_20261211/problems.json) の 56 問、4T、600 秒。1 分担 = 4 組 × 3 腕 = 12 回 (約 2 時間)。
- 集合 p58: P58 (analysis/lcggain_20261208/p58.json) の 1T と 4T、60 秒。1 分担 = 29 問 × 3 腕 (約 1.5 時間)。
- 種ごとにまとめて並べる: 分担 0〜17 が種 1 (ps 0〜13、p58 14〜17)、18〜35 が種 2。台の時間に合わせて種 1 から順に回す。
- 同じ (問題, スレッド数, 種) の腕は同じ分担で続けて解く (同じ機械)。腕の順は組ごとにずらす。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PS = json.loads((WT / "analysis/primalset_20261211/problems.json").read_text())
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
CFGS = {}
for t in ("t1", "t4"):
    CFGS[f"def_{t}"] = {"ENOMOTO_MIP_SUBMIP_STAT": "1"}
    CFGS[f"slc_{t}"] = {"ENOMOTO_MIP_SUBLCG": "1", "ENOMOTO_MIP_SUBMIP_STAT": "1"}
    CFGS[f"slp_{t}"] = {"ENOMOTO_MIP_SUBLCG": "xp", "ENOMOTO_MIP_SUBMIP_STAT": "1"}
arms = ["def", "slc", "slp"]


def rot(j):
    r = j % 3
    return arms[r:] + arms[:r]


shs = []
for s in (1, 2):
    for i in range(0, len(PS), 4):
        shs.append([[p, f"{a}_t4", s, 600, "ps"] for j, p in enumerate(PS[i:i + 4], i) for a in rot(j + s)])
    for t in ("t1", "t4"):
        for h in (0, 1):
            part = P58[h * 29:(h + 1) * 29]
            shs.append([[p, f"{a}_{t}", s, 60, "p58"] for j, p in enumerate(part, h * 29) for a in rot(j + s)])
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "shards.json"
out.write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=1))
print(out, build, len(shs), [len(s) for s in shs])
