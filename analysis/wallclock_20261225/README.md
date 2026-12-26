# 実時間の決め打ちの洗い出し (2026-12-25〜26、HEAD5 の依頼)

壁時計とスレッドの CPU 時間は、どちらも走るたびに変わるので「再現しない」側に数える。
根の FJ の「最大 5 秒」(`fj.rs`・`heuristics.rs` の `time_cap`、`FJ_SINCE`) は PROOFPOOL が `DET1T` の `J` で直しているので除く。

## 1. 分け方

- (A) 1T の道筋を変えうる実時間 (約束に反する不具合)
- (B) 4T だけで働く
- (C) 手間で数えているが、秒数 (や制限時間の割合) が決め打ち
- (D) 期限の守り・安全網だけ

当たりは P58 と大きい 20 問 (重なりを除き 76 問)、1T・300 秒で `ENOMOTO_MIP_DYNCOUNT=1` の数え (`count_hits.py`、`data/`)。

## 2. (A): 直した物

直しの型は「手間が本来の上限、壁時計は 10 倍の番人」(`DET1T` のほかの文字と同じ)。新しい秒・割合は足していない。

| 場所 | 値 | 前の時計 | 当たり | 直し |
|---|---|---|---|---|
| `mod.rs` の根の上限 (`rr2_arm`) | 根の上限の残り | 壁時計の残り | 0.001 倍の時計で physiciansched6-2・uccase12 の道筋が変わった | 元の制限時間から |
| `premarg.rs` の見込み (`rowdom`、従属な等式) | 前処理の残り | 測った秒 / 手間、壁時計の残り | ROWDOM が見込みで止まる 1 問 | 1T は手間の秒 |
| `heur_scip.rs` の `repair` (枠 6 秒)・行を緩めた補助 MIP | 6 秒・残りの割合 | 壁時計 | irish-electricity (枠 6 秒のうち 2.74 秒)。GAPNOW の試作 (ZEROSIDE) の 1T では csched008 種 1 が 30 回中 2 回打ち切られて道が変わった (`analysis/zeroside_20261225`) | 手間の予算 + 10 倍の番人 |
| `solver.rs` の `robust_fj_retry` | 残りの割合 | 枠の大きさだけ壁時計 | irish-electricity・puriri・app1-2 (各 1/1) | 残りを手間で |
| `solver.rs` の木の再スタートの `TREE_RESTART_MIN_LEFT` | 残りが 0.1 倍以上 | 壁時計 | 読む 17 問 (際に当たったかは未計測) | 残りを手間で |
| `hnf.rs` の `HNFPRE_SECS` | 1 秒 | 壁時計 (手間の上限と早い方) | 0/1032 | ほかの前処理と同じ 10 倍の番人に |
| `compsplit.rs` の成分の対称性 `SYM_TIME` | 0.3 秒 | 壁時計だけ | 0/9 | 全体の検出と同じ手間の上限 + 10 倍の番人 |
| `crossover.rs` の Megiddo の押し出しの再分解の時期 (`MEGIDDO_FT_ADAPT`) | 求解の秒 ≥ 前回の再分解の秒 | 壁時計どうしの比べ | radiationm40-10-02: 1 倍の速さどうしでも、根の途中から LU の手間・衝突の点数 (解析 84〜86 回)・最初の強分岐の候補が分かれた | 二段解法の `CLOCK` と同じ LU の手間の数え (`synth_tick`・`build_tick`)。直した後は 4 本 (1 倍 3・0.001 倍 1) が一致 |
| `solver.rs` の根の目的プロービング (`ROOT_OBJ_PROBE_TIME_FRAC`) | 制限時間の 0.2 倍 | 壁時計 | P58 は条件で全部飛ばす。大きい 20 問は radiationm40 の 1 回 (0.21 秒) だけ | 1T は手間の秒 + 10 倍の番人 |
| `compsplit.rs` の成分ごとの持ち分 | 残りの秒 × 大きさの比 | 壁時計の残り | irish-electricity の repair の補助 MIP: 小さい成分の持ち分がミリ秒になり、期限切れで LP に入る回が 6 回 | 1T は手間の残りから配り、壁時計は 10 倍の番人。外側の求解の最後の成分だけは制限時間 (壁時計) まで解く |
| `separation.rs` の多点分離の番人 (`TIMEDEP_MPSEP_SAFE`) | 1 秒 (入れ替え 8 回の番人) | 壁時計 | netdiversion 7/7 (用意だけで 1〜7 秒) | 1T は 1 秒ぶんの手間 + 10 倍の番人 |
| `heuristics.rs` の手間の予算で止めるサブ MIP に渡す番人 (`tick_net`) | 予算の 10 倍と残りの短い方 | 壁時計 (残りは手間の残りと取り違え) | rocII-5-11: 成分の持ち分を手間にした版で、孫の RENS の番人が 30 ミリ秒になり 4 本とも別の道筋 (前の版は 4 本とも同じ) | ほかの番人と同じ 1 秒以上、残りは壁時計の期限まで。直した後は 1 倍 3 本 + 0.001 倍 1 本が一致 |

上限の区切りでなく「測った秒を後の判断の材料にする」形も調べた (`analysis/timedep_20261114/inv_*.md` の一覧とも突き合わせた。押し出しの
再分解はその E4)。根の LP の秒 (`root_lp_secs`) を読む所は、1T で既定に働く物は手間の版 (`root_lp_ticks`) を使う。秒のまま読むのは既定で切の
試作 (`CUT0_RETRY`、`MPSEP` の `h`、`CUTFLAT` の `b`、`S6_CUTLP_TCAP`、`RESTART_FIRST_LPW`、`CUTVERT`、`SUBCAP`) と 4T の裏のカット
(`BG_CUTS_BASIS_X=lpw` の 1 秒 → (B)) だけ。

直していない (A) の残り: `UNB_FEAS_SECS` (60 秒、壁時計)。有界でない疑いの問題で実行可能性を調べる時だけ働き、76 問では一度も通らない。
60 秒の際で「実行不能か非有界」と「実行可能」の返事が分かれうる。

## 3. (D): 期限の守り・安全網

| 場所 | 値 | 時計 | 1T の当たり |
|---|---|---|---|
| 対称性の検出 (`SYM_TIME` 0.3・`HO6_SYM_TIME` 5) | 10 倍の番人 (手間の上限が主) | 壁時計 | 0/121 |
| LCG の番人 (`lcg.rs` の `wall_net`) | 予算の 10 倍、1 秒以上 | 壁時計 | 0/2001 |
| LP の期限 (`mip_lp.rs`) | 手間の上限の 10 倍、または求解の期限 | 壁時計 | 主 15 回・9 問、サブ MIP 3 回・2 問。どれも求解の期限の間際 (直す前の irish-electricity の 6 回だけが別で、2 節の「成分ごとの持ち分」で直した) |
| 局所探索 `LS_TIME_FRAC` (最大 5 秒) | 10 倍の番人 | 壁時計 | 0/3 |
| 内点法の丸めの期限 | 予算の 10 倍 | 壁時計 | 手間の側が 2/59 (→ (C)) |
| 畳み込みの判定 `max_secs` | 30 秒 | 壁時計 | 0 (最大 2.3 秒) |
| 格子の前処理 `HNFPRE_LAT_SECS` | 2 秒 (手数の上限と早い方) | 壁時計 | 1 問で 0.005 秒 |
| 単体法の 32 反復ごとの 0.032 秒 | 期限を見る頻度 | 壁時計 | 期限の守りだけ |
| ダイビング・分離・前処理・サブ MIP・成分の期限 (`sep_deadline`・`presolve_stop`・`time_up`・`wall_left`・`pre_fj` の残り) | 求解の期限の残り | 壁時計 | 期限の近くだけ |
| `node_cut_secs`・`node_lp_secs`・`lns_avail`・`tree_sep_budget_ok` の秒 | 割合 | 壁時計 | 既定の `TICKS` (`ntwumcflshk`) では手間の式を使い、秒は読むだけで判断しない |

## 3.1 (B): 4T だけで働く実時間 (当たる問題の多い順、P58・300 秒、`data/counts_p58_4T.jsonl`)

4T は元から走るたびに道筋が変わるので約束には反しない。「当たった問題」は区切りが判断を決めた問題の数。

| 場所 | 環境変数 (頭の `ENOMOTO_T_MIP_` を略) | 値 | 当たった問題 | 区切られると |
|---|---|---|---|---|
| ヒューリスティクス役の判定の間隔 (`solver.rs`) | なし (直書き) | 0.25 秒おき | 32 / 58 | 判定を見送る |
| 前の鎖の Local-MIP の 1 切れ (`prechain.rs`、`contlp.rs` の LP の期限になる) | `FJ_MIX_SLICE` | 0.2 秒、または直前の FJ の秒 | 30 / 58 (LP に期限切れで入った回) | 連続の列の LP の磨きをせずに切れを終える |
| ヒューリスティクス役から木に戻った後の休み | `HEUR_ROLE_COOLDOWN` | 5 秒 (失敗のたびに倍) | 13 / 58 | 役に就くのを見送る |
| 裏のカットの待ちの上限 | `BG_CUTS_WAIT_*` | 残りの割合と根のカットの秒の小さい方 | 6 / 58 | カットを待たずに木に入る |
| FJ の LCG の 1 回の番人 (`fjlcg.rs`) | なし | 手間の予算の 10 倍か 1 切れの終わり | 5 / 58 | LCG を途中で止める |
| Local-MIP を強める条件 | `LMBOOST_MIN_SECS` | 10 秒 | 2 / 58 | 強めない |
| 裏のカットの基底の選び (`lpw`) | `BG_CUTS_BASIS_X_SECS` | 根の LP 1 秒 | 1 / 58 | 根の基底の使い方を替える |
| 解のない根の猶予 | `LOSE6_1_GRACE` | 0.5 秒 | 0 / 58 | 木に入る時期 |

このほか、衝突解析の休み (`CONFLICT_TIME_FRAC` 0.1) は 1T では手間、4T では壁時計の割合。

## 3.2 (C): 1T で手間で数えるが、秒数・割合が決め打ち (当たる問題の多い順、76 問)

走るたびには変わらない。決め打ちをなくす (成果で決める) 候補で、試作は利用者に伺ってから。

| 場所 | 環境変数 (頭の `ENOMOTO_T_MIP_` を略) | 値 | 当たった問題 | 区切られると |
|---|---|---|---|---|
| サブ MIP の制限時間 | `SUBMIP_TIME_FRAC`・`SUBMIP_TIME_MAX` | 制限時間の 7%、最大 6 秒 | 42 (サブ MIP が時間切れになった問題。直す前の版の数え) | 解を見つける前にサブ MIP を止める |
| 根の前の FJ (`prechain.rs`) | `PRE1T_FJ_MAX` | 最大 5 秒 | 11 (physiciansched6-2・roll3000・swath1・30n20b8・triptim1・irish・uccase12・tutaki・rocII・puriri・app1-2) | 解なしで先へ進む |
| 根のカットのループ全体 (`separation.rs`) | `CUT_TIME_FRAC` | 制限時間の 10% | 7 (netdiversion・app1-2・irish・puriri・tutaki・thor50dday・uccase12。直す前の版の数え) | 根のカットのラウンドを終える |
| 解がない時の FJ のやり直し | `ROBUST_FJ_FRAC`・`ROBUST_FJ_SECS` | 残りの 15%、最大 6 秒 | 3 (irish・puriri・app1-2) | 解なしで根の解探しを続ける |
| 目的プロービングの列の LP | `OBJPROBE_RR_TIME_FRAC` | 制限時間の 2% | 2 (map10・supportcase12) | 残りの列を調べない |
| 内点法の丸め | `IPM_TIME_FRAC` | 制限時間の 5% | 2 (tutaki・puriri) | 丸めをやめる |
| 目的のない問題の前処理前の FJ | `FEAS_FJ_EARLY_FRAC` | 制限時間の 10% | 1 (supportcase33) | FJ をやめて前処理へ |
| カットの選び方の試し | `CUTSEL_PROBE_TIME_FRAC` | 5% | 未計測 | 試しをやめる |

## 4. 読むだけ・診断だけ・既定で切

- 読むだけ (記録に出すが判断しない): `sb_secs` (`SUBMIP_SB_TIME_FRAC` が既定 0)、`ok_lp_secs` (`CUT_LP_CAP_MULT` が既定 0)、`root_mu_obs`・`tc_e_secs`・`r3_secs`・`dive_secs`、`contlp` の `simplex_secs`、`prelcg` の `leaf_lp_secs`、`GONDZIO_AUTO` の秒 (既定 0)。
- 診断だけ: `CLQTAB_TIME` 60 秒、`dcc_select` 5 秒、`diag_costshift`・`diag_objagg`・`diag_propcut`・`diag_clqrows` 60 秒、`real_thread_cpu`、`sympre0.rs` の `SYM_TIME`、`REFLSYM_TIME` 20 秒。
- 既定で切の試作: `MINREL` (10 秒)、`TIGHTEN_VUBS` (1 秒)、`ROOT_LMIP` (2 秒)、`CUTCONF` (0.1 倍)、`SBCAND_FULL` (60 秒)、`TREE_RACE` (5 秒)、`TPRE` (5 秒)、`ROBUST_LNSFREQ` (停滞 5 秒)、`OBJPROP_REDO` (`objredo_secs`、0.2 倍)、`CUT0_RETRY`、`GAP2_ZEROCAP`、`RESTART_FIRST_LPW`、`ROBUST_ROOTIPM`、`TREE3_*CAP`、`ROOTCAP` の `d`、`SUBCAP`、`SNFMODK_TIME`、`MPSEP_*`、`HO4_NODECAP`、`BG_CUTS_LP_CAP`、`S6_CUTLP_TCAP`、`CUTHARD`、`LOSE6_3_JOINSTOP`、`HYBRID` の `a`、クロスオーバーの修復の 10 秒 (`XO_MIP_REPAIR`。LP の求解だけの道は別)。
