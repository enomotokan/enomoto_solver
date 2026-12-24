# v031tip: 0.3.1 と最新版を同じ台で並べた合計の効果 (利用者への約束・HEAD5 の依頼 2026-12-24、JCST)

## 0. 何を比べるか

- 腕は 2 つで、どちらも印なしの既定 (`cfg.py`)。
  - `v031`: origin/main の `c515cc5d5a` (version 0.3.1)。PyPI からは取らない。作業木 ../es_v031 で build したもの (前の比べ v031cmp と同じ作業木)。
  - `tip`: 枝 ccr-1beed81b-ex0uhq の `1915ecbd83` (2026-12-24、RR2FIX=WShb の既定化の後)。作業木 ../es_tip。以後の先端に src の変更があっても、この版に固定する。
- 環境変数: ENOMOTO_ で始まる変数は全部外す。置くのは `ENOMOTO_T_MIP_SEED` (種)、`ENOMOTO_MIP_THREADS=4` (4T のときだけ)、`OPENBLAS_NUM_THREADS=1` だけ。
  - worker の /proc/<pid>/environ で確かめた。
- P58 (`analysis/rowsymh_20261210/p58.txt`) の 58 問、300 秒、種 1・2。1T を回してから 4T。
- 同じ (問題, 種, スレッド) の 2 腕は、同じ台で続けて直列に解く。どちらを先にするかは、問題の番号 + 種の偶奇で入れ替える。
- 計測のハーネスは、2 腕とも ../es_v031 の `scripts/run_miplib_benchmark.py` (c515cc5d5a のもの)。前の比べと同じ物を使う。
- 回し方: `python3 analysis/v031tip_20261224/run.py t1` (と `t4`)。止めても同じコマンドで続きから回る。結果は `res_t<T>_s<種>.jsonl`。
- 集計: `python3 analysis/v031tip_20261224/summ.py` → `summ.txt`。

## 1. 前の比べ (analysis/v031cmp_20261221)

- 版: tip は de6edc1eb6 (2026-12-21 の先端)。600 秒、種 1、P58。
- tip / v031 ((秒+10) の幾何平均):
  - 1T: 1.005 [0.935, 1.081]。解けた数は 49 → 50。
  - 4T: 1.039 [0.954, 1.132]。解けた数は 54 → 55。
