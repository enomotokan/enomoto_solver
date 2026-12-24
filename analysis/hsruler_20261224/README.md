# hsruler: rel240f と rel240d の比べの物差し (HiGHS の測り直し、2026-12-24)

親 (HEAD5) の依頼。rel240f (今の版) を rel240d (12-11〜12 の 240 問) の値と比べるとき、台の速さの違いを差し引く物差しとして、
rel240d の HiGHS の腕 (版・設定・ハーネスは rel240d と同じ) をこの台で 1 回ずつ測り直した。集計は Gkoa (summ_cmp.py) に渡す。

## 1. 回し方

- 問題: `plan.py`。rel240d で highs_t1・highs_t4 がともに 10〜400 秒で解いた (HiGHS の状態 Optimal・Infeasible) 68 問から、
  種 20261224 の乱数で 20 問を選んだ (新しい結果を見る前に決めた)。前の値は rel240d の行 (取り直しの印がある行を優先) を prev.json に写した。
- 腕: highs_t1・highs_t4 (HiGHS 1.16.1 の highspy、`run_miplib_benchmark.py --worker-highs`、threads 1 / 4、mip_rel_gap = 0、parallel は既定の choose)。
  rel240d の run.py をそのまま使った:
  `OPENBLAS_NUM_THREADS=1 timeout 6900 python3 analysis/rel240d_20261209/run.py 0 analysis/hsruler_20261224/shards.json analysis/hsruler_20261224/res.jsonl --retake=hsruler`
  (`--retake` で、rel240d の res_s0.jsonl を済んだ行として読まず、出力だけに書く)。600 秒、種 1、40 回を直列。
- 台: FcsJ の台 (Intel Xeon @ 2.10GHz / 16 GB・4 コア)、12-24 01:56〜03:43 UTC。ほかの計測と並べていない。
- 同じ行を analysis/rel240f_20261223/res_highs.jsonl にも写した (Gkoa の summ_cmp.py が読む)。

## 2. 結果 (`python analysis/hsruler_20261224/summ.py` → summ.txt)

比 = (今の秒 + 10) / (rel240d の秒 + 10)。1 より大きければ今の台が遅い。40 回とも両方で Optimal、状態・目的値の違いはない。

| 組 | 回数 | 比の相乗平均 | log の標準偏差 | 95% 区間 | 最小 | 最大 |
|---|---:|---:|---:|---|---:|---:|
| 1T | 20 | 1.392 | 0.148 | [1.299, 1.492] | 1.056 | 1.831 |
| 4T | 20 | 1.393 | 0.130 | [1.310, 1.480] | 1.127 | 1.785 |
| 全部 | 40 | 1.392 | 0.138 | [1.332, 1.455] | 1.056 | 1.831 |
| 前が 2.10GHz | 18 | 1.262 | 0.092 | [1.206, 1.321] | 1.056 | 1.565 |
| 前が 2.30GHz | 22 | 1.509 | 0.115 | [1.433, 1.588] | 1.181 | 1.831 |

- この台は rel240d の台より約 1.39 倍遅い。1T と 4T でほぼ同じ。
- 前の台が同じ 2.10GHz の型でも 1.26 倍遅い。cpu 欄の型だけでは台の速さはそろわない (2.30GHz の台はさらに 1.2 倍ほど速い)。
- 散らばり (log の標準偏差 0.14、比で 1.06〜1.83) は問題ごとに大きい。ns1830653・swath3・fiball・unitcal_7 (前が 2.30GHz) で 1.6〜1.8 倍。

## 3. Gkoa の台での測り直し (止めた、2026-12-24 04:26〜04:34 UTC)

- HEAD5 の依頼で同じ 20 問を Gkoa の台でも回し始めたが、Gkoa のコンテナが 04:24 UTC に作り直されていて、台が rel240f の分担 0・分担 3 の終わりを
  回した台 (Intel Xeon @ 2.30GHz の型、行の mhz 2300) と別の台 (@ 2.80GHz の型) になっていたので、1 回で止めた (その台の補正には使えない)。
- 取れた 1 回 (res_gkoa_2p80.jsonl): 30n20b8 highs_t1 が 462.0 秒 (rel240d 220.7 秒 2.30GHz、FcsJ の台 309.4 秒)。台による差が 2 倍ほどある例。
- FcsJ の台が rel240f 分担 3 の時と物差しの時で同じ台かは、FcsJ のセッションが閉じていて確かめられていない。
