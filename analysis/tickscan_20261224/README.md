# 手間の数え漏れの一覧と、カットの LP の時間切れ (HEAD5 の依頼、2026-12-24、途中)

もとは `analysis/gapnow_20261223` の 2 件 (neos-4359986-taipa の前置きの FJ、nursesched-medium04 のカットの LP)。

## 1. taipa: 漏れは FJ ではなく Local-MIP
- 前置きの段の 29.1 秒のうち FJ は 0.27 秒。gdb の標本 25 回中 24 回が `MipProblem::is_feasible` (`LocalMip::run_to_net` から)。
  目的が連続の 1 列だけで、最初の解の後の 12 万手がどれも実行可能な点になり、毎回の全部の行の確かめが手間に数えられていなかった。
- 試作 `ENOMOTO_MIP_TICKFILL=csdh` (`h`、既定に入れない): 確かめ・左辺の数え直し・解の写し・lift の掃引を数える。
  前置きの段は 28.23 → 1.07 秒 (1T 種 1、1 回)。前置きの解は 73.68 → 119.21 に悪くなる。全体の時間は未計測。
- 別案 (未着手): 全体の確かめを毎回せず、たまった手間が全体の非零に届いたときと切れの終わりにだけ確かめる。
- 未確認: check_default・fuzz・1T の決定性・P58。

## 2. 段ごとの一覧 (`scan_table.md`)
- 診断 `ENOMOTO_MIP_TKSCAN` (`src/mip/tkscan.rs`、既定は切): 段ごとの正味の CPU 秒と手間。
- 台本 `scan.py`、集計 `scan_ana.py`、結果 `scan_p58.jsonl` (58 問)・`scan_coll.jsonl` (50 問)。1T 種 1・120 秒、4 本並列 (秒の比べには使わない)。
- 全体の比 (CPU 秒 / 手間の秒) の中央値は 0.94。比 2 倍超の主な段 (CPU 秒 / 手間の秒): probe 151/69、zi_round 48/0、branch 47/1、
  根のカットのループの残り 38/10、sym 26/4、clqext 22/0、interior rounding 19/2、simple_rounding 8/0、feasibility_pump 6.5/2.5。
- localmip は全体で 53/117、2 倍超は taipa (29/1.2) だけ。
- 比が桁違いの physiciansched6-2 は、中の求解が別スレッドで「残り」の手間が 0 と出ただけで漏れではない。markshare_4_0 は別の解法で終わり段がない。

### 上限 5 秒 (`PRE1T_FJ_MAX`) (`pre1t_ana.py`、机上の数え)
- 106 問で解あり 89・解なし 17。窓を「それまでの前処理の手間と同じだけ」にすると 49 件の解を失い、減るのは解なしの回の合計 26.2 → 10.2 秒。
  この形ではなくせない。

## 3. medium04: 根の原因は比のテストの小さい軸
- 11 周目の LP (カット 4 本、7098 行) が 60 秒で時間切れ。下界を -inf にする列は、すべて行のスラック (`ENOMOTO_DEBUG_LB_BAD`、135〜455 本、構造の列は 0)。
  そのため進みでの打ち切り (ROBUST `p`) が働かない。
- `ENOMOTO_MIP_DEBUG_DUMP_CUT_LP` で書き出した LP・基底・重みから単独で再現した (`mip_lp.rs` の `tests::replay_cut_lp`、38654 反復・47 秒)。
  17 反復目に |alpha| = 5.4e-9 の軸を採り (歩み 1.4e8)、特異に近い基底に入る。以後も 100 反復に 1 回ほど 1e-9〜4e-8 の軸を採り、x_B は 1e13 まで飛ぶ。
  最後は「50 回続けて捨てた」で同じ基底から安全モードで解き直し、558 反復で終わる。
- 出発の基底は悪くない: 重みを 1e-3〜1e-1 揺らすと 364〜1545 反復、重みなしで 974 反復。揺れの当たり外れで 38654 になる。
- 効かないもの (medium04 全体、1T 種 1、各 1 本): `ENOMOTO_T_PRICE_DROP=1` 211 秒、`ENOMOTO_T_DUAL_TOL_NOISE=16` 210 秒 (どちらも 60 秒の時間切れのまま)。
- 同じ LP での既存の比のテストの試作 (`replay_arms.sh`・`replay_arms.txt`、重み 8 通りの反復数):

| 設定 | 反復 |
|---|---|
| 既定 | 364〜38654 |
| `ENOMOTO_SIMPLEX_HARRIS_WIDE=1` | 364〜38654 (既定と同じ) |
| `ENOMOTO_SIMPLEX_GROW_TA=1` (HiGHS の下限) | 427〜7305 |
| `ENOMOTO_SIMPLEX_HARRIS2=1` | 353〜491 |
| `ENOMOTO_SIMPLEX_TINY_SKIP=1` | 32〜33 |
| `ENOMOTO_SIMPLEX_HARRIS_D=1` | 29〜31 |
| `ENOMOTO_SIMPLEX_BFRT_GROUP=gz` | 27〜28 |

- 直しの候補 (どちらも既定は切。medium04 の全体の秒は 1T 種 1、各 1 本。既定は 149.4):
  - A `ENOMOTO_MIP_CUTLP_BG=1` (新): カットを足した LP とその解き直しだけ `gz`。木の重いノードの LP では既定の形。87.9 秒。
  - B `ENOMOTO_SIMPLEX_TINY_SKIP=1`: |alpha| < 1e-7 の候補があるときだけ働く (全部の LP)。99.5 秒。
- 「上限で全スラックの基底から解き直す」試作 (`CUTLP_BLIND`) は、測らずに消した (手前で直せるため)。

## 4. `h` に足したもの
- zi_round・simple_rounding・分枝の選択・カットの選抜 (点数付け、平行度の総当たり)・プールへの写し・FP の 1 回ごとの写しと丸め。
- 比 (CPU 秒 / 手間の秒、6 問、`ENOMOTO_MIP_CUTLP_BG=1` と一緒): カットの選抜は 0.6〜1.3、zi_round は 1.0〜1.4、FP は neos-941313 で 2.0 (前は 325)。
- 残したもの: interior rounding (内点法の手間を合計に足さない既存の決定)、カットの行の出し入れ (合計が小さい)。

## 5. 検査
- check_default (`check_default_*.txt`): 切は 6 問とも一致。B も 6 問とも一致。A は qnet1 (15 → 14)・mik-250-20-75-4 (11023 → 11283)、
  `h` は mik-250-20-75-4 (→ 9125) のノード数が違う。目的値はどれも同じ。
