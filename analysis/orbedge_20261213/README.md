# ORBEDGE: 前処理の回で学んだ衝突の組を対称性の軌道で閉じて足す (2026-12-13)

試作と計測は GtSC が行った (c08863816)。記録は analysis/lockfill_20261213/README.md の 9 節にある。この置き場は計測の台本と結果
(`plan.py`・`run.py`・`summ.py`・`res_s0.jsonl`・`res_s1.jsonl`) を持つ。

## 既定化 (2026-12-13、利用者の決定、HEAD5 経由で GcYE が実施)

- `ENOMOTO_MIP_ORBEDGE` を `env_def!` に変え、未設定で入るようにした。`0`・`off` で前の形 (足さない) に戻る (`src/mip/prelcg.rs` の `orbedge`)。
- 根拠 (`summ.py`、版 435258d9b・5045c26cc、Xeon 2.10GHz):
  - P58 1T 60 秒: 解けた数 42 / 42、秒の sgm 比 (oe / def) 0.998。
  - P58 4T: 解けた数 48 / 48、比 0.993。問題ごとの差は両方向に出た (30n20b8 53.7→29.6 秒、rout 5.3→8.1 秒)。
  - bnatt400 1T: 節点 59 → 5 (秒は 21.4 → 21.1)。
- 確かめ (版 abf437d78): cargo test (push_checked.sh)、check_default は 6 問とも基準と一致 (基準は書き直さない、`ENOMOTO_MIP_ORBEDGE=0` でも一致)、
  fuzz の一式 (`fuzz_def.out`、既定のまま 11 種 × 1T・4T) は誤答 0、rc はすべて 0。
