# SUBSTOP の広さ: 根の途中 (0 ノード) で上限に当たる型の 12 問 (2026-12-26 から、SWEEP-CUTS)
HEAD5 の依頼。試作 `ENOMOTO_MIP_SUBSTOP` (既定は切、9d2b3b8036) は、外側の根のサブ MIP を、秒の決め打ちでなく手間と成果で止める。

- 版: f6832bbe4a (SUBSTOP v2 = 349822cdf6 を含む。v1 はサブ MIP の根のカットの時間の上限まで延びる問題があり、v1 の計測は始めてすぐ止めた)。腕は 既定 (`def`) と `ENOMOTO_MIP_SUBSTOP=1` (`ss`)。300 秒、1T と 4T、種 1、差の出た問題は種 2・3。
- 問題: supportcase7 (1T だけ、4T は FVQq)・unitcal_7・roi5alpha10n8・uccase12・sing326・highschool1-aigio・seymour1・cmflsp50-24-8-8・net12・netdiversion・k1mushroom・neos-848589。
- 走り: `python3 drive.py <区切りの分> <種> [問題,...]` → `res.jsonl`、ログは `logs/`。
