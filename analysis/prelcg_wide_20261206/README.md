# まとめた前処理の LCG の設定の広い組の比べ (2026-12-06、準備)

HEAD5 の依頼。EwwjY (session_01HrNYnEwwjYx4TtUzy8nTYj) が PRECHAIN の L (analysis/prelcg_fj_20261206)・段 1b / F・
4T で探索役を持ち越さない形 (k) を 1 本の設定にまとめる。それを今の既定と比べる。

- 問題: P (58 問、analysis/cbcimpl_20261029/probs.py) × 種 1〜3。pset2 の見張り 19 問 (analysis/pset2_20261205/guard.json) は P に含まれるので、同じ回を分けて集計する。
- 腕は既定 (def)・`ENOMOTO_MIP_PRELCG=A`・`=AB` (EwwjY のまとめ、9a4e22c82)。1T・4T、60 秒。同じ (問題, 種, スレッド数) の 3 腕を続けて解き、順は組ごとにずらす。計 1044 回。
- 両方の腕に `ENOMOTO_MIP_LOG=1` (PRELCG・PRECHAIN L の行を `result.lcg` に拾う。道筋は変えない)。

## 手順

1. EwwjY のまとめの push を取り込み、`pip install -e . -q` でビルドし、cargo test・check_default を通す。
2. `python analysis/prelcg_wide_20261206/plan.py 'A:ENOMOTO_MIP_PRELCG=A' 'AB:ENOMOTO_MIP_PRELCG=AB'` → `shards.json` (build に今の HEAD を書く)。
3. `python analysis/prelcg_wide_20261206/run.py 0 >> /home/user/nosolwork/pwide_run.out` (止まっても同じコマンドで続きから。計測中はビルドしない)。
4. `python analysis/prelcg_wide_20261206/summ.py` で集計: 解けた数・ずらし 10 秒の幾何平均比 [95% 区間]・1.3 倍超の差の問題 (前処理の LCG の秒か ticks・閉じた段・受け渡しの回数)・誤答。

台本の試し: swath1 を 20 秒で def・new (`PRELCG=1 PRECHAIN=ebiL`) の 1T で 1 回ずつ回し、拾い方と集計が通ることを見た。
