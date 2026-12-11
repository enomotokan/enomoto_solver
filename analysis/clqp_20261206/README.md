# clqp: traininstance6 4T の直しの試作を P で既定と比べる (2026-12-06)

受け持ち: session_01HrNYnFd1iwz3Vd6h7No3wd (HEAD5 の依頼、利用者の承認済み)。試作の中身は analysis/regress_20261205/traininstance6_fix.md。
台本は analysis/candp2_20261203 の写し (`run.py`・`plan.py`・`summ.py`・`solu.json`)。設定は `cfg.py`。

- 腕: def (既定)・clq (`ENOMOTO_MIP_IMPLBD_CLQ=1`)・t0d (`ENOMOTO_MIP_TREE0DROP=1`)・clqt0d (両方)、それぞれ 1T・4T。
- P = MIPLIB の 58 問 × 種 1〜3、60 秒。1392 回を 1 台 (分担 1 つ) で回したので、同じ (問題, 種) の組はみな同じ機械 (Intel Xeon 2.30 GHz・4 コア)。
- BUILD = 6febbe593 (LCGTBL の既定化の後。check_default 全部一致、cargo test 463)。行の commit 欄が 4 種類あるのは、途中の結果のコミットで HEAD が進んだため (src は run.py が毎回 BUILD と同じことを確かめている)。

## 1. 誤答の確かめ (`fuzz.sh`・`fuzz.out`)

clqt0d (clq を含む) を 1T・4T で、3c083e38b の版で回した (BUILD との差は PREMARG r の直し・LCGTBL などで、IMPLBD_CLQ・TREE0DROP の道は変わらない)。

| 生成器 | 1T | 4T |
|---|---|---|
| fuzz_tiny 400 × 2 | 誤答 0 | 誤答 0 |
| mip_fuzz_vs_highs 300 | 0 | 0 |
| fuzz_objint 1000 × 2 | 0 | 0 |
| fuzz_slack 1000 × 2 | 0 | 0 |
| mip_fuzz_clique 300 (HiGHS と) | 0 | 0 |
| mip_fuzz_fixed_charge 300 (HiGHS と) | 0 | 0 |
| cargo test (IMPLBD_CLQ=1) | 463 通過 | 463 通過 |

P の 1392 回でも、既定との最適値の食い違い・MIPLIB の既知の値 (solu.json) との食い違いは全腕 0 (summ.py の「食い違い」)。

## 2. 結果 (`summ.txt`、問題ごとは `summ_perprob.txt`)

crash・打ち切り 0。比は既定との幾何平均の比 (ずらし 1 秒、1 より小さければ候補が速い)。

| 腕 | 1T 比 [95% 区間] | 1T 解けた数 (既定 122) | 4T 比 [95% 区間] | 4T 解けた数 (既定 141) | 効いた (< 0.8) | 害 (> 1.25) |
|---|---|---|---|---|---|---|
| clq | 1.001 [0.971, 1.033] | 122 | 1.005 [0.970, 1.040] | 141 | mzzv42z 0.45 (1T)・0.46 (4T) | noswot 1.31 (1T)、pk1 1.34 (4T) |
| t0d | 1.004 [0.984, 1.025] | 125 | 0.999 [0.974, 1.024] | 141 | 10teams 0.63 (1T)・0.69 (4T)、neos-911970 0.76 (4T) | rout 1.26 (1T)、pk1 1.32・neos5 1.29 (4T) |
| clqt0d | 0.979 [0.946, 1.014] | 124 | 0.993 [0.954, 1.033] | 141 | mzzv42z 0.44・10teams 0.65 (1T)、mzzv42z 0.48・10teams 0.49 (4T) | なし (1T)、blend2 1.29 (4T) |

- どの腕も 95% 区間が 1 をまたぐ。全体では中立。「全種 1.25 倍超の遅れ」はどの腕もなし。
- 効くのは少数の問題に集中する: clq は mzzv42z (根で閉じる、traininstance6_fix.md 3 節)、t0d は 10teams。clqt0d は両方を取り、1T で解けた数が 2 増える (122 → 124)。
- 害の欄の問題 (noswot・pk1・rout・neos5・blend2) は、腕によって出たり出なかったりで、clq・t0d の両方を入れた clqt0d では 1T 0 問・4T 1 問。揺れとみる。
- 時間切れの問題の主ギャップ (両方時間切れ) は、1T で clqt0d 0.179 → 0.149 と良く、4T で 0.023 → 0.030 と悪い (33 回の平均で、数問の差)。

## 3. まとめ

- 3 つとも P で中立、誤答 0。traininstance6 4T (幾何平均 301 → 214〜248 秒) と mzzv42z (2.2 倍)・10teams (1.5〜2 倍) で得がある。
- 既定にするなら clqt0d (P 1T 0.979・4T 0.993、害の欄が最も少ない)。
