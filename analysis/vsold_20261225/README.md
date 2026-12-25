# vsold: HiGHS との比べに使った版と今の先端を直接比べる (利用者の問い・HEAD5 の依頼 2026-12-25、Ei45)

## 0. 何を比べるか
- 腕は 2 つで、どちらも印なしの既定 (ENOMOTO_ の環境変数は、台本が付ける種・スレッド数・ログだけ)。
  - **A** = `a705edf3b944c59bbdbe1f1f83879a61677c14b6`: HiGHS との並べた比べ (analysis/sidebyside_20261224 の cfg.py の BUILD) の版。作業木 `../es_vsA`。
  - **B** = `2743ffef56bbd5647b94395af6a21872f84f9013`: カットの値 11 個まで入った先端。作業木 `../es_vsB`。
- ビルドは両方同じ形: `git worktree add --detach <作業木> <版>` → その中で `cargo build --release` (Cargo.toml の release の LTO のまま、PGO なし。sidebyside の A と同じ作り方) →
  `target/release/lib_core.so` を `<作業木>/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so` に写す (作業木では pip install -e はしない)。
  run.py は始めに、作業木の版と、.so が build と同じかを確かめる。
- ハーネス `scripts/run_miplib_benchmark.py` は A と B で同じ中身 (差分なし)。各腕は自分の作業木のものを使う。
- P58 (`analysis/rowsymh_20261210/p58.txt`) の 58 問、300 秒。1T は種 1・2 (232 本)。4T は別の台で種 1・2 (232 本)。
- 同じ (問題, 種) の 2 腕は続けて直列に解く。先に走らせる腕は、問題の番号 + 種の偶奇で入れ替える (mkjobs.py)。
- 最大 RSS (VmHWM を 0.5 秒おきに読む) を `max_rss_mb` に記録する。DET1T・DYNCOUNT は付けない。OPENBLAS_NUM_THREADS=1。

## 1. 回し方 (リポジトリの根から。計測中は build・test・push をしない。2 時間以内ごとに、2 腕のそろった所で止めて push)
```
python3 analysis/vsold_20261225/mkjobs.py 1 1,2     # jobs_t1_s1.json・jobs_t1_s2.json (各 116 本、作ってある)
python3 analysis/vsold_20261225/mkjobs.py 4 1,2     # jobs_t4_s1.json・jobs_t4_s2.json (各 116 本、作ってある)
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t1_s1.json analysis/vsold_20261225/res_t1.jsonl
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t1_s2.json analysis/vsold_20261225/res_t1.jsonl
# 4T (別の台): 作業木を上の形で作り、必要なら WT_A=<A の作業木> WT_B=<B の作業木> を付けて
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t4_s1.json analysis/vsold_20261225/res_t4.jsonl
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t4_s2.json analysis/vsold_20261225/res_t4.jsonl
```
止まっても同じコマンドで続きから回る (札・問題・種で重なりを見る)。ログは `logs/` (git には入れない)。

## 2. 集計
`python3 analysis/vsold_20261225/summ.py analysis/vsold_20261225/res_t1.jsonl` (B / A の (秒+10) の比、同じ道筋 = 1 の比、解けた数、落ち・食い違い、大きく動いた問題、最大 RSS)。

## 3. 結果
(回している途中)
