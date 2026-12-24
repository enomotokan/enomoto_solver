# LP の領域の決め打ちの値の一括のふるい (数えだけ、2026-12-23)

unhandled.tsv の領域 lp (51 行) と stage1_FVQq_lp.md の `?` の行を、道筋を変えない数え (`ENOMOTO_MIP_DYNCOUNT=1`、`src/mip/dyncount_lp.rs`) でふるった。試作はしていない。

## 1. 結論

- 残す候補は 5 組 (3 節)。どれも「判断がよく変わる」ことまでは数えで分かったが、**秒の得はまだ測っていない**。
- 取り分の天井は低い。双対の主ループの時間は全体の 32% (861 / 2696 秒)。そのうち時間を直接測った手間は、打ち切り値の検査が全体の 1.1%、通常の分解 0.75%、軸の順の再利用 0.39%、`x_B` のずれの検査 0.31%、`d` のずれの検査 0.01%。
- 停滞・巡回の対処の値 (停滞の上限・最大改善・プラトー・破棄の巡回・前向きの Harris・主単体法の打ち切り) は、P58 では 1 回も発火しない。型 (d)。
- 根の LP の内点法・クロスオーバーの値は、P58 の 1T では全部通らない (内点法の呼び出しが 0 回)。型 (d)。

## 2. 測り方と限り

- P58 × 1T × 120 秒 × 種 1、4 本並列。結果は `sweep_lp/res_lpc2_*.jsonl`、鍵ごとの集計は `sweep_lp/summ_lpc2.txt` (`python3 sweep_lp/summ.py`)。
- 1 回目 (`res_lpc1_*`) は G5SEQ の印が尺度の比べの道を通る求解を数え落としていたので、印を直して取り直した。下の数字は 2 回目。ほかの鍵の割合は 1 回目とほぼ同じ。
- check_default は既定・`DYNCOUNT=1` とも 6 問一致 (`sweep_lp/check_default_*.txt`)。
- 「半分・2 倍なら変わる」は、その時点の状態での判断の違い (1 手先)。値を変えて走らせた結果ではない。発火すると状態が戻る値 (`DEGEN_SHIFT_RUN` など) の 2 倍側はこの数えでは分からない。
- サブ MIP・強分枝の子・裏のカットの LP も数える (主の木だけではない)。並列の走なので、秒は割合の目安だけに使う。
- 仕上げ (`polish_with_true_bounds`) の反復は `lp_iters` に入らず、`lp_us` には入る。mzzv42z の既定は境界の反転の後の仕上げが約 2 万反復空回りするので、反復あたりの秒と手間の割合が膨らむ (TABROWS の指摘、[pivlimit.md](pivlimit.md) 4 節)。net12 も同じ疑いがある。この 2 問の割合は個別に使わないこと。
- 種 1 だけ、P58 だけ。大きい問題や 4T の同時実行で効くかは見ていない。

## 3. 残す候補 (上位 5)

| 順 | 値 | 判定した回 | 半分なら変わる | 2 倍なら変わる | 1% を超えて変わる問題 | 道筋 | 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `U_HYPER_ABORT_FRACTION` 0.25・`FTRAN_U_HYPER_DENSITY` 0.1・`_TAU_DENSITY` 0.1 | 超疎の U 段 270 万・密度の判定 1416 万 ×2 | 密度 10.7% / 9.0% | 17.2% / 14.8% | 52〜54 | 同じ (コードの注記でビット一致・手間も同じ) | 超疎の U 段の 33% が途中で打ち切って全走査に移る (ran14x18-disj-8・neos-860300・neos-911970 では 9 割超)。打ち切りが続く問題では超疎を試さない、という動的な決め方ができる |
| 2 | `BTRAN_HYPER_FRACTION` 0.1・`BTRAN_L_SCATTER_FRACTION` 0.1 | 777 万・2062 万 | 10.9% / 5.8% | 26.2% / 9.1% | 33〜51 | 変わる (7 節。`BTRAN_HYPER` は値がビット一致だが手間の数えがずれ、`L_SCATTER` は足す順が変わる) | 2 倍側の境に多い。1 と同じく実際の手間で選べる |
| 3 | `PRICE_LIST_DENSITY` 0.1・`PRICE_DENSE_RESULT_RATIO` 1.0・`XB_LIST_DENSITY` 0.3 | 1285 万・444 万・1416 万 | 6.2% / 10.6% / 2.0% | 14.7% / 6.2% / 8.0% | 14〜52 | 同じ (注記でビット一致) | 反復ごとの行・列の走査の形の選び。値は秒だけに効く |
| 4 | `ENOMOTO_T_EXT_CUTOFF_EVERY` 8 | 検査 241 万、止めた 17.6 万 | (間隔) | (間隔) | 検査の手間が LP の 1% 超: 40 | 変わる (止まる反復がずれる) | 検査の手間が LP の 3.4% (nw04 13%・neos-1456979 8%)。遅れて無駄になる反復は、数えると全反復の 6.7%・LP の秒の 3.5% (6 節。止めた 1 回あたり 6.0 反復。neos5・assign1-5-8 で大きい)。検査が重い問題は広げ、軽くて止まる問題は狭める余地が両側にある |
| 5 | `PIVOT_SEARCH_LIMIT` 64 (HiGHS は 8) | 軸の選び 2195 万 | 15.0% (32 列なら別の軸) | 22.1% (64 で止めた回。上限) | 29 | 変わる (軸が変わると丸めが変わる) | 通常の分解は全体の 0.75% だが、LP の時間の 1 割を超える問題が 3 つ (10teams 12.5%・neos17 10.9%・cvs16r128-89 10.5%)。fill との釣り合いで決められる |

1・3 は道筋が同じまま秒だけが変わるので、結果の比べが速く、雑音も小さい。値の切り替えは環境変数 (`ENOMOTO_T_*`) があるので、作り込む前に半分・2 倍の秒を直列で測れば天井が分かる。その秒が LP の 1〜2% に届かなければ (c) として閉じるのがよい。

次点: `EXPECTED_DENSE_FRACTION` 0.35 (半分 24.9%・2 倍 21.3%。密の道でビットが同じかは未確認)、`CHUZR_HEAP_ADAPTIVE_RATIO` 1.0 (半分 13.3%・2 倍 14.5%。同点の選びが変わりうるので道筋が動く)、`REBUILD_FILL_LIMIT` 1.25 (試した 1.79 万回の 23% が fill で断られる。試しの手間は全体の 0.39%)。

## 4. 外したもの

### 4.1 既定の道で通らない (コードから)

| 値 | 理由 |
|---|---|
| `SYNTH_CLOCK_MIN_UPDATES`・`_LARGE_M`・`_LARGE_REF_M`・`_DENSE_FRACTION`・`_MID_*`・`TICK_BUILD_*` | 再分解は `ENOMOTO_LU_REFAC_BAL=k` (既定) の釣り合いで決める |
| `FT_BUMP_LIMIT_FACTOR`・`FT_BUMP_LU_RATIO` | 同上 (双対側)。主単体法の引き継ぎでは通るが、当たりは 0 回 |
| `XB_CHECK_FULL_EVERY` | 標本の検査が既定で切 |
| `CHUZR_SHORTLIST_AUTO_K`・`_DIV`・`_K_MAX`・`_MIN_POOL_FACTOR`・`_MAX_LEN_*` | 遅延ヒープを使う (既定) ので短いリストは使わない |
| `PARTIAL_TAU_COST_EMA`・`_PROBE`・`_PROBE_MAX` | `PARTIAL_TAU_ADAPTIVE` が既定で切 |
| `PARTIAL_PRICING_THRESHOLD`・`_GROUPS` | `run_phase` の中だけ。既定では `run_phase2_incremental` を使う |
| `*_SCALE_MIN_RANGE` (根・冷えた LP) | 既定は均衡の改善の係数で決める |
| `XO_MEGIDDO_TIME_FACTOR`・`XO_REPAIR_TIME_FACTOR` | G5SEQ の道では共有の下界を付けるので上限なし |

### 4.2 HiGHS と同じ (H)

`COST_PERTURB_LARGE_COST`・`_BOXED_FRACTION`・`_FEW_BOXED_COST_CAP`・`_ZERO_COST_SCALE`、`DENSITY_AVERAGE_MULTIPLIER`、`SYNTH_CLOCK_MIN_UPDATES`。`FTRAN_U_HYPER_DENSITY` の 0.1 も同じ値だが、道筋が同じまま測れるので 3 節に残した。

### 4.3 判断が変わる問題がほとんどない (型 d)

| 値 | 数え |
|---|---|
| `STALL_LIMIT_*` | 上限の半分にも 0 回 (137 万求解) |
| `GREATEST_IMPROVEMENT_*` | 使った反復 0。閾値が半分でも 284 反復 (10teams・h80x6320d) |
| `INFEASIBLE_PLATEAU_*`・`PLATEAU_OBJ_REL` | 上限の半分にも 0 回 |
| `DISCARD_CYCLE_LIMIT` 50 | 連続が 25 に届いた回 0 (破棄そのものは 3961 回) |
| `H2_TROUBLE` 5 | 判定の道に入った反復 0 |
| `PRIMAL_STALL_LIMIT_*`・`PRIMAL_FROZEN_ITERS`・`_NO_IMPROVE_ITERS`・`_RISE_LIMIT` | 引き継ぎ 2542 回で発火 0 (停滞の半分に届いたのが mas74 の 1 回) |
| `FT_MAX_UPDATES*` | 上限に 2 回、半分に 31 回 (全 1537 万反復) |
| `10 × avg_node_iters`・20000 | 109 万ノードで上限 1 回 (mas76)、半分以上 0 回 |
| `50 × node_lp_ticks`・0.5e9 | `nodelp_cap` は mc11 の 1 回 |
| `RESIDUAL_CHECK_MULTIPLIER`・`FT_CHECK_INTERVAL` | `d` の検査 1487 回で発火 0、手間は全体の 0.01% |
| `DENSE_SWITCH_AUTO_*` | 切り替え 0、半分・2 倍でも 0 |
| `CHUZC1_TOPK` | 使った 5250 回のうち、止まった位置が 64 以上は 31 回。使う問題は 12 |
| `CHUZC1_FAST_PROBE` | ns1116954 だけ |
| `PREFETCH_*`・`PARTIAL_TAU_MIN_M`・`FLIP_TRACK_MIN_M`・`XB_CHECK_CADENCE_LARGE_*`・`CHUZR_SHORTLIST_AUTO_MIN_M` | 行 5000〜2 万の境に入る反復があるのは 7 問 (全反復の 1.7%)、列 5 万以上は 4 問 |
| 尺度の行の下限 (`*_SCALE_MIN_M` 10000) | 尺度つきで解いたのは 3 問・5 回 |
| `G5SEQ_SIZE`・`G5SEQ_C` | 大きい入口 (5 万以上) は 12 問・20 回だが、反復の上限に届いた回 0、上限の半分以上が 1 回 (mzzv42z) |
| `IPM_*`・`XO_*`・`DUAL_*`・`REFACTOR_WORK_FACTOR`・`MAX_BORDER`・`LI_*`・`MEGIDDO_*` | 内点法の呼び出し 0 回。P58 の 1T では測れない。調べるなら根の LP の重い別の問題の組と 4T が要る |

### 4.4 手間が小さいか、損得が道筋で決まる (型 a・c)

| 値 | 数え | 判定 |
|---|---|---|
| `DEGEN_SHIFT_RUN` 10 | 10 に届いた回 7.2 万 (41 問)、5 に届いた回 18.6 万 (45 問) | よく働くが、費用をずらした得はずらさない場合と比べないと分からない (a)。3 節の候補の後に見る |
| `COST_PERTURB_BASE`・`PERTURB_FACTOR` | 摂動を入れた求解 7.9 万 (58 問) | 効くが (a)。analysis/lpiter_20261222 に調べあり |
| `XB_CHECK_CADENCE` 20 | 26.6 万回の検査で再分解 1131 回 (0.4%)。手間は全体の 0.31% | (c)。検査をなくしても 0.3% が天井 |
| `REUSE_MAX_BACKOFF`・`_SHIFT_CAP` | 見送り 3482 回 (39 問) | 既に成否で動的。(c) |
| `clamp(10, 500)` (強分枝の反復の上限) | 下限は 142 回。上限は半分で 3407・2 倍で 1236 回 (87.6 万回のうち 0.39%・0.14%) | 全体では少ないが、cvs16r128-89 (2 倍 90%)・30n20b8 (半分 99%)・graph20-20-1rand に集中。得は反事実 (a)。強分枝の領域の担当に渡す |
| `avg_node_iters` の 1000 | 仮の値を返した回 6573 (57 問、強分枝の数えの印の呼び出しも含む) | 強分枝では上限 500 で切られ、ノードの LP では下限 20000 で切られるので、半分・2 倍でも同じ。(d) に近い |
| `SPARSE_PATH_MIN_M` 300・`CHUZR_HEAP_ADAPTIVE_MIN_M` 300 | 行 150〜600 の反復が全体の 26% (37 問) | 境に入る問題は多いが、道ごとの秒はこの数えでは分からない。3 節の 1〜2 の秒の測りに含めて見られる |
| `R_SPARSE_MIN_ETAS`・`DENSE_INPUT_FRACTION`・`BORDER_*` など LU の経路 | R は半分 5.9%・2 倍 2.7%。稠密の入力 8 問・縁付き 14 問の分解がある (半分・2 倍は数えていない) | 分解は全体の 0.75% なので天井が低い (c) |

数えていないもの: `STABILITY`・`LI_PIV_REL*`・`XB_DRIFT_ESCALATION_STEP` (許容・安全の側で対象外)、`DENSE_ETA_FRACTION`・`TAU_GP_FRACTION`・`DENSE_RHS_FRACTION` (印を置いていない)、`NODELP_BG_MIN` (共通の表の `nl_bgmin_win` にある)。

## 5. 鍵の読み方 (FVQq の台本用)

`*_judge` = 判定した回、`*_half` = 半分なら変わる回、`*_2x` = 2 倍なら変わる回。この形でないもの:

| 値 | 判定 | 半分 | 2 倍 |
|---|---|---|---|
| `STALL_LIMIT` | `lp_solves` | `stall_half` | `stall_fire` |
| `GREATEST_IMPROVEMENT` の閾値 | `lp_iters` | `gi_half` | `gi_2x` |
| `INFEASIBLE_PLATEAU` | `lp_solves` | `plat_half` | `plat_fire` |
| `DEGEN_SHIFT_RUN` | `lp_iters` | `degen_5` | (数えられない) |
| `DISCARD_CYCLE_LIMIT` | `disc_1` | `disc_25` | `disc_50` |
| `FT_MAX_UPDATES` | `lp_iters` | `ftmax_half` | `ftmax_fire` |
| `PIVOT_SEARCH_LIMIT` | `piv_steps` | `piv_half_chg` | `piv_limit` (上限) |
| `REBUILD_FILL_LIMIT` | `reu_try` | `reu_ok_gt1125` (余りが半分) | `reu_fill` (上限) |
| `U_HYPER_ABORT` | `uab_run` | `uab_half` − `uab_abort` | `uab_abort` (上限) |
| `CHUZC1_TOPK` | `topk_use` | `topk_k64` | `topk_k128` |
| `G5SEQ_C` | `seq_50k_100k` + `seq_ge100k` | `seq_half` | `seq_cap` |

各鍵の説明は `src/mip/dyncount_lp.rs` の定数の注記にある。

## 6. 候補 4 (`EXT_CUTOFF_EVERY`) の実際の遅れと、次の検査の時を決める形の見立て

数え: `ENOMOTO_MIP_DYNCOUNT=lag` (検査の無い反復でも下界を計り、最初に打ち切り値を越えた反復から止まるまでを数える。手間の時計は戻す)。
P58・1T・120 秒・種 1 (`sweep_lp/res_lag1_*.jsonl`)。数えなし・1・lag のノード数・目的値は、早く解ける 31 問で全部一致 (`sweep_lp/path_cmp.txt`)。

- 越えた後に回した反復は全反復の 6.7%。止めた 1 回あたり 6.0 反復 (初めに 3 節で置いた 3.5 より大きい。打ち切りの検査の前に最適などで終わった LP の分も入る)。LP の秒で重みを付けると 3.5%。
- 検査の手間は LP の 3.4%。合わせた約 7% が得の上限。

### 見立て (モデルの値で、走らせた秒ではない)

問題ごとに「検査 1 回の秒」「1 反復の秒」「越えた LP の数」を数えから取り、遅れは間隔 − 1 に比例、反復の数は間隔で変わらないと置いた。無駄 (検査 + 遅れ) が LP の秒に占める割合:

| 決め方 | 無駄 |
|---|---|
| 固定 2 / 4 / 8 / 16 / 32 | 18.0 / 10.5 / 8.4 / 10.6 / 18.2% |
| 問題ごとに最良の固定 (2 のべき) | 5.3% |
| 越える時を予測 (越えた LP ごとに検査 1 回・遅れ 0) | 0.4% |
| 同 (検査 2 回・遅れ 1) | 1.5% |

- 固定の値としては今の 8 が 2 のべきの中で最良で、全体で別の固定値に替える得はない見込み。良い間隔は問題で逆を向く: 検査の軽い neos5・assign1-5-8・blend2・gen-ip002 は 2、検査の重い neos-1456979・30n20b8・10teams・cvs16r128-89 は 32。
- 問題ごとに決めると LP の約 3% (全体の約 1%)、予測で決めると LP の約 7% (全体の約 2%) が天井。

### 作れるか (コードからの見立て、未試作)

- 双対の目的値の 1 反復の伸びは「双対の歩幅 × 出る行の実行不能の量」で、BFRT では通り過ぎた区間ごとの和。どちらも反復の中で既に求めているので、足す手間は数回の積和で済む見込み。
- 直近の正しい下界 + それ以後の伸びの和を推定値とし、推定値が打ち切り値を越えた反復で正しい検査をする。止めるかは今と同じ正しい検査だけで決めるので、推定が外れても誤って止めることはない。
- 外れて空振りしたときは、検査 1 回の手間と 1 反復の手間 (どちらも手間の単位で、秒ではない) の釣り合いで次の検査を延ばす。推定が低すぎて越えたのを見落とす場合に備え、同じ釣り合いで間隔の上限も決める。これで固定の 8 がなくなる。
- 懸念: 費用の摂動・シフトがある間は、伸びが摂動した費用のもので真の費用の下界とずれる。下界が −∞ になる基底 (境界が無限の列の被約費用の符号が逆) では推定できない。この 2 つがどれだけあるかで、7% のうちどれだけ取れるかが決まる。試作の前に、推定と正しい検査の食い違いを数えるのがよい。

**その後 (2026-12-23、引き継いだ担当)**: 試作 `ENOMOTO_MIP_CUTOFF_PRED=1` は [cutpred_20261223](../cutpred_20261223/README.md) の形 (比の補正なし、下界が −∞ の間は検査と反復の手間が釣り合うまで待つ) に作り直した。
`DYNCOUNT=lag` の `cp_*` の鍵は消し、代わりに `DYNCOUNT=pred` (`pr_*`・`p8_*`・`ps_*`・`pe_*`) で数える。`sweep_lp/pred_count.txt` は作り直す前の版 (1cbdddbec) のもの。
