# 束 A の決め打ちの値を消す (2026-12-24、SBQUOT)

HEAD5 の依頼 (利用者の方針 2026-12-24「なくせる値はギリギリまでなくして成果型にしたい」)。対象は
`analysis/dynparam_20261223/removable.md` の束 A のうちカット以外。A1 は既定で通らない道 (値と枝をまとめて消す)、A2 は判断を一度も変えない門。
カットの分は SWEEP-CUTS。

**既定の道筋は変わらない。** 1T の 48 問で状態・ノード数・目的値・下界と tick の行が全部一致した (下の「確かめ」)。

消す前の版は `4412f8465` (上流の `ce3b41669` を取り込む前)。前の形で走らせたいときはこの版を build する (下の環境変数は、消した後の版では何もしない)。

## 消したもの

src は 24 ファイル、+503/−5790 行 (差し引き −5287 行)。src が読む `ENOMOTO_*` の名前は 142 個減り、1 個増えた (`ENOMOTO_T_CHUZR_HEAP_MIN_M`、
`CHUZR_SHORTLIST_AUTO_MIN_M` の改名)。

`removable.md` の行で数えると、A1 は 38 行のうち 32 行を消した (`*_SCALE_MIN_RANGE` は 4 つのうち 2 つだけ)。残りは、残した 5 行と、もう src になかった `HSTREE`。
A2 は 23 行のうち 4 行を消し (`REPROBE_ROUNDS` は 2 か所のうち 1 か所だけ)、19 行を残した。

| 組 | src の行 | 消した道 |
|---|---|---|
| 1. LP | +124/−1302 | LU の古い時計、chuzr の短縮リスト、x_B の標本の検査、部分 tau の適応、尺度の幅の mode 0、`run_phase` と部分価格付け |
| 2. 前処理 | +259/−4072 | 主の求解の古いプロービング (CLQPRB・EQUIV2・PREPAR ほか)、前処理の LP プロービング、列挙の行数の上限・繰り返し |
| 3. 再スタート・分枝・LCG・OBJPROBE | +77/−307 | 0.01 に置き換わっていた再スタートの割合 4 つ、RAMP の σ ≥ 0.5 の切り替え、LCG の `p`・`y`、カットのループのプロービング |
| 4. A2 | +31/−97 | 下の表の 4 組 (値は 5 つ) |

### A1 (値の名前)

- **LP**: `SYNTH_CLOCK_FACTOR`・`_MIN_UPDATES`・`_LARGE_M`・`_LARGE_REF_M`・`_DENSE_FRACTION`・`_MID_TAU_FRACTION`・`_MID_REF_MULT`、`TICK_BUILD_M_COEF`・
  `_LU_COEF`・`_FLOP_COEF`、`DENSE_BLOCK_TICK_FRACTION`、`LUCLOCK_G_*`、`CHUZR_SHORTLIST_K`・`_AUTO_K`・`_AUTO_DIV`・`_AUTO_K_MAX`・`_MIN_POOL_FACTOR`・
  `_MAX_LEN_FACTOR`・`_MAX_LEN_SLACK`、`XB_CHECK_FULL_EVERY`・`XB_DRIFT_SAMPLE_K`・`_GUARD`、`PARTIAL_TAU_COST_EMA`・`_PROBE`・`_PROBE_MAX`・`_ADAPTIVE`、
  `SIMPLEX_SCALE_MIN_RANGE`・`MIP_ROOTLP_SCALE_MIN_RANGE`、`PARTIAL_PRICING_THRESHOLD`・`_GROUPS`。
  切り替えの印は `ENOMOTO_LU_REFAC_BAL`・`ENOMOTO_SIMPLEX_LUCLOCK`・`ENOMOTO_HANDOFF_INCREMENTAL`。
  使われなくなった `SteepestEdgeState::update_after_pivot` と、そのテスト 1 本 (`steepest_edge_weights_match_brute_force_recompute`) も消した。
- **前処理**: `ENUM_ADAPT_ROWS`・`_MID`・`ENUM_ROWS`・`ENUM_FAILS`、`CLQPRB_G_MIN`・`_S_RHO`・`_N_FRAC`・`_H_*`・`_TIME`、`PREPAR_*` (7 つ)、`probe:32`、
  `PRESOLVE_WORK_EQUIV2`・`EQUIV2_PWORK_CAP`・`_GIVEUP`・`PROBE_EQUIV2_*`・`EQUIV2_CUT_*`、`lp_probe:200〜2000`・`PRESOLVE_WORK_LP*`・`LP_PROBE_*`、`WC_LOCKFILL`、
  `PROBE_ADAPT_*`・`PROBE_BASE`・`PROBE_USELESS_MAX`・`PROBE_STRENGTHEN_TOL`。
  印は `CLQPRB`・`PROBE_EQUIV2`・`PREPAR`・`PRBCMP`・`PRBDUAL`・`PRBWORK`・`PRB_RESUME`・`PRB_TABLE`・`PROBREP`・`PROBE_*`・`IMPLAGG`・`ENUM_ADAPT`・`ENUM_PRESOLVE`・
  `ENUM_WHERE`・`EQUIV2_CUTS`・`LP_PROBE_*`・`LPPROBE_*` など。
  主の求解のプロービングは PRELCG `P` が置き換えている。古い `probe()` はサブ MIP の分だけを残した。
- **再スタート**: `RESTART_FAC` 0.025・`EARLY_RESTART_FRAC` 0.025・`TREE_RESTART_FRAC` 0.05・`TREE_RESTART_INC2_FRAC` 0.1。既定の `RSTLOOSE` `t` で、どれも
  `RESTART_FIRST_FAC` 0.01 に置き換わっていた。`t` は常に入の形になり、`RSTLOOSE` の既定は `tpci` → `pci`。後ろの 2 つは一覧になかったが、同じ形なので一緒に消した。
- **分枝**: `ramphcs` (σ ≥ 0.5) と `CW_DYN_RATE` 0.7 (`CONFLICT_WEIGHT_RAMP_HCS`・`CONFLICT_WEIGHT_DYN`・`LIT_EXPLAIN=auto`)、`hybrid_x` の打ち切りの率の床 0.01。
- **LCG**: `lcg_use_share` (`LCGBANK` の `y`、`LCGTHREAD` の `p`)。
- **OBJPROBE**: カットのループの中のプロービングの `OBJPROBE_GIVEUP` 400・`_GAP` 0.1・`_P_STREAK` 3・`_MAX_COLS` 1000・`_CALL_SECS` 5 (`OBJPROBE_P`・`OBJPROBE_GATE`)。

### A2 (値の名前)

| 値 | 外した後の止まり方 |
|---|---|
| `PRESOLVE_WORK_PROBE_SUB` 5e8 | サブ MIP のプロービングは、伝播で読んだ行の長さの上限 `PROBE_WORK` と時間の安全網で止まる |
| `ORBPP_REPROBE_ROUNDS` 5 (`orbpp_reprobe`) | 固定が出なくなるか、手間の上限 `ORBPP_REPROBE_WORK` で止まる |
| `SUBFIX_TRIES` 5 | やり直しは、達した固定率が前の回より下がる間だけ続ける (下がらなければ同じ所の繰り返し) |
| `TREE_START_NODES` 8・`TREE_HOLD_SECS` 1.0 (4T) | 従を始めてから渡し始めるまでの控えをなくした。既定の `PARIDLE` `h` で、待つ従が出れば控えは終わっていた |

## 残したもの

**一覧では A だが、既定で通る・効くと分かったもの**

| 値 | 理由 |
|---|---|
| `XO_MEGIDDO_TIME_FACTOR`・`XO_REPAIR_TIME_FACTOR` | LP だけを内点法 + クロスオーバーで解く道で通る |
| `FIXPOINT_RELTOL_PRR` | 既定の `PRR_TIGHT` `o` で通りうる (P58 で 0 回だっただけ)。許容誤差でもある |
| `FJ_POOR_GAP` | 根の RENS と 4T の解発見スレッドを起こす判定 (`fj_poor`) で既定で読む |
| `FJ_LP_REPAIR_MAX_VIOL` | FJ_P3 は既定で入なので、FJ の LP 修復で既定で読む |
| `PROOF_DENSITY` | 側別に移す判定は既定で通らないが、同じ値が「密な証明をプールに入れない」判定でも使われ、こちらは既定で通る |
| `avg_node_iters` の仮の 1000 | 強分枝・ノードの LP では上下の切りに隠れるが、SUBFIX の予算 (20 倍 + 1 万) では隠れない |
| `SUBFIX_LOW` 0.1 | P58 の 48 問では外しても道筋が同じだが、supportcase33 では根の RENS が固定率 0.00 のまま終わり、この門がサブ MIP を止めている。外すと道筋が変わった (下の「確かめ」) |
| 観測がないときの平均 1.0 | 判断は変えていないが、最初の観測の前に返す値が要る。0 にすると分数の違いが点数に出なくなる |

**止める役の上限なので残すもの**: `PRESOLVE_WORK_BUDGET`、`CONFLICT_TIME_FRAC`、再帰の最小化の上限 (20 × 組 + 100)、`PARALLEL_KEPT_TRIES` (外すと群の大きさの 2 乗)、
`LIFTSPP_GROW` (toguru で非零が 1200 万になる所を止める)、`ROOT_OBJ_PROBE_GIVEUP` (外すと時間上限の 2 割まで試し続ける)、`FT_BUMP_LIMIT_FACTOR`・`FT_BUMP_LU_RATIO`
(LU の更新の詰め物の上限)、`finclean` の側の `ORBPP_REPROBE_ROUNDS` (手間の上限がない)、`WC_CAPFIX` (伝播の手間の上限)、
`FIXMORE_ROUNDS`・`HO2_GOBJ_PASSES`・`TREE_LEARNED_MAX`・`PLUNGE_DEPTH_MAX` (`removable_branch.md`)。

**ほかの理由**

| 値 | 理由 |
|---|---|
| `DENSE_SWITCH_AUTO_*` | P58 に行 1 万以上で LU が密な問題がないだけ。大きい LP の速さのための切り替えで、P58 では要否を決められない |
| `PROP_FIXPOINT_PASSES`・`PROBE_PASSES` | 外すと変わる問題がある (swath1、サブ MIP の 0.14%) |
| `LPSCALE_MIN_RANGE`・`XO_MIP_SCALE_MIN_RANGE` | 別の試作の中の値 |
| `ENOMOTO_MIP_HSTREE` | もう src になかった |

## 注意

- 上流の `20f960d2f` を取り込むとき、試作 `ENOMOTO_MIP_OUTCOME_PRE` の `probe` のうち、古い `probe()` に入っていた分は落とした。`probe()` を通るのはサブ MIP だけで、巡は 1 回
  なので、もともと効かない所。主の求解で効く `prelcg.rs` の側は残っている。
- 主の求解の列挙は `PRBENUM` の `b` (既定) の形だけになった。`PRBSIMPLE=0` で手間の上限に届いた後の列挙 (行数の上限つき) と、`PRBENUM=0` の列挙はなくなった。
  どちらも既定では通らない。
- `PRBSIMPLE`・`PRBENUM` など、ほかの子が使っている印の既定の動きは変えていない。

## 確かめ

「前」は上流だけの版、「後」はそれに束 A の削除を取り込んだ版。最後の確かめは上流 `20f960d2f` に対して行った。途中の段の確かめは、その段の版を書く。

- **1T の道筋** (`cmp.py`): P58 のうち 900 秒までに解ける 48 問、種 1。状態・ノード数・目的値・下界・根の下界と、
  ログの tick の行 1028 行が全部一致。
  途中の段 (LP の組・前処理の組・全部・上流 `ce3b41669` を取り込んだ版) でも、毎回 48 問とも一致。
- **LP だけ** (`lpcmp.py`、P58 の LP 緩和 58 問、LP の組だけを消した版): 単体法は一致。内点法 + クロスオーバーは 2 問 (neos-827175・physiciansched6-2) で
  目的値の最後の桁が違うが、同じ版どうしでも揺れる。
  `lp_simplex.txt`・`lp_ipm_crossover.txt` の gen-ip002・gen-ip054 の「違う」は、整数の境界を残したまま解いていた台本の誤りで、直した版では 3 回とも一致。
- **P58 の外の難しい 20 問** (`hard.py`、1T・300 秒、`hard_t1.txt`、取り込む前の版): 18 問が一致。解けた問題は全部を、時間切れの問題は同じノード数の行
  (LP・強分枝・発見法の反復の数、上下界) を比べた。違った 2 問は次のとおり。
  - supportcase33: `SUBFIX_LOW` を外したため。戻した版では一致した。P58 だけの数えでは「一度も効かない」に見えていた値。
  - physiciansched3-3: **判定できない**。前の版どうしでも LP の反復の数が走りごとに変わる。
  - 時間切れの問題は、止まった所までしか比べていない。csched007・supportcase33 のように、同じノード数の行が少ない問題もある。
- **早めの再スタートの関門の 0.01**: この 20 問の前の版のログでも、割合が足りずに止まった回は 0。関門が止めた 2 回 (dano3_5・swath3) は、新たな固定が閾値を
  越えていて (7 本 > 1.2、234 本 > 16.5)、ほかの条件 (再スタートの回数など) で止まっている。ログの `RSTQ h: … below the early restart threshold` の文は、この場合は正しくない。
- **4T** (`hard.py`、`hard_t4.txt`、上流 `ce3b41669` に対して): 走りごとに道筋が変わるので、結果と秒だけを見た。19 問を 1 回、うち 12 問をさらに 3 回。解けた走りの
  目的値は全部一致。(秒 + 10) の比は 18 問 (どちらも解けない supportcase26 を除く) で 1.011 [0.979, 1.049]。差は見えないが、数 % の差がないとまでは言えない。
  大きいのは fastxgemm-n2r6s0t2 1.22・supportcase33 1.17 で、どちらも前の版だけでも走りごとに大きく揺れる (supportcase33 は 84〜200 秒)。
- **check_default**: 6 問とも基準と一致 (push の前に上流 `aebd320a8` も取り込んだ版でも一致)。
- **fuzz 一式**: 1T・4T とも 15 本で不一致 0。
- **cargo test**: push の前に `scripts/push_checked.sh` で通す (1T で全部、4T で `mip::`)。

## 関門と閉じた試作 (続き、2026-12-24)

早めの再スタートの関門の 0.01 を外し (`RSTQ` の `h` の形を既定の道にして印は消した)、閉じた試作 LUWARM・AGEFIT・SBDEGEN・RSTROB も消した (一覧は analysis/cleanup_20261223 の 3.1 節)。
関門が割合を見ないのは、後ろで ROOTRESTART2 が決めるときだけ。サブ MIP と ROOTRESTART2 を切ったときは前と同じ。

版: base = 束 A だけがない版 `f1f1719c7`、a = 束 A を消した先頭 `56afa6693`、h = a + 関門、c = h + 閉じた試作 (`7317273da`)。1T・種 1。

- **P58 の 48 問** (`cmp.py`): base/a・a/h・h/c とも違う 0 (tick の行 1028)。
- **難しい 20 問** (300 秒、`hard2_base_a.txt`・`hard2_a_h.txt`・`hard2_h_c.txt`): 17 問は 3 組とも一致。残りの 3 問は次のとおり。
  - cmflsp50-24-8-8: 根の発見法の反復の数だけが違い、それを除けば違う行は 0。base どうしでも同じように揺れる (`hard2_base_base.txt`)。
  - net12: 1 行だけ。a の版は止まる直前 (298.85 秒) に、同じノードの LP を 1 本多く解いた時点の行を出していた。ほかの行は一致し、a だけが違う (base と h は同じ値)。
  - physiciansched3-3: base どうしでも揺れるので**判定できない**。
  - 時間切れの問題は、ノード数が同じ行だけを比べている。csched007 は組により 1〜3 行しかない。
- check_default は h・c とも一致。fuzz は c で 1T・4T 各 15 本、食い違い 0 (a・h では回していない)。
- 上流 `16b3f7983` を取り込んだ版 (`8d1850401`): 消す前後で P58 の 48 問が全部一致 (tick の行 1028)、check_default 一致、fuzz 1T・4T 各 15 本で食い違い 0。その後に取り込んだ上流の分は cargo test だけ。
