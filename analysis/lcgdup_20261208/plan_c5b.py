"""LCGCONT の直した形 5 を、新しい既定 (形 4) と比べる分担表 shards_c5b.json を作る: python analysis/lcgdup_20261208/plan_c5b.py BUILD
- 本計測: 19 問 (picked.json) × {def, c5} × 4 スレッド × 種 1〜3、300 秒 (集合 proof)。
- 見張り: P58 (p58.json) × {def, c5} × 4 スレッド × 種 1〜3、60 秒 (集合 p58)。
- 腕: def = 既定 (2026-12-09 から ENOMOTO_MIP_LCGCONT の既定は 4)、c5 = ENOMOTO_MIP_LCGCONT=5 (12 節で直した形: 長さの上限を縮約の前の長さで比べ、
  最初の段の節だけを縮め、覆えなかった変更を覚える)。どの腕にも診断 ENOMOTO_MIP_LCGDUP=1 (数えるだけで道筋は変えない) を付ける。
- 分担 0 = 本計測 (この台)、分担 1・2 = 見張りの前半・後半の 29 問 (手の空いた台、FVbj・Fd1i)。見張りは種ごとに一巡する。
  同じ (問題, 種) の腕は続けて回す。腕の順は問題と種でずらす。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = [p["problem"] for p in json.loads((D / "picked.json").read_text())["picked"]]
P58 = json.loads((D / "p58.json").read_text())
CF = ["def_t4", "c5_t4"]
rows = []
for i, p in enumerate(P):
    for s in (1, 2, 3):
        k = (i + s) % 2
        for c in CF[k:] + CF[:k]:
            rows.append([p, c, s, 300, "proof"])
# 見張りは問題で半分に分けて、手の空いた台に頼む (分担 1・2。親の 12-09 の連絡: 同じ (問題, 種) の腕は同じ台で)
half = [[], []]
for s in (1, 2, 3):
    for i, p in enumerate(P58):
        k = (i + s) % 2
        for c in CF[k:] + CF[:k]:
            half[0 if i < len(P58) // 2 else 1].append([p, c, s, 60, "p58"])
dg = {"ENOMOTO_MIP_LCGDUP": "1"}
cfgs = {"def_t4": dict(dg), "c5_t4": {**dg, "ENOMOTO_MIP_LCGCONT": "5"}}
(D / "shards_c5b.json").write_text(json.dumps({"build": sys.argv[1], "cfgs": cfgs, "shards": [rows] + half}, ensure_ascii=False, indent=1))
print(len(rows), len(half[0]), len(half[1]), "回")
