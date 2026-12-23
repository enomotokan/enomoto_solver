"""塊ごとの重みの和: python3 analysis/gapnow_20261223/clusters.py → clusters.md (summ.md・deep.md の値を読む。割り当ては README 4 節)"""
import re
from pathlib import Path
D = Path(__file__).resolve().parent
C = {"A 解探し (根とその後のサブ MIP の力)": "neos-3118745-obra neos-555424 neos-941313 neos-738098 neos-4805882-barwon neos-3530903-gauja uccase8 map14860-20 neos6 map18 neos-555343 eilC76-2 neos-3530905-gaula",
     "B1 根のカット: 既存の zerohalf で閉じる": "n2seq36f comp08-2idx",
     "B2 根のカット: 候補が早く枯れる・再スタートに届かない": "neos-595904 berlin neos-633273 brasil neos-5051588-culgoa neos2",
     "C 根の前と根の時間の止め方": "neos-4359986-taipa neos-820879 neos-807639 maritime-jg3d9 misc04inf nursesched-medium04 nursesched-sprint-late03 neos-780889 nursesched-sprint-hidden09 neos-850681",
     "D 証明の木 (1 つの直しにまとまらない)": "neos-859770 ci-s4 pigeon-13 neos-933562 neos-1396125 bienst1 mkc1 railway_8_1_0 mc8"}
def rows(f):
    for l in open(D / f):
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if len(c) > 8: yield c
S = {c[0]: c for c in rows("summ.md") if re.fullmatch(r"\d+\.\d+", c[1])}
F = {c[0]: (float(c[-2]), float(c[-1])) for c in rows("deep.md") if re.fullmatch(r"-?[\d.]+", c[-1])}
used = [p for v in C.values() for p in v.split()]
assert sorted(used) == sorted(S), set(used) ^ set(S)
tot = sum(float(c[1]) for c in S.values())
o = ["| 塊 | 数 | 重みの和 | 割合 | 最適値を見つける遅れの和 秒 | その後の証明の遅れの和 秒 | 問題 (重み、当方/HiGHS の秒) |", "|---|---|---|---|---|---|---|"]
for k, v in C.items():
    ps = sorted(v.split(), key=lambda p: -float(S[p][1])); w = sum(float(S[p][1]) for p in ps)
    miss = [p for p in ps if p not in F]
    if miss: print("deep に無い", miss)
    o.append(f"| {k} | {len(ps)} | {w:.2f} | {w/tot:.0%} | {sum(F.get(p,(0,0))[0] for p in ps):.0f} | {sum(F.get(p,(0,0))[1] for p in ps):.0f} | " + "、".join(f"{p} ({S[p][1]}、{S[p][2]})" for p in ps) + " |")
o.append(f"| 計 | {len(S)} | {tot:.2f} | | | | |")
(D / "clusters.md").write_text("# 塊ごとの重み (clusters.py)\n\n" + "\n".join(o) + "\n"); print("\n".join(o))
