# 元の問題の連結成分 (SCIP presol components 相当) 段階 1: 数えるだけ

## 方法
- `ENOMOTO_MIP_DEBUG_COMPONENTS=1` (診断専用。動きは変えない) を立てると、`src/mip/mod.rs` の `report_outer_components` が
  前処理の前 / 前処理の後 / 再スタートのたびの前処理の後に `COMP:` 行を出す。
- 自由な列 (lo < up) を、2 列以上を含む行でつないだ連結成分を union-find で数える。成分ごとに列数と整数列数を出す。
- 対象: MIPLIB 2017 の 240 問 (analysis/combo3_20261126/s2/problems.json "all") + P のうち 240 問に含まれない 16 問 = 256 問。
- 60 秒、1 スレッド、ENOMOTO_T_MIP_SEED=1。`run.py` で計測し、`summ.py` で集計した (`summ.txt`)。
- 注意: 計測の途中で nra u (ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pu) が既定になった (451c44515)。前処理は変わらないので続けたが、
  60 秒以内の再スタートの時期は前半と後半で少しずれうる。また、途中で入れ物が再起動したので、同じコマンドで続けた (済んだ問題は飛ばす)。
- cargo test は pyo3 の extension-module のため libpython をつなぐ必要がある:
  `CARGO_TARGET_DIR=target/libtest RUSTFLAGS="-C link-arg=-L/usr/local/lib -C link-arg=-lpython3.13" cargo test --release --lib` (427 passed)。

## 結果 (summ.txt)
- 成分を数える時間は最大 0.19 秒 (ほとんどは 1 ms 未満)。
- 整数列を含む 2 列以上の成分が 2 つ以上ある問題: 前処理の前 9 問、前処理の後 9 問 (P 3)、最後の再スタートの後 1 問。
- 最大の成分が 90% 以下になる問題は **neos-5052403-cygnet の 1 問だけ** (約 4600 列の整数成分が 6 つ。最大 14〜17%)。60 秒で time_limit。
- 残りはすべて「大きな成分 1 つ + 数列〜数十列の小さな成分」(最大の成分が 98〜99.9%)。
  - mzzv42z, fiber, n5-3, supportcase33, physiciansched6-2 などは前処理の後に小さな成分が離れる。
  - savsched1, physiciansched3-3, neos-873061, traininstance2/6 は前処理の前には分かれているが、前処理の後はほぼ 1 成分になる
    (小さな成分は前処理で固定・削除される)。

## 考察
- 元の問題を成分ごとに分けて別々の MIP として解く (段階 2) の効果が見込めるのは、256 問中 cygnet の 1 問だけ。
- 小さな成分を切り出して先に解く (SCIP の小成分処理) 効果は、切り出せる列が全体の 1〜2% 以下なので小さいと見込む。
- 以前の記録 (analysis/submip_components_20261028.md、sub-MIP の 19% が分かれるがほぼ「大 1 + 小」) と同じ傾向。
