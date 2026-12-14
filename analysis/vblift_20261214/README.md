# 試作 VBLIFT (`ENOMOTO_MIP_VBLIFT`、既定では使わない、2026-12-14)

neos-4532248-waihi の下界が HiGHS より弱い件 (analysis/waihi_20261211) の元、HiGHS 1.16 の前処理の「Implied variable bound
aggregation」(presolve/HPresolveVarBndAggregation.cpp、analysis/highsgap_20261214 の 3 位) と同じ考えを前処理に入れる。
置き場所は係数の強化 (`tighten_coefficients`) の直後 (`src/mip/vblift.rs`)。値の文字 (`1` は `lm`):

- `l` (持ち上げ): 含意 x ≤ y (x・y は 0-1) を行から集める (`≤` の形の行で x の係数 > 0、y の係数 < 0、残りの最小活動量 + x の係数 > 右辺)。
  `≤` の行で y の係数 a_y > 0、行の中の x ≤ y の列の集まり X、残り (y と X を除く) の最大活動量 M ≤ b − a_y なら、y の項を落とし右辺を b − a_y に。
  y = 1 では元と同じ、y = 0 では X が 0 で M の条件で成り立つので、整数解は変わらない。
- `m` (まとめ): 変数の下限の行 z ≥ c_i x_i (z は 0-1 でない) のうち、x_i が 1 本の行から見えるクリーク (どの 2 つも 1 にすると行が破れる) に
  入るものを z ≥ Σ c_i x_i の 1 本にまとめ、残りの行は空にする。HiGHS はクリーク被覆 (`cliqueCover`) を使う。

## waihi (1T)

- 持ち上げで 82656 本の big-M の行 `z − c y − c x ≥ −c` が `z ≥ c x` に、まとめで 83085 本の行が 145 本に。行 167322 → 84204。
- 根の LP 0.37 → 7.5 (VBLIFT の後の問題に HiGHS の前処理をかけた値と同じ。HiGHS 単独の前処理の後は 5.0)。
  ただし根の LP の時間は 10 → 71 秒 (3558 → 38113 反復)。前処理の中の FJ の解は 98.9 → 73.9。

## 確かめ

- 単体テスト 4 本 (持ち上げ・残りの最大活動量が足りない形・0-1 点の全数での同値・まとめ)。
- `fuzz_vbl.py` (waihi 型の乱数生成: y = Σ x・Σ x ≤ y・x ≤ y の 3 形、big-M の行、余りの項、仕事の行): 3000 件 × 1T・4T、誤答 0 (`fuzz_vbl.out`)。
- `fuzz.sh 1` (既存の fuzz 一式、1T・4T、`ENOMOTO_MIP_VBLIFT=1`): 誤答 0、REFBAD は fuzz_tiny の種 134 だけ (HiGHS 1.16.1 の既知の誤り)。
  cargo test 538 通過 (`fuzz_1.out`)。

## waihi 600 秒 (1T、種 1、`logs/`)

| 腕 | 解 | 下界 | ノード | 木に入った時刻 |
|---|---|---|---|---|
| 既定 (CUTFLAT `af` 込み) | 98.9 | 1.63 | 0 | (入れず) |
| VBLIFT | 73.9 | 7.5 | 101 | 310 秒 |
| VBLIFT + `ROOTCAP=kr` | 73.9 | 7.5 | 101 | 302 秒 |
| HiGHS 1.16.1 | 65.1 | 14.2 | 2 | |

- 根の LP は 70 秒 (既定 9 秒)。根のカットは 7.5 から動かず CUTFLAT で早く止まる。
- 前処理の中の FJ の 73.9 は、TPRE で「元の問題の解として打ち切り値と答えの控え」に回り、木の暫定解は FJ の 130.5 から始まる
  (既定では前処理の解が木に引き継がれていた (`start solution from before the restart: accepted true`))。
- blp-ic98・blp-ar98 (HJZ2 の頼み): VBLIFT は何も書き換えず、根の LP は既定と同じ。

## どの問題で書き換えるか (`trigger.txt`、P58 + lcgproof の 101 問、5 秒の前処理)

書き換えたのは 7 問だけ: atlanta-ip (l 22 項・m 44 行)、bab2 (1)、bnatt500 (9)、gfd-schedulen180f7d50m30k18 (10)、
irish-electricity (167)、neos-3555904-turama (2)、neos-5104907-jarama (6)。square47 は 5 秒では前処理が終わらず不明。
ほかの 93 問は書き換えがなく、既定と同じ道筋。比べはこの 7 問 + waihi + square47 に絞る (`run.py`)。

## 根の LP が重くなる理由 (waihi、HEAD5 の頼み)

前処理の後の問題 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED`) を HiGHS 1.16.1 の LP (前処理なし、1 スレッド) で解いた:

| 問題 | 根の LP | HiGHS 双対 | HiGHS 主 | 当方 (根の LP) |
|---|---|---|---|---|
| 既定の前処理の後 (行 167289) | 0.37 | 2834 反復・3.5 秒 | 5224 反復・10.4 秒 | 3558 反復・約 9 秒 |
| VBLIFT (l・m) の後 (行 84204) | 7.5 | 25159 反復・28.5 秒 | 23825 反復・14.8 秒 | 38113 反復・約 70 秒 |

HiGHS でも反復が 9 倍・時間が 8 倍になり、当方と HiGHS の比 (約 2.5 倍) は前後で同じ。まとめた 145 本の行 `z ≥ Σ c_i x_i` (1 本に
x が数百) で LP が退化しやすく重くなるもので、VBLIFT の作りの問題ではない。持ち上げだけ (`l`) では LP は 0.37 のままなので、`m` は外せない。
(HiGHS 単独の前処理は 1719 行しかまとめず (境界 5)、根の LP は 818 反復。)
