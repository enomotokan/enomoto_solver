## 木の中の LP (単体法)

段 1 の一覧のうち、MIP の木の中で解く LP (ノードの LP・強分枝の子の LP・カットを足した後の解き直し) で効く単体法の値。
主に傾き・切片の双対単体法 (src/simplex/slope_intercept_dual.rs)、基底の核 (basis_kernel.rs)、疎 LU (lu.rs)、MIP 用の包み (src/simplex/mip_lp.rs)、
ノードの LP の上限 (src/mip/solver.rs)。判定は README の 1・2 節に従った。`ENOMOTO_MIP_NODELP2`・`NODECAP0`・`HO4_*`・`NODECUT_LIVE`・
`DSE_WEIGHT_CHECK`・`SIMPLEX_GROW_TA`・`TINY_SKIP`・`HARRIS_WIDE`・`NOISE_RESET`・`WARM_SING_REPAIR`・`ROOTSB` など `env_str!` の試作の枝と、
既定 0 で切の値 (`PAR_FTRAN_MIN_M`・`PIVOT_ESCALATION_STEP`・`PIVOT_ESCALATE_FEW_UPDATES`・`CHUZR_SHORTLIST`・`DENSE_SWITCH_FRACTION`・
`XB_DRIFT_SAMPLE_K`・`XB_DRIFT_REL_K`・`XB_DRIFT_MIN_UPDATES`・`TINY_DROP` など)、診断は除いた。行の場所の `sid` は slope_intercept_dual.rs、`bk` は basis_kernel.rs。

### ノードの LP・強分枝の LP の上限 (src/mip/solver.rs)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `run:10*avg_node_iters` / `20_000` | src/mip/solver.rs:22948 | 10 倍、最低 20000 | ノードの LP 1 回の反復の上限 | N | eff | ○ | 平均に比例するので半ば動的。超えると全スラック基底から解き直し |
| `run:50*node_lp_secs` / `0.5` | src/mip/solver.rs:22955 | 平均の 50 倍、最低 0.5 秒 | ノードの LP 1 回の壁時計の上限 (超えたら全スラック基底から解き直し、また超えたら LP なしで分枝) | M analysis/highs_only_20261105/G4.md | eff | ○ | 既定 (`DET1T` の `l`) では下の手間の上限が本体で、壁時計は 10 倍の安全網 |
| `run:50*node_lp_ticks` / `0.5e9` | src/mip/solver.rs:22969 | 平均の手間の 50 倍、最低 0.5e9 | ノードの LP 1 回の手間の上限 (`ENOMOTO_MIP_DET1T` の `l`、既定) | M analysis/det1t_20261120/README.md | eff | ○ | 最初のノード (平均なし) は最低値で切られやすい (G4.md・nodewarm_20261129 の 30n20b8)。1T の決定性のため手間で数える |
| `run:cap*10` | src/mip/solver.rs:22976 | 10 | 手間の上限を使うときの壁時計の安全網の倍率 | M analysis/det1t_20261120/README.md | safe | × | |
| `avg_node_iters:1000` | src/mip/solver.rs:28221 | 1000 | ノードの LP がまだ無いときの平均反復の仮の値 (強分枝・潜り・上限の基準) | N | th | ○ | 最初の 16 回の重い/軽いの判定にも入る (下の `NODELP_HEAVY`) |
| `ENOMOTO_T_MIP_SB_ITERMULT` | src/mip/solver.rs:31477 | 4.0 | 強分枝の子の LP の反復の上限 = 4 × 平均 × (1 + 20/ノード数) | S (SCIP は 2 倍) + M analysis/mip_opt_eval_20261011.md | eff | ○ | 2 → 4 で 40 問 SGM −1.7% (5 台)。analysis/relps_20261127/scip_compare.md に SCIP との対比 |
| `select_branch:20/nodes` / `clamp(10,500)` | src/mip/solver.rs:31477 | 20、10〜500 | 強分枝の上限の序盤の増し分と上下限 | S (SCIP `inititer` の式・`maxinititer` 500) | eff | ○ | 上限 500 は大きな LP で子の値が親のままになる (ROOTSB の試作の動機、disj_20261119 の 9 節) |
| `ENOMOTO_T_MIP_NODELP_HEAVY` | src/mip/solver.rs:23070 | 100.0 | 平均反復がこれ以上のスレッドを「重い」とし、ノードの LP を BFRT の組の進め方 (`NODELP_BFRT_GROUP=h`、既定) に切り替える | M analysis/lpwarm_20261211/README.md・analysis/node_lp_20261106.md | th | ○ | 一度重いとすると戻らない。平均 100 未満の間は `NODELP_PERTURB=phg` の `g` で摂動・前向き Harris も使わない |
| `ENOMOTO_T_MIP_NODELP_BG_MIN` | src/mip/solver.rs:23069 | 16 | 重い/軽いを決める前に要るノードの LP の回数 | M analysis/lpwarm_20261211/README.md | th | ○ | 16 回未満は平均の仮の値 1000 で `NODELP_PERTURB` の摂動の枝に入る |
| `ENOMOTO_T_MIP_LU_MAX_UPD` | src/simplex/mip_lp.rs:4233 | 64 | 手元の LU を次の LP に渡す FT 更新の回数の上限 (超えたら分解し直す) | M analysis/mip_opt_eval_20261011.md・analysis/lpiter_20261123/README.md | eff | ○ | 32/128/256 で ±0/−1.6/−1.8% (2 回)、1000 は主ループが重くなる。再分解の間隔の MIP 版 |
| `ENOMOTO_T_EXT_CUTOFF_EVERY` | sid:1323 | 8 | ノードの LP を打ち切り値で止めるかを見る反復の間隔 (見るたびに下界を計り直す) | M analysis/hotspot_20261211/README.md | eff | ○ | 間隔を広げると止まる反復が遅れる。近道の使えない基底でだけ重い |
| `ext_check:iter_idx&31` | sid:1289 | 32 反復 | 期限・止めの合図を見る間隔 | N | safe | × | |
| `ENOMOTO_MIP_DL_SLOW:0.032` | sid:1292 | 32 ms / 32 反復 | これより遅い LP は毎反復期限を見る | M analysis/hang_20261129/README.md | safe | × | 期限の前の道筋は変えない |
| `ENOMOTO_MIP_CUTLP_STAGEA` | sid:1263 | 1 | 段階 A の間は進みの判定で打ち切らない | M analysis/worse_dual2_20261212 | th | × | 値を持たない入り切り。一覧に載せるだけ |

### 双対単体法の手間の配分 (再分解・検査の間隔・価格付け)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `FT_MAX_UPDATES_FACTOR` | src/params.rs:260・bk:1078 | 3.0 | 再分解の契機 (4): FT 更新の回数の上限 = max(3m, 300) | M analysis/ft_refactor_trigger_20260922_040850.md | eff | ○ | めったに当たらない安全網。木の中では上の `MIP_LU_MAX_UPD` が先に効く |
| `FT_MAX_UPDATES` (`FT_MAX_UPDATES_FLOOR`) | src/params.rs:71・263 | 300 | 同上の下限。主単体法とクロスオーバーの押し出しでは固定の上限 | M analysis/ft_refactor_trigger_20260922_040850.md | eff | ○ | |
| `SYNTH_CLOCK_FACTOR` | src/params.rs:270・bk:1118 | 16.0 | 再分解の契機 (5): 分解後の求解の手間の見積りが分解の手間の 16 倍に達したら分解し直す | H (HiGHS `updateFactor` の考え方) + M docs/improvement_history.md | eff | ○ | 主な再分解の契機。問題ごとの最良値が違う記録あり (storm・pds-100・uccase12、bk:985) |
| `SYNTH_CLOCK_MIN_UPDATES` | src/params.rs:274・bk:1067 | 50 | 合成の時計で分解し直すのに要る最小の FT 更新の回数 | H (`kSyntheticTickReinversionMinUpdateCount`) | th | ○ | |
| `SYNTH_CLOCK_LARGE_M` / `SYNTH_CLOCK_LARGE_REF_M` | src/params.rs:282・288・bk:1131 | 10000 / 2000 | m ≥ 1 万で係数を √(m/2000) 倍にする | M docs/improvement_history.md・analysis/pds100_s250r10_20260925_123500.md | eff | ○ | 大きな LP だけ。基準 5000/2000/1000 の計測あり |
| `SYNTH_CLOCK_DENSE_FRACTION` / `SYNTH_CLOCK_MID_TAU_FRACTION` / `SYNTH_CLOCK_MID_REF_MULT` | src/params.rs:293・298・302・sid:8400 | 0.3 / 0.002 / 4.0 | FTRAN の密度で上の √m 倍を外す・弱める | M analysis/square41_ex10_20260925_122411.md・analysis/pds100_s250r10_20260925_123500.md | th | ○ | 密度の移動平均で既に動的 |
| `TICK_BUILD_M_COEF` / `TICK_BUILD_LU_COEF` | src/params.rs:792・795・lu.rs:5160 | 80 / 60 | 合成の時計の分解の手間の見積りの係数 | M docs/improvement_history.md・analysis/lu_core_20260924_022917.md | w | ? | 時計の目盛りなので、変えると上の 16 倍の意味が変わる |
| `CAL_BUILD_M_COEF` / `CAL_BUILD_LU_COEF` / `CAL_BUILD_FLOP_COEF` | src/params.rs:804〜806・lu.rs:5189 | 34 / 100 / 3 | 手間の時計 (ticks) の分解の数え方 | M analysis/lpgap_20261126/README.md | w | × | 手間の時計の定義。動的にすると 1T の決定性の物差しが変わる |
| `XB_CHECK_CADENCE` | src/params.rs:190・sid:5731 | 20 | x_B のずれ・eta の fill の検査の反復の間隔 | M docs/improvement_history.md (2026-09、Netlib −8.3%) | eff | ○ | |
| `XB_CHECK_CADENCE_LARGE_M` / `XB_CHECK_CADENCE_LARGE` / `XB_CHECK_CADENCE_LARGE_DIV` | src/params.rs:196・200・205・sid:5727 | 10000 / 100 / 256 | m ≥ 1 万で検査の間隔を max(100, m/256) にする | M analysis/stormG2_1000_20260925_055112.md | eff | ○ | storm k=200 で 100 → 300 が −11% |
| `XB_DRIFT_ESCALATION_STEP` | src/params.rs:223・bk:709 | 10 | ずれによる再分解が 10 回起きるごとにずれの許容を 10 倍に緩める | N | th | ? | 既に回数で動的。許容誤差の段の進め方 |
| `XB_CHECK_FULL_EVERY` | src/params.rs:486・bk:698 | 5 | 検査のうち全行で測る回の間隔 | N | eff | ○ | 標本の検査 (`XB_DRIFT_SAMPLE_K`) は既定で切なので効き方を要確認 |
| `RESIDUAL_CHECK_MULTIPLIER` / `FT_CHECK_INTERVAL` | src/params.rs:58・62 | 20 / 5 | 残差・d のずれの検査の間隔 (5 × 20 反復ごと) | N | eff | ○ | d のずれの検査 (`since_d_drift_check`、sid:5501) もこの間隔 |
| `FT_BUMP_LIMIT_FACTOR` | src/params.rs:68・bk:200 | 64 | 再分解の契機 (3): eta の fill が 64m を超えたら分解し直す | M analysis/ft_refactor_trigger_20260922_040850.md | eff | ○ | |
| `FT_BUMP_LU_RATIO` | src/params.rs:341・sid:5740 | 3.0 | nnz(LU) が大きいとき fill の上限を 3·nnz(LU) にする | M docs/improvement_history.md (square41 の策 2) | eff | ○ | |
| `CHUZC1_TOPK` / `CHUZC1_TOPK_MIN_CANDS` | src/params.rs:308・312・sid:5045 | 128 / 1024 | 比のテストで先に並べる候補の数と、それを使う最小の候補数 | M docs/improvement_history.md (s250r10・czprob) | eff | ○ | 止まらなければ 4 倍ずつ広げる (既に動的) |
| `CHUZC1_FAST_PROBE` | src/params.rs:316・sid:6808 | 64 | 刈り込みを省くかを測り直す間隔 | N | eff | ○ | |
| `CHUZR_SHORTLIST_AUTO_MIN_M` / `CHUZR_SHORTLIST_AUTO_K` / `CHUZR_SHORTLIST_AUTO_DIV` / `CHUZR_SHORTLIST_AUTO_K_MAX` | src/params.rs:526・557・560・564・sid:5685 | 10000 / 64 / 64 / 512 | 行選び (chuzr) の短いリスト・遅延ヒープを使う行数と長さ | N (HiGHS `chooseHyperSparse` 風) | eff | ○ | プールの大きさで K を決め直す (既に動的) |
| `CHUZR_HEAP_ADAPTIVE_MIN_M` / `CHUZR_HEAP_ADAPTIVE_RATIO` | src/params.rs:533・553・sid:5682 | 300 / 1.0 | 300 行以上でヒープと全走査の安い方を反復ごとに選ぶ | M docs/improvement_history.md (作業 #10) | th | ○ | 既に反復ごとの見積りで選ぶ |
| `CHUZR_SHORTLIST_MIN_POOL_FACTOR` / `CHUZR_SHORTLIST_MAX_LEN_FACTOR` / `CHUZR_SHORTLIST_MAX_LEN_SLACK` | src/params.rs:567・571・574 | 4 / 4 / 64 | 短いリストの長さの上限 (4K + 64) など | N | eff | ○ | |
| `PARTIAL_TAU_MIN_M` | src/params.rs:211・sid:5024 | 10000 | DSE の tau を必要な行だけ求める行数の下限 | N | th | ○ | 値はビット一致、手間の時計の数え方が変わる |
| `FLIP_TRACK_MIN_M` / `PREFETCH_MIN_COLS` / `PREFETCH_DIST` / `PRICE_DENSE_RESULT_RATIO` / `PAR_XB_MIN_ROWS` / `PAR_XB_THREADS` | src/params.rs:320・329・332・325・545・547 | 10000 / 100000 / 16 / 1.0 / 8192 / 4 | 大きな LP 向けの実装の経路の切り替え (結果は同じ、速さだけ) | M docs/improvement_history.md | th | ? | まとめて 1 行。機械の速さで最良が変わるので手間の時計では測りにくい |
| `PRICE_COLUMN_DENSITY` / `PRICE_LIST_DENSITY` / `XB_LIST_DENSITY` / `FTRAN_U_HYPER_DENSITY` / `FTRAN_U_HYPER_TAU_DENSITY` / `PAR_FTRAN_MIN_DENSITY` | src/params.rs:578〜594・538 | 0.1 / 0.1 / 0.3 / 0.1 / 0.1 / 0.5 | 双対ループの疎/密の道の切り替えの密度 | N (HiGHS の超疎の閾値に倣う) | th | ? | まとめて 1 行。`PAR_FTRAN` 自体は既定で切 |

### 双対単体法の停滞・退化・破綻への手当て

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `STALL_LIMIT_PER_ROW` / `STALL_LIMIT_MIN` | src/params.rs:446・449・sid:5438 | 5 / 500 | 進みのないピボットが max(5m, 500) 続いたら Bland 規則に切り替える | M docs/improvement_history.md | stall | ○ | 仕上げ (sid:8884) も同じ |
| `GREATEST_IMPROVEMENT_STALL_DIVISOR` / `GREATEST_IMPROVEMENT_STALL_MIN` | src/params.rs:456・459・sid:5447 | 4 / 30 | 停滞が max(stall_limit/4, 30) を超えたら「最大改善」の行選びに切り替える | M analysis/greenbea_20260921_140700.md | stall | ○ | |
| `GREATEST_IMPROVEMENT_TOP_K` | src/params.rs:452 | 8 | 最大改善で試しの PRICE をする DSE 上位の行数 | N | eff | ○ | |
| `INFEASIBLE_PLATEAU_STALL_MULT` / `INFEASIBLE_PLATEAU_BUDGET_DIVISOR` | src/params.rs:464・468・sid:5462 | 4 / 4 | 実行不能の行数が減らない反復の上限 min(4·stall_limit, max_iters/4) | M analysis/pds100_s250r10_20260925_123500.md | stall | ○ | |
| `PLATEAU_OBJ_REL` | src/params.rs:346・sid:5472 | 1e-6 | 双対目的値が相対 1e-6 を超えて進んだら上の停滞の数えを戻す | M docs/improvement_history.md | th | ○ | |
| `DEGEN_SHIFT_RUN` | src/params.rs:401・sid:5195 | 10 | 厳密な退化ピボットが 10 回続いたら費用をずらす | H (HiGHS `shift_cost` 流) + M analysis/pilot87_false_infeasible_20260927_220123.md | stall | ○ | |
| `ENOMOTO_T_DISCARD_CYCLE_LIMIT` | sid:5662 | 50 | ピボットの破棄が 50 回続いたら巡回とみなし安全モードで解き直す | M analysis/discard_cycle_20261102.md | stall | ○ | 通常の求解の最大は 6 なので経路を変えない |
| `ENOMOTO_T_SIMPLEX_H2_TROUBLE` | sid:5538 | 5 | 数値のトラブルが 5 回で前向きの Harris (`HARRIS2` の `t`) を使う | N | th | ○ | 既定の `HARRIS2=r` では安全モードだけだが、ノードの LP の摂動の枝 (`NODELP_PERTURB` の `h`) で `t` が入る |
| `PIVOT_ESCALATE_BELOW_DEFAULT` | src/params.rs:249・sid:5489 | 1 | 閾値が既定未満なら数値トラブルのたびに LU の閾値を上げる | H (`reinvertOnNumericalTrouble`) | th | × | 既定の閾値では何もしない (経路不変) |
| `PIVOT_THRESHOLD_FACTOR` / `PIVOT_THRESHOLD_MAX` | src/params.rs:623・616 | 2.0 / 0.5 | LU の閾値の 1 段の引き上げ倍率と上限 | H (`kMaxPivotThreshold`) | th | × | 引き上げ自体が既定ではほぼ起きない |
| `COST_PERTURB_BASE` / `ENOMOTO_T_PERTURB_FACTOR` / `ENOMOTO_T_PERTURB_ZERO_COST_FACTOR` | src/params.rs:162・src/simplex.rs:838・896 | 5e-7 / 1.0 / 1.0 | 費用の摂動の大きさ (退化を崩す強さ) | H (HiGHS の摂動式) + M analysis/lpiter_20261222/README.md | eff | ○ | 大きさで反復が問題ごとに大きく変わる記録 (dano3_3 など)。許容誤差に近い面もある |
| `COST_PERTURB_LARGE_COST` / `COST_PERTURB_BOXED_FRACTION` / `COST_PERTURB_FEW_BOXED_COST_CAP` / `COST_PERTURB_ZERO_COST_SCALE` | src/params.rs:152〜166 | 100 / 0.01 / 1.0 / 1.0 | 摂動の基準の最大費用の減衰・頭打ち | H (HiGHS と同じ) | th | ? | |
| `ENOMOTO_T_DUAL_RETRY_WARM` | sid:4593 | 1 | 破綻の後、まず同じ基底から解き直す | M docs/improvement_history.md (cont11) | th | × | 値を持たない入り切り |
| `ENOMOTO_MIP_DSE_INIT` (`umr`) | sid:1459 | `umr` | 重みの無い基底を厳密な DSE 重みから始める・特異な列だけスラックに替える | M analysis/nodelp2_20261107.md | th | × | 文字の入り切りで数は持たない。DSE の重みの直しの既定の形 |

### 主単体法 (仕上げの引き継ぎ・`solve_primal`)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `PRIMAL_STALL_LIMIT_PER_ROW` / `PRIMAL_STALL_LIMIT_MIN` | src/params.rs:146・149・src/simplex.rs:1353 | 5 / 500 | 主単体法の停滞の上限 max(5m, 500) | N | stall | ○ | |
| `ENOMOTO_T_PRIMAL_FROZEN_ITERS` / `ENOMOTO_T_PRIMAL_NO_IMPROVE_ITERS` / `ENOMOTO_T_PRIMAL_RISE_LIMIT` | src/simplex.rs:1411・1416・1415 | 5000 / 20000 / 3 | 目的値が動かない・改善しない・上がる回数で打ち切り、安全モードで解き直させる | N (fome13 の対処、コメントだけ) | stall | ○ | |
| `ENOMOTO_T_PRIMAL_REPAIR_LIMIT` / `ENOMOTO_T_PRIMAL_BLOWUP_RATIO` | src/simplex.rs:1410・1409 | 8 / 1e6 | 修復の回数・基底の値の爆発の打ち切り | N | safe | × | |
| `ENOMOTO_T_PRIMAL_P1_CYCLES` | src/simplex/primal.rs:228 | 200 | 主単体法の第 1 段の回しの上限 | N | safe | × | |
| `PARTIAL_PRICING_THRESHOLD` / `PARTIAL_PRICING_GROUPS` | src/params.rs:113・116・src/simplex.rs:1149 | 300 / 10 | 列が 300 以上で部分価格付け (1/10 の標本から) | M docs/improvement_history.md | th | ○ | 主単体法の入る列の選びと古典の双対の chuzc1 |
| `HANDOFF_MAX_ROUNDS` | src/params.rs:176 | 3 | 仕上げで主単体法へ引き継ぐ回数の上限 | M analysis/smallcoef_20261211/README.md | safe | × | |

### 疎 LU (src/simplex/lu.rs)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `STABILITY` | src/params.rs:613・lu.rs:315 | 0.25 | 閾値ピボットの安定性の下限 (速さと精度の釣り合い) | M analysis/lu_core_20260924_022917.md | th | ? | 数値の安全にも効く。引き上げは既定で切なので実質固定 |
| `PIVOT_SEARCH_LIMIT` | src/params.rs:633・lu.rs:373 | 64 | Markowitz で調べる候補列の上限 | M docs/improvement_history.md (2026-09、256 → 64)・HiGHS は 8 | eff | ○ | |
| `REBUILD_FILL_LIMIT` | src/params.rs:708 | 1.25 | ピボット順の再利用で fill が 1.25 倍を超えたら諦める | M analysis/pivot_order_reuse_20260922_120602.md | th | ○ | |
| `REUSE_MAX_BACKOFF` / `REUSE_BACKOFF_SHIFT_CAP` | src/params.rs:718・715・lu.rs:2257 | 16 / 5 | 再利用を諦めた後に見送る再分解の回数 (指数の後退) | M analysis/lu_core_20260924_022917.md | stall | ○ | 既に成否で動的 (後退) |
| `DENSE_SWITCH_AUTO_MIN_M` / `DENSE_SWITCH_AUTO_LU_PER_ROW` / `DENSE_SWITCH_AUTO_FRACTION` | src/params.rs:678・686・692・lu.rs:2726 | 10000 / 32 / 0.3 | 大きく密な LU で消去の残りを稠密分解に切り替える | M docs/improvement_history.md (nug08 報告 #3) | th | ○ | 直前の分解の nnz で判定 (既に動的) |
| `DENSE_INPUT_FRACTION` / `BORDER_MAX_FRACTION` / `BORDER_MAX_COUNT` / `DENSE_COL_FRACTION` / `DENSE_SWITCH_MIN_ROWS` / `DENSE_SWITCH_CHECK_INTERVAL` | src/params.rs:662・665・669・627・699・702 | 0.25 / 0.4 / 3000 / 0.5 / 64 / 16 | 分解の経路 (稠密・縁付き) の振り分け | N | th | ? | まとめて 1 行 |
| `DENSE_ETA_FRACTION` / `DENSE_RHS_FRACTION` / `DENSITY_AVERAGE_MULTIPLIER` / `EXPECTED_DENSE_FRACTION` / `BTRAN_L_SCATTER_FRACTION` / `BTRAN_HYPER_FRACTION` / `U_HYPER_ABORT_FRACTION` / `TAU_GP_FRACTION` / `R_SPARSE_MIN_ETAS` / `SPARSE_PATH_MIN_M` | src/params.rs:724〜783 | 0.4 / 0.4 / 0.05 / 0.35 / 0.10 / 0.10 / 0.25 / 0.1 / 256 / 300 | FTRAN・BTRAN の疎/超疎/密の道の切り替え | H (HiGHS の超疎の閾値) + M docs/improvement_history.md | th | ? | まとめて 1 行。結果は同じで速さだけ。密度の移動平均で既に動的なものを含む |
| `PARTIAL_TAU_COST_EMA` / `PARTIAL_TAU_PROBE` / `PARTIAL_TAU_PROBE_MAX` | src/params.rs:756・761・765・lu.rs:4464 | 0.2 / 32 / 4096 | 部分 tau の手間の移動平均と測り直しの間隔 | N | eff | ? | 適応 (`PARTIAL_TAU_ADAPTIVE`) は既定で切。既定で効くかを段 2 で確かめる |

### 許容誤差・安全の上限 (まとめて)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| 単体法の許容誤差 (`TOL`・`PRIMAL_FEAS_TOL`・`HARRIS_RATIO_TOL`・`PRIMAL_HARRIS_TOL`・`STALL_PROGRESS_EPS`・`FT_MIN_PIVOT`・`FT_RESIDUAL_TOL`・`UPDATE_VERIFY_TOL`・`EXPAND_*`・`STEEPEST_EDGE_FLOOR`・`XB_DRIFT_TOL`・`XB_DRIFT_REL_TOL`・`XB_DRIFT_ESCALATION_FACTOR`・`D_DRIFT_TOL`・`D_GROSS_MISMATCH_REL_TOL`・`STUCK_ROW_MIN_PIVOT`・`NOISE_C`・`NOISE_MIN_SQRT_W`・`INFEAS_GUARD_SQRT_W`・`DEGEN_DJ_TOL`・`XB_CONSISTENCY_TOL`・`X_B_SLOPE_NOISE`・`SLOPE_TOL`・`Z_SLOPE_TOL`・`LEX_REL_TOL`・`ROW_INFEAS_TOL`・`ROW_ERR_*`・`ENOMOTO_T_PRIMAL_DUAL_TOL`・`ENOMOTO_T_PRIMAL_REL_PIVOT`・`ENOMOTO_T_SIMPLEX_H2_TD`・`ENOMOTO_T_SIMPLEX_BG_TD`・`ENOMOTO_T_WARM_NB_TOL`・`REBUILD_MIN_PIVOT`・`PIVOT_THRESHOLD_MIN`・`ENOMOTO_T_LU_DENSE_SING_TOL`) | src/params.rs:11〜597・sid・lu.rs | 1e-14〜1.0 | ゼロ・実行可能・ピボット・ずれの判定 | H (主・双対の許容は HiGHS と同じ 1e-7) / M (作業 #5・#8 の記録) / N | tol | × | まとめて 1 行 |
| 単体法の安全の上限 (`MAX_ITERS_FLOOR`・`MAX_ITERS_CEILING`・`MAX_ITERS_SCALE`・`UNCERTIFIED_MAX`・`ROLLBACK_MAX`・`RAYON_SIZE_THRESHOLD`・`KERNEL_*`・`BUCKET_POOL_MAX`・`COMPACT_ROWS_BLOCK`・`GROSS_MISMATCH_SCALE_FLOOR`・`ENOMOTO_T_SIMPLEX_H2_SMALL`) | src/params.rs:29〜35・386・389 ほか | 20(m+n)、2 万〜200 万 / 1000 / 200 など | 1 回の求解の反復の上限、巻き戻し・証明なしの結論の回数の上限、記憶の確保 | M docs/improvement_history.md (MAX_ITERS) / N | safe | × | まとめて 1 行。木の中では上の反復の上限 (10×平均) が先に効く |

### 根の LP (内点法・クロスオーバー)

根の LP だけで効く値 (src/interior_point/・src/simplex/crossover.rs・src/simplex/mip_lp.rs の根の LP の競争)。木の中では効かない。
既定で切の試作 (`IPM_GONDZIO`・`GONDZIO_AUTO`・`IPM_NOIMPROVE`・`IPM_STALL_*`・`IPM_SOLVE_ACC`・`XO_PDLP`・`XO_IPM_RETRY_PDLP`・`XO_MEGIDDO_SWITCH`・
`PDLP_WARM_*`・`MIP_TIMEDEP` の `r`・`MIP_IPMRC`・`MIP_PDLRC` など) は除いた。

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `ENOMOTO_T_IPM_MAX_ITERS` | src/simplex/crossover.rs:766 | 200 | 内点法の反復の上限 | N | safe | × | 根の LP だけ |
| `ENOMOTO_T_IPM_PUSH` | src/interior_point/boxed.rs:684 | 1e-3 | 停止基準の後の高精度化の目標 (停止基準の倍率) | M docs/crossover.md (第 43〜46 回の比較) | eff | ○ | 根の LP だけ。クロスオーバーの手間との釣り合い |
| `ENOMOTO_T_IPM_PUSH_ITERS` / `ENOMOTO_T_IPM_PUSH_STALL` | boxed.rs:725・727 | 15 / 2 | 高精度化の反復の上限と、進まない回数での打ち切り | M docs/crossover.md (第 61 回、1 → 2) | stall | ○ | 根の LP だけ |
| `ENOMOTO_T_IPM_GONDZIO_BIG_FLOPS` / `ENOMOTO_T_IPM_GONDZIO_BIG_RATIO` / `ENOMOTO_T_IPM_GONDZIO_BIG` | boxed.rs:463・466・467 | 5e10 / 500 / 2 | 分解が重い問題だけ Gondzio の補正子を 2 回にする | M analysis/ipm_storm_neos3025225_ex10_20261015.md | th | ○ | 根の LP だけ。記号分解から決まるので機械によらない |
| `ENOMOTO_T_IPM_REG_MODE` / `BOX_REG0` / `ENOMOTO_T_IPM_REG_KAPPA` | boxed.rs:488・451・489 | 1 / 1e-4 / 1.0 | 近接正則化の初期値と下げ方 | M analysis/fable_ipm_vs_clarabel_20261006.md | th | ? | 根の LP だけ。精度と反復の釣り合い |
| `ENOMOTO_T_IPM_CORR_ACC` / `_TOL` / `_K`・`ENOMOTO_T_IPM_SOLVE_ACC2_K` | boxed.rs:705〜712 | 2 / 1e-6 / 1・3 | 修正子の残差の破綻で正則化を上げ直すまでの回数 | M docs/improvement_history.md (irish-electricity) | stall | ? | 根の LP だけ |
| `ENOMOTO_T_IPM_TICKS_PER_FLOP` | boxed.rs:1039 | 0.03 | 内点法の手間の時計の目盛り | M analysis/det1t_20261120/README.md | w | × | 手間の時計の定義 |
| `ENOMOTO_T_MIP_G5SEQ_SIZE` | src/simplex/mip_lp.rs:2330 | 50000 | 1 スレッドで根の LP を内点法 → 二段解法の順にする問題の大きさの下限 | M analysis/vsscip_slow_20261118/g5/README.md・analysis/scalerace_20261201/README.md | th | ○ | 根の LP だけ。1T だけで効く |
| `ENOMOTO_T_MIP_G5SEQ_C` | mip_lp.rs:2366 | 0.5 | 上の順で、先に二段解法を試す反復の上限 = 0.5 × (行 + 列) | M analysis/rootlp_iter_20261211/README.md・analysis/regress_20261205/triptim1.md | eff | ○ | 根の LP だけ。1T だけで効く |
| `ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_M` / `ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_RANGE` / `ENOMOTO_T_SIMPLEX_SCALE_MIN_M` / `ENOMOTO_T_SIMPLEX_SCALE_MIN_RANGE` / `ENOMOTO_T_MIP_LPSCALE_MIN_RANGE` | mip_lp.rs:2904・2917・2470・2866・1091 | 10000 / 1e4 / 10000 / 1e4 / 1e4 | 根・冷えた LP で尺度つきの写しを使う行数・係数の幅の下限 | N | th | ? | 主に根の LP。冷えた解き直しでも入る |
| `ENOMOTO_T_SIMPLEX_SCALE_PASSES` / `ENOMOTO_T_XO_IPM_GEO_PASSES` | mip_lp.rs:748・crossover.rs:701 | 4 / 4 | 幾何平均の尺度の回数 | N | eff | ? | 根の LP だけ |
| `ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR` | crossover.rs:2353 | 2.0 | 主の押し出しの時間の上限 = 内点法の時間の 2 倍 (最低 1 秒) | M analysis/ipmprof_20261204/README.md・analysis/timedep_20261114/inv_E.md | eff | ○ | 根の LP だけ。競争の中では 0 (上限なし) |
| `DUAL_TIME_FACTOR` / `DUAL_SKIP_FRAC` | crossover.rs:110・108 | 2.0 / 0.7 | 双対の押し出しの時間の上限・欠けた階数が多いと飛ばす | M docs/crossover.md (cre-*・ken-*) | eff | ○ | 根の LP だけ |
| `ENOMOTO_T_XO_REPAIR_TIME_FACTOR` / `ENOMOTO_T_XO_REPAIR_MAX` | crossover.rs:2452・2420 | 2.0 (10 秒以上) / max(m/50, 20) | 頂点の修復の時間の上限・未収束の内点から諦める主実行不能の数 | M docs/improvement_history.md (pilot.we) | eff | ○ | 根の LP だけ |
| `ENOMOTO_T_XO_MEGIDDO_GIVEUP` | crossover.rs:2388 | 100 | 時間切れで残った超基底がこれ以上ならクロスオーバーを諦めて二段解法で解く | M analysis/ipmprof_20261204/README.md (ex10) | th | ○ | 根の LP だけ |
| `ENOMOTO_T_XO_MEGIDDO_FT_MAX` / `ENOMOTO_T_XO_MEGIDDO_XB_CHECK` / `MEGIDDO_FT_ADAPT` | crossover.rs:3616・3618・src/params.rs:1296 | 300 / 200 / 4.0 | 押し出しの再分解の間隔・x_B の検査の間隔 | M docs/crossover.md (ex10・graph40-40・pds-100) | eff | ○ | 根の LP だけ。単体法の再分解の間隔の押し出し版 |
| `REFACTOR_WORK_FACTOR` / `MAX_BORDER` | crossover.rs:85・87 | 24.0 / 64 | 射影系の縁の手間が分解 1 回の見積りを超えたら分解し直す | N | eff | ○ | 根の LP だけ |
| `ENOMOTO_T_XO_LI_ELIM_BUDGET` / `ENOMOTO_T_XO_LI_MATCH_MIN_M` / `ENOMOTO_T_XO_LI_MATCH_MAX_BLOCK` / `ENOMOTO_T_XO_LI_ROWCNT_CAND_MIN_M` | crossover.rs:2153・2150・2151・2129 | 50 / 50000 / 1000 / 5000 | 基底の選び (一次独立な列) の消去の手間の予算と経路の切り替え | M docs/improvement_history.md (cont11・rmine15) | eff | ○ | 根の LP だけ |
| `LI_PIV_REL` / `LI_PIV_REL_BIG` / `LI_PIV_REL_BIG_M` | crossover.rs:97〜101 | 0.1 / 0.5 / 50000 | 基底の選びのピボットの閾値 (大きな問題で強める) | M docs/improvement_history.md (cont11・qap15) | th | ? | 根の LP だけ。数値の安全にも効く |
| `ENOMOTO_T_XO_MIP_CLEANUP_HINT_MIN_SIZE` | crossover.rs:917 | 50000 | MIP の根でクロスオーバーの後の仕上げに手がかりを渡す大きさの下限 | N | th | ? | 根の LP だけ |
| `ENOMOTO_T_XO_SPLIT_MIN_VARS` / `ENOMOTO_T_XO_SERIAL_NNZ` / `RACE_SIMPLEX_THREADS` | src/params.rs:120・124・109 | 1000 / 20000 / 1 | 成分ごとに分けて解く大きさ・1 スレッドで解く大きさ・競争のスレッドの割り当て | N | th | ? | 根の LP だけ。4T だけで効くもの (競争) を含む |
| 内点法の分解の経路の閾値 (`ENOMOTO_T_CHOL_ORDER_*`・`CHOL_ORDER_PAR_NNZ`・`ENOMOTO_T_CHOL_SKIP_METIS_RATIO`・`ENOMOTO_T_CHOL_AMD_DENSE`・`ENOMOTO_T_MF_*`・`ENOMOTO_T_WOODBURY_*`・`ENOMOTO_IPM_DENSE_COL_*`・`ENOMOTO_IPM_KKT_AUG_RATIO`・`FACTOR_PAR_NNZ`・`NORMAL_ASM_PAR_MIN_TRIPLETS`) | src/interior_point/kkt.rs・multifrontal.rs | 各種 | 並べ替え (AMD/METIS)・多重前線・並列化・稠密列の扱いの切り替え | M docs/improvement_history.md / N | th | ? | まとめて 1 行。根の LP だけ。結果はほぼ同じで速さだけ、機械依存 |
| 内点法・クロスオーバーの許容誤差 (`EPS_ABS`・`EPS_REL`・`TAU`・`BOX_REG_MIN`・`RHO_MIN`・`DELTA_MIN`・`BOX_BLOWUP*`・`BOX_PUSH_SOLVE_ACC`・`ENOMOTO_T_IPM_AUG_ON_INACCURATE`・`ENOMOTO_T_IPM_SOLVE_ACC2*`・`ENOMOTO_T_IPM_BREAK_REG`・`ENOMOTO_T_IPM_REFINE_RATIO`・`ENOMOTO_T_NORMAL_PIVOT_*`・`ENOMOTO_T_KKT_PIVOT_*`・`CERT_*`・`INIT_*`・`TOL_BOUND`・`EPS_ZERO`・`NOISE_FACTOR`・`DRIFT_TOL`・`NULL_REL*`・`V_REL_ZERO`・`EPS_PRIMAL`・`EPS_DUAL`・`LI_TOL`・`IPM_ACCEPT_REL`・`IPM_ACCEPT_GAP_REL`・`ENOMOTO_T_XO_ACCEPT_GAP`・`ENOMOTO_T_XO_BOUND_GAP`・`ENOMOTO_T_XO_MEGIDDO_TOL`・`ENOMOTO_T_XO_MEGIDDO_PIV`・`ENOMOTO_T_XO_DUAL_MEGIDDO_TOL`・`ENOMOTO_T_XO_VERTEX_FEAS_TOL`・`ENOMOTO_T_XO_PROJ_EPS`) | src/params.rs:1113〜1248・crossover.rs:60〜112・boxed.rs | 1e-16〜1e8 | 停止・受け入れ・ピボット・射影の判定 | H (PIQP・IPX の既定) / M / N | tol | × | まとめて 1 行。根の LP だけ |
| 内点法・クロスオーバーの安全の上限 (`MAX_FACTOR_NNZ`・`MAX_ITERS`・`STALL_ITERS`・`BORDER_MEM`・`ENOMOTO_T_XO_IPM_MAG_CAP`・`ENOMOTO_T_XO_SINGULAR_GIVEUP`・`ENOMOTO_T_XO_UNCONVERGED_GIVEUP`・`ENOMOTO_T_MIP_IPMRC_WAIT_MAX`) | src/params.rs:1119・1183・1187・crossover.rs ほか | 1 億 / 100 / 8 / 512 MiB / 1e8 | 記憶・反復・諦めの上限 | M (ex10 の記憶) / N | safe | × | まとめて 1 行。根の LP だけ |

### 動的調整の候補として有望なもの (上位 5 個)

- **ノードの LP の手間の上限 (`50*node_lp_ticks`・最低 `0.5e9`、壁時計の `50*node_lp_secs`・`0.5`)**: 当たると全スラック基底からの解き直しか LP なしの分枝になり、判断を大きく変える。
  木に入った直後 (平均がまだ無い) の最低値で切られる問題 (cvs16r128-89・30n20b8) と、50 倍でも長すぎる問題の両方の記録があり、良い値が問題ごとに違いそう。
  成果は「上限に当たった LP が、解き直した後に何反復で解けたか・LP なしの分枝の子が何反復かかったか」で手間の時計で測れ、同じスレッドの中で帰属もはっきりしている。
- **`SYNTH_CLOCK_FACTOR` (再分解の間隔、と木の中の `ENOMOTO_T_MIP_LU_MAX_UPD`)**: 再分解の 1 回の手間と更新が溜まった後の FTRAN/BTRAN の重さの釣り合いで、
  m・密度で最良が変わる記録 (storm・pds-100・uccase12、MIP の 32〜256 で ±0〜−1.8%) がすでにある。手間の時計で「分解の手間 + 更新後の求解の手間」を反復あたりで測れば、
  HiGHS 流の固定の倍率を、実測の釣り合い点 (更新 1 回あたりの手間の伸び) で決める形にでき、新しい値を足さずに済みそう。成果がすぐ出て帰属も明らか。
- **`ENOMOTO_T_MIP_SB_ITERMULT` と 10〜500 の上下限 (強分枝の子の LP の反復)**: 上限 500 で子の値が親のままになり評価を誤る問題 (ROOTSB の動機) と、2 → 4 で全体 −1.7% の記録があり、
  問題ごとに良い値が違いそう。成果は「上限で止まった子の上がり幅と、最後まで解いたときの差」「強分枝の後に疑似費用が当たった割合」で測れる。
  ただし過去の sbadapt_20261124 の見送りがあるので、段 2 で失敗の理由と重ならないかを先に見る。
- **`ENOMOTO_T_MIP_NODELP_HEAVY` (100) と `ENOMOTO_T_MIP_NODELP_BG_MIN` (16) (ノードの LP の進め方の切り替え)**: スレッドごとに「平均反復 100 以上」で一度だけ BFRT の組の進め方に切り替え、戻らない。
  二つの腕の手間を移動平均で比べる試作 (`NODELP_BFRT_GROUP=c`・NODELP2 の `x`) の枠がすでにあり、反復あたりの手間で両腕を比べる形に直せば、閾値を成果 (ノードの LP 1 回の手間) で決められる。
  最初の 16 回は仮の平均 1000 で摂動の枝に入るという継ぎ目もある。
- **費用の摂動の大きさ (`COST_PERTURB_BASE`・`ENOMOTO_T_PERTURB_FACTOR`)**: 退化の強い LP で反復が大きさにより何倍も変わる記録 (analysis/lpiter_20261222 の dano3_3 など) があり、問題ごとに良い値が違う見込みが高い。
  ノードの LP は同じ問題を何千回も解くので、ノードの LP の平均反復・退化ピボットの割合を見て大きさを上げ下げする形が取りやすい。
  ただし摂動を外した後の仕上げ (主単体法への引き継ぎ) の手間も成果に入れないと偏るので、段 2 で両方を数える。