"""6 版目 (DET1T の w: LINLEARN の門と溜めの時間を手間で数える) の確かめの分担表: python analysis/det1t_20261208/plan2.py shards6.json [腕の組]
- 腕の組 `w7` (7 版目、区間ごとの重さを掛けた w の確かめ。shards7.json): new = ENOMOTO_MIP_DET1T=onilkw、old = 今の既定 (onilk)、nolin は同じ。
→ 回すのは run.py (分担 K を 2 時間の窓 1 つずつ)。集計は summ5.py。
- 腕: new (新しい既定 = DET1T onilkw、5 版目の重み)、old (直し前 = LINLEARN を merge した直後の既定: DET1T=onilk、tight 2.087・lin 0)、
  nolin (ENOMOTO_MIP_LINLEARN=0、4T だけ。LINLEARN の速さを見る)。
- 問題: P58 (analysis/lcggain_20261208/p58.json)。60 秒 (集合 p58)。
- 分担 0: 1T 種 1、分担 1: 1T 種 2 (new・old、各 116 回)。分担 2: 4T 種 1、分担 3: 4T 種 2 (new・old・nolin、各 174 回)。
- 同じ (問題, スレッド数, 種) の腕は続けて解く (同じ機械)。腕の順は組ごとに回す。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
OLD = {"ENOMOTO_MIP_DET1T": "onilk", "ENOMOTO_T_TICKS_W_LX_TIGHT": "2.087", "ENOMOTO_T_TICKS_W_LX_LIN": "0"}
NEW = {}
if len(sys.argv) > 2 and sys.argv[2] == "w7":
    NEW, OLD = {"ENOMOTO_MIP_DET1T": "onilkw"}, {}
CFGS = {"new_t1": NEW, "old_t1": OLD, "new_t4": NEW, "old_t4": OLD, "nolin_t4": {"ENOMOTO_MIP_LINLEARN": "0"}}
shs = []
for th, arms in (("t1", ["new", "old"]), ("t4", ["new", "old", "nolin"])):
    for s in (1, 2):
        rows = []
        for i, p in enumerate(P58):
            r = i % len(arms)
            for a in arms[r:] + arms[:r]:
                rows.append([p, f"{a}_{th}", s, 60, "p58"])
        shs.append(rows)
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(D / sys.argv[1]).write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": shs}, ensure_ascii=False, indent=0))
print(len(P58), "問、", [len(x) for x in shs], "回、build", build)
