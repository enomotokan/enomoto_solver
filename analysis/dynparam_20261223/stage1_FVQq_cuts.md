## カットの生成・選び・外し

範囲: src/mip/separation.rs・cuts.rs・cmirdelta.rs・zerohalf.rs・vblift.rs・liftspp.rs・rcrow.rs と、src/mip/solver.rs の木の中の分離・カットの年齢・カットのプールの伝播。行番号は 2026-12-22 の作業木。
根のカットのループで解き直す LP の上限 (CUT_LP_WORK・CUT_LP_CAP_ROBUST の既定 `p`・CUTLPCAP の既定 `ac`) は LP の一覧に入れていないので、ここに種類 eff で載せる。
既定で切なので載せないもの: cutmix (`ENOMOTO_MIP_CUTMIX`)・cwm・cutconf・cutclq・lrncut・lscut・hnfcut・rowkeep (どれも `env_str!`)、CMIR の δ の探索 (`ENOMOTO_MIP_CMIR_SEARCH`、`ENOMOTO_T_CMIR_K`・`MAXDIV`・`LOCAL_ITERS`)、
CUTRND・CUTLEN・CUT_ADAPT_ROUNDS・CUTSTALL_GAP・HO4/HO5/HO6・S6・CUT0_RETRY・CUT_LP_HALVE・EQUIV2・ROOTSTOP の `r`・SEP_ADAPTIVE・SNFMODK・TREESEP2・DENSECUT・NODE_CUT_ADAPT (木の外の形)・TREE4_PROOFCUT・SYM_CUTS・OPTFACE の写しの競争、
CUT_LP_CAP_ROBUST の `s`・`d` と CUTLPCAP の `n` (既定の文字に無い)、
既定 0 で切の値 (`CUT_FLAT_STOP`・`CUT_PROG_WIN`・`CUT_ROWS_CAP`・`CUT_LP_CAP_MULT`・`CUT_LP_RETRY`・`CUTLPCAP_TESTCAP`・`POOL_REL`・`CUTSEL_AGG_QUOTA` (枠 `q` は既定の `CUT_AGG=f` に無い)・`TAB_DENS_ALPHA`・`TAB_NNZ_*`・`CUT_SLACK_REL`・`CUT_DUAL_REL`・`TREE_SEP_CUT_AGE`・`ROOT_CUT_AGE` (POOL の `G` は既定の `NS` に無い)・`CUTSEL_DENSITY_EXP`・`CUTSEL_FILL_FRAC`)、
`GAP4` の `p`・`l`・`t` (既定 `rocn` に無い)、MPSEP の `h` (既定 `oqmgs` に無い)。latk・hnflat は前処理 (HNG2)、サブ MIP の根のカットの値 (`SUBMIP_CUT_ROUNDS` 5・`SUBMIP_CUT_STALL` 3・`FC_SUBMIP_*`) は HNG2。
`TICKS` の既定 `ntwumcflshk` により、木の分離の予算は手間 (`t`・`k`)、面の頂点の移動は入れ替えの数 (`m`) で数える (1T の決定性)。

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_T_MIP_CUT_ROUNDS | src/mip/separation.rs:2695 | 25 | 外側の根のカットのループの第 1 段のラウンドの上限 | N (100 を試した: analysis/fable_mip_heur_cuts_20261012.md) | stall | ○ | 上限に当たったら CUT_STRONG_AUTO で第 2 段へ進むことがある |
| ENOMOTO_T_MIP_CUT_TIME_FRAC | src/mip/separation.rs:2701 | 0.1 | 根のカットのループの時間の上限 (全体の時間の上限に対する割合) | N | eff | ○ | 判定の時計は cap_clock (TICKS の `w` で手間)。CUTFLAT の `a`・`f` (既定) がこの上限の後の止め方を成果で決める |
| ENOMOTO_T_MIP_CUT_MIN_ROUNDS | src/mip/separation.rs:2871 | 8 | 時間の上限で止めない最低のラウンド数 (CUT_CAP_FROM_LOOP) | M analysis/cand1118_20261116/kekka.md | stall | ○ | CUTFLAT の `a` は目的値が動かなければこれを待たずに止める (既に成果で縮む) |
| ENOMOTO_T_MIP_CUT_STALL | src/mip/separation.rs:6127 | 10 | 根の停滞の回数の上限 (これで止めるか第 2 段へ) | S (SCIP 式の 10 回、src/mip/rootstop.rs の説明) | stall | ○ | worse_dual2_20261212 で 20 を試した |
| root:停滞の伸び幅 | src/mip/separation.rs:6106 | 1e-4 | 目的値の相対の伸びがこれ以下のラウンドを停滞と数える | N | th | ○ | 第 2 段 (6026) と広げの判定 (5571) も同じ 1e-4 |
| root:停滞の分数列の減り | src/mip/separation.rs:6106 | 0.9 − 0.1 × stall | 分数の列の数がこの割合以上残れば停滞と数える | S (SCIP の分離の停滞の形) | th | ○ | |
| root:進みのない停滞の重み | src/mip/separation.rs:6116 | 2 (ほか 1) | 分数の列も減らないラウンドは停滞を 2 回分と数える | N | w | ? | CUT_STALL_ONE で 1 |
| ENOMOTO_T_MIP_CUT_INTOBJ_STALL | src/mip/separation.rs:6060 | 5 | 目的値が整数刻みの問題で、動かないラウンドがこの回数続けば止める | M analysis/slowm_20261119 (§4・§16、3 → 5) | stall | ○ | |
| ENOMOTO_T_MIP_CUT_STRONG_FRAC / STRONG_RECENT | src/mip/separation.rs:3345 | 0.3 / 0.01 | 上限に当たったとき、全体の伸び ≥ 0.3 × 尺度かつ直近 5 ラウンド ≥ 0.01 × 全体なら第 2 段と HiGHS 流の管理へ | M analysis/timtab1_r3_20261020.md | th | ○ | 窓 5 ラウンドも決め打ち (CUT_STRONG_WIN5 `nofc`) |
| ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS / PHASE2_TIME_MULT | src/mip/separation.rs:3360 | 60 / 3 | 第 2 段のラウンドの上限と時間の上限の倍率 | N (言及: analysis/highs_slow_20261106/S6.md) | eff | ○ | STRONG_AUTO で第 2 段に入った問題だけ |
| ENOMOTO_T_MIP_CUT_PHASE2_STALL | src/mip/separation.rs:6028 | 10 | 第 2 段の停滞の回数の上限 | N | stall | ○ | 同上 |
| ENOMOTO_T_MIP_CUT_PHASE2_MAXPAR | src/mip/separation.rs:4488 | 0.3 | 第 2 段の選択 (HiGHS の点数) の平行度の上限 | N | th | ○ | 同上 |
| ENOMOTO_T_MIP_CUT_LP_TIME_FRAC | src/mip/separation.rs:2502, 4984 | 0.02 (最低 1 秒) | 根のカットの LP 1 回の時間の上限 (全体に対する割合) | N (言及: analysis/hl4_20261030.md) | eff | ? | 既定では下の反復の上限が主で、時間はその LP_WORK_TIME_MULT 倍の安全網 |
| ENOMOTO_T_MIP_CUT_LP_WORK | src/mip/separation.rs:3170, 4943 | 0.1 × 根の LP の反復 (最低 1000) | 根のカットの LP 1 回の反復の上限 | M analysis/cs2_default_20261101.md | eff | ○ | 当たれば加えたカットを全部外す。LP_WORK_PREV で下から押さえる (半ば動的) |
| ENOMOTO_T_MIP_CUT_LP_WORK_PREV | src/mip/separation.rs:3174 | 5 | 反復の上限を、このループで最適まで解けたカットの LP の反復の最大の 5 倍より小さくしない | M analysis/cs2_default_20261101.md | eff | ○ | 既に前のラウンドの実績で動く |
| ENOMOTO_T_MIP_CUT_LP_WORK_TIME_MULT | src/mip/separation.rs:4984 | 5 | 反復の上限を使うとき、1 回の LP の時間の上限に掛ける倍率 | M analysis/neos960392_cutstop_20261101.md | eff | ? | 安全網の性格が強い |
| ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_WIN / _FRAC | src/mip/separation.rs:5091, 5338 | 0.25 × 上限 (最低 50 反復) / 0.01 | ROBUST の `p` (既定): 上限の後も、窓ごとの目的値の進みが 0.01 以上なら解き続ける | M analysis/robust_cap_default_20261103.md | eff | ○ | 既に成果 (進み) で延ばす形 |
| ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_HARD | src/mip/separation.rs:5094 | 10 × 上限 | ROBUST の `p` で続けるときの反復の安全網 | M analysis/robust_cap_20261102.md | eff | ? | |
| ENOMOTO_T_MIP_CUTLPCAP_AMIN | src/mip/separation.rs:4902, 5317 | 5 | CUTLPCAP `a` (既定): 上限に当たったラウンドを効き目の上半分で解き直す、を続ける最少の本数 | N (形: analysis/cutlpcap_20261107.md) | eff | ○ | 最適になれば以後の 1 ラウンドの本数の上限を残した本数にする (半ば動的) |
| ENOMOTO_T_MIP_CUTLPCAP_CMULT | src/mip/separation.rs:4966 | 1 | CUTLPCAP `c` (既定): 反復の上限を max(根の LP, 前処理の LP, 行の数) の 1 倍より小さくしない | N (形: analysis/cutlpcap_20261107.md) | eff | ? | |
| root:LP の失敗の回数 | src/mip/separation.rs:5478 | 2 | カットの LP の失敗 (数値・上限) がこの回数でループをやめる | N | stall | ○ | 1 回目はそのラウンドのカットだけ捨てる |
| ENOMOTO_T_MIP_CUT_WIDE_MAX / CUT_WIDE_ROUNDS | src/mip/separation.rs:5573, 5575 | min(行, 1000) / +100 | 上限まで採っても伸びない (≤1e-4) とき 1 ラウンドの本数を広げる上限と、延ばすラウンド数 | M analysis/physiciansched_r3_20261020.md | eff | ○ | CUT_WIDEN_DOUBLE (既定) で 2 倍ずつ |
| ENOMOTO_T_MIP_CUT_REMOVE_EVERY | src/mip/separation.rs:6213 | 1 | 根で効いていないカット (論理変数が基底・行が緩い) を外す間隔 (ラウンド) | N | eff | ? | 根では年齢を使わず毎ラウンド外す |
| ENOMOTO_T_MIP_ROOT_MAX_CUTS | src/mip/separation.rs:4458, 6634, 6967 | 50 | 根の 1 ラウンドに加えるカットの本数の上限 (既定の選び方) | N (少ないとの指摘: analysis/review2_20261113.md) | eff | ○ | 広げの規則で伸びないときだけ広がる |
| ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAX_CUTS | src/mip/separation.rs:4458 | 1000 (POOL の `N`) | 選び方の比べで POOL が選ばれた問題の 1 ラウンドの本数の上限 | M analysis/highstree_phys_20261024.md (計測 23) | eff | ○ | POOL が選ばれ、固定費用網型でない問題だけ |
| ENOMOTO_T_CUTSEL_MIN_REL | src/mip/separation.rs:12852 | 0.5 | 既定の選択で質が最良の 0.5 倍未満のカットを採らない | C (Wesselmann・Suhl の MOPS)・M analysis/app1-1_nu25-pr12_20261019.md | th | ○ | GEN_TOP3 の下限も同じ値 |
| ENOMOTO_T_CUTSEL_MAXPAR | src/mip/separation.rs:12852 | 0.3 | 既定の選択で採ったカットとの平行度 (cos) の上限 | S (SCIP cutsel_hybrid の 0.1 を緩めた) | th | ○ | |
| ENOMOTO_T_CUTSEL_GOODMAXPAR・良いカットの基準 | src/mip/separation.rs:12898 | 0.7・質 ≥ 0.9 × 最良 | 「良い」カットに許す平行度の上限 | S (SCIP cutsel_hybrid の good 0.9・0.5 を緩めた) | th | ○ | |
| ENOMOTO_T_CUTSEL_W_OBJPAR / W_INTSUP | src/mip/separation.rs:400 | 0.1 / 0.1 | カットの質 = 効き目 + 0.1 × 目的との平行度 + 0.1 × 整数台の割合 | C (Wesselmann・Suhl)・S (SCIP hybrid)。格子: analysis/cutcoef_20261118/README.md | w | ○ | 格子で差が出なかった記録あり |
| ENOMOTO_T_CUTSEL_HIGHS_MAXPAR | src/mip/separation.rs:2305, 4493 | 0.5 | POOL の `S` (HiGHS の点数の選択) の平行度の上限 | N (試し: analysis/worse_dual2_20261212/README.md) | th | ○ | POOL が選ばれた問題だけ |
| ENOMOTO_T_MIP_GEN_TOP3_N | src/mip/separation.rs:517 | 3 | 集約行 1 本の候補から残す本数 (最良の MIN_REL 倍以上) | M analysis/gentop3_20261121/README.md | eff | ○ | |
| ENOMOTO_T_CUTSEL_FC_MIN_REL / FC_MAXPAR | src/mip/separation.rs:4557, 12703 | 0.0 / 0.9 | 固定費用網型の緩めた選択の質の下限と平行度の上限 | N (言及: analysis/featconst_20261118/minrel/README.md) | th | ○ | 固定費用網型だけ |
| ENOMOTO_T_FC_ROW_FRAC / FC_COL_FRAC | src/mip/separation.rs:12652, 12799 | 0.7 / 0.9 | 固定費用網型の判定 (VUB の行の割合・VUB を持つ連続列の割合) | N | th | ○ | 2 択の判定。FCMIX (試作) が連続の重みにする案 |
| ENOMOTO_T_FC_NODE_ROW_FRAC | src/mip/separation.rs:12659 | 0.5 | 木の分離を強める固定費用網型の判定の行の割合 | N | th | ○ | |
| ENOMOTO_T_MIP_CUTSEL_PROBE_ROUNDS | src/mip/separation.rs:3533 | 6 | 根の始めの選び方の比べ (既定 / POOL) で回すラウンド数 | M analysis/highstree_phys_20261024.md (計測 23) | eff | ○ | 比べ自体が成果 (伸び ÷ 手間) で選ぶ仕組み |
| ENOMOTO_T_MIP_CUTSEL_PROBE_RATIO | src/mip/separation.rs:3544 | 3 | 手間あたりの伸びの比がこの倍を超えたら比べを早く打ち切る | M analysis/highstree_phys_20261024.md | th | ○ | |
| ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC | src/mip/separation.rs:2889, 3545 | 0.05 | 比べの時間の予算 (全体に対する割合) | M analysis/biglp_20261121/README.md (PROBE_FIT) | eff | ○ | |
| ENOMOTO_T_MIP_CUTSEL_PROBE_MIN_GAIN | src/mip/separation.rs:3692 | 1e-6 × max(1, 根の LP) | POOL の伸びがこれ以下なら既定を選ぶ | M analysis/phys_equiv_20261025.md | tol | × | 誤差で選ばないための下限 |
| ENOMOTO_T_MIP_TIMEDEP_PROBE_WORK | src/mip/separation.rs:3555 | 5 | 比べの手間に 1 ラウンドの分離を LP の反復に直して足す重み | N (言及: analysis/speedup_20261204/README.md) | w | ? | CUTSEL_PROBE_WORK (既定) |
| ENOMOTO_T_MIP_MPSEP_EXTRA / MPSEP_MAXPAR | src/mip/separation.rs:4689 | 5 / 0.3 | 面の頂点の分離の別枠の本数と平行度の上限 (MPSEP の `q`) | M analysis/mpsep_20261106.md | eff | ○ | |
| ENOMOTO_T_MIP_MPSEP_GATE_K / GATE_R | src/mip/separation.rs:4186 | 20 / 0.5 × 行 | MPSEP の `g`: 最適面の幅が max(20, 0.5 × 行) 以上なら面の頂点を使う | M analysis/mpsep_20261106.md | th | ○ | FACEEFF (既定) が面の頂点の成果が今の頂点に負けたら以後やめる (閾値なしの動的) |
| ENOMOTO_T_MIP_MPSEP_STALL_EPS | src/mip/separation.rs:4181 | 1e-4 | MPSEP の `s`: 目的値の伸びがこれ以下 (停滞) のラウンドだけ面の頂点を使う | N | th | ○ | |
| ENOMOTO_T_MIP_TIMEDEP_MPSEP_P0 / MPSEP_NV | src/mip/separation.rs:9313, 9328 | 8 入れ替え / 1 点 | 面の頂点への移動 1 回の入れ替えの上限 (TICKS `m`) と、足す点の数 | M analysis/cand1118_20261116/kekka.md | eff | ○ | 時間の安全網 TIMEDEP_MPSEP_SAFE 1 秒 (safe) |
| ENOMOTO_T_MIP_MPSEP_ALPHA | src/mip/separation.rs:9376 | 0.5 | 内点と LP 解の間の分離点の比 (in-out) | C (Ben-Ameur・Neto の in-out) | w | ? | |
| ENOMOTO_T_MIP_CLIQUE_MAX | src/mip/separation.rs:1999, 10350 | 100 | 根の 1 ラウンドの clique カットの本数の上限 (シグモイドの f を掛ける) | N (言及: analysis/mip_heur_cuts_impl_eval_20261012.md) | eff | ○ | 既定 `sigmoid` で f × 100 |
| ENOMOTO_T_MIP_CLIQUE_SIG_A / SIG_B | src/mip/separation.rs:1964 | 1.8 / 0.41 | 根の始めの点数 s から clique の割合 f = σ(a (s − b)) を決める係数 | M analysis/cand1119_20261117/README.md | w | ○ | 既に問題の特徴で連続に決める。成果で直す `sigmoid_a` は試作 |
| clique_sig_score:違反の数え | src/mip/separation.rs:1962 | 100 本で割る | 点数の 4 つ目 (破れる clique の数 / 100) | N | th | ? | |
| ENOMOTO_T_MIP_CUT_CLIQUE_EXTEND_MIN_FRAC / _MAX | src/mip/separation.rs:1451, 1456 | 0.5 / 1000 | clique カットを広げる下限の割合と本数の上限 (CUT_CLIQUE_EXTEND 既定) | N (言及: analysis/phys_equiv_20261025.md) | eff | ○ | |
| ENOMOTO_T_MIP_IMPLBD_MAX | src/mip/separation.rs:10387 | 5000 | 1 ラウンドの implied bound カットの本数の上限 | H (HiGHS separateImpliedBounds の形)・値は N | eff | ○ | 根だけ (連続列・一般整数列) |
| ENOMOTO_T_MIP_PATH_STARTS | src/mip/separation.rs:10580 | 1000 | 根の経路集約の始点の数の上限 | N (1000000 を試した: analysis/vsscip_slow_20261118/tree2/README.md) | eff | ○ | 行の多い問題で先頭 1000 行からしか始めない |
| PATH_AGG_MAX_LEN / PATH_AGG_MAX_ROW_LEN | src/mip/separation.rs:12128 | 6 / 500 | 経路集約の長さと使う行の長さの上限 | H (HiGHS HighsPathSeparator) | eff | ○ | |
| ENOMOTO_T_MIP_NODE_FC_PATH_STARTS | src/mip/separation.rs:10583 | 1000 | 固定費用網型のノードでの経路集約の始点の数 | N (言及: analysis/localcut_20261204/README.md) | eff | ○ | ノードの既定は 0 (NODE_PATH_STARTS) |
| ENOMOTO_T_MIP_NODECNT_ROOT_PATH | src/mip/separation.rs:7047 | 5 | 根で採った経路集約のカットがこの本数以上ならノードでも経路集約を回す (NODECNT `r`) | M analysis/nodecnt_20261107.md | th | ○ | |
| ENOMOTO_T_MIP_MCF_MAX_AGGS / MCF_CLUSTERS / MCF_MAX_CUTS | src/mip/separation.rs:10708, 10729 | 400 / 5 / 200 | MCF の分離の集約の数・節点の群の数・カットの本数の上限 | S (SCIP sepa_mcf の写し、analysis/mcf_cuts_20261028.md) | eff | ○ | 既定 `auto` (固定費用網型では使わない) |
| ENOMOTO_T_MIP_TAB_ROWS_BASE / TAB_ROWS_FRAC | src/mip/separation.rs:10799 | 200 + 0.1 × min(行, 整数列) | 根の tableau 行の数の上限 | N (言及: analysis/sepspeed_20261023.md) | eff | ○ | |
| ENOMOTO_T_MIP_NODE_TAB_ROWS | src/mip/separation.rs:10795 | 50 | ノードの tableau 行の数の上限 | N (言及: analysis/brcut_20261110.md) | eff | ○ | |
| ENOMOTO_T_MIP_TAB_FILL_MULT・fill の予算 | src/mip/separation.rs:11416 | 1 × (集約で増えた非零の 10 倍 ≤ 10000 + 列) | 集約で密になる tableau 行を使わない | H (HiGHS の fill の予算) | eff | × | 30n20b8 で HiGHS と同じでは下界が下がる記録 (コメント) (2026-12-23 訂正、TABROWS: 既定の道では通らない、HiGHS の行の選び方の中だけ) |
| ENOMOTO_T_MIP_TAB_MEMCAP | src/mip/separation.rs:10952 | 1 億非零 | tableau の候補の非零の合計の上限 | M analysis/hang_20261129/README.md | safe | × | OOM の安全網 |
| zerohalf:MIN_VIOL | src/mip/zerohalf.rs:12 | 0.1 | zerohalf の候補の違反の下限 | N | th | ○ | |
| ENOMOTO_T_MIP_ZH_MAXWORDS | src/mip/zerohalf.rs:152 | 5e7 語 | zerohalf の行列の大きさの上限 | M analysis/worse_dual3_20261212/README.md | safe | × | 当たると 0 本で返る (netdiversion) |
| ENOMOTO_T_MIP_MUSHAGG_COLS / _ROWS / _PAIRS | src/mip/separation.rs:11672 | 4 / 200 / 3000 | MUSHAGG (`cover`) の列・行・行の組の上限 | N (言及: analysis/mushroom_cuts_20261106.md) | eff | ○ | |
| CMIR:δ の候補 | src/mip/cuts.rs:1210, 1222 | 内側の整数列の係数 8 個まで、それぞれ {1, 1/2, 1/4, 1/8} | 既定の CMIR (速い版) で試す δ | H (HiGHS cmir)・S (SCIP の 1/2・1/4・1/8) | eff | ○ | f0 の上限は CMIRGEN `u` で外した |
| ENOMOTO_T_CMIRDELTA_NK / _N / _QMAX | src/mip/cmirdelta.rs:289 | 3 / 8 / 64 | CMIRDELTA `n`: 連続分数で足す δ の数、見る列の数、分母の上限 | M analysis/cmirdelta_20261107.md | eff | ○ | |
| cmirdelta:そろいの判定 | src/mip/cmirdelta.rs:298 | 端数 0.02〜0.98・0.05 以内・内側 4 列以上で半分未満なら LLL | δ を足すかと候補の並べ方 | N | th | ? | |
| ENOMOTO_T_CMIRDELTA_SECS | src/mip/cmirdelta.rs:283 | 20 秒 | CMIRDELTA の全体の時間の上限 | N (言及: analysis/timedep_20261114/inv_D.md) | safe | × | 秒で数える (1T の決定性に注意) |
| finish_cut:効き目の下限 | src/mip/separation.rs:12578 | 1e-5 (違反 1e-6 (1 + 右辺)) | 候補として残す効き目の下限 | N | th | ? | 違反の下限は tol。SCIP の minefficacy は 1e-4 |
| finish_cut:係数の幅 | src/mip/separation.rs:12600 | 1e6 | 係数の幅がこれを超えるカットを捨てる | N | safe | × | |
| ENOMOTO_T_MIP_CUT_SMALL_REL / CUT_SMALL_FLOOR | src/mip/separation.rs:12372 | 1e-4 / 1e-3 | 小さい係数を境界で吸収する閾値 (1e-4 × max(最大係数, 1e-3)) | H (HiGHS postprocessCut) | tol | × | |
| ENOMOTO_T_MIP_VBLIFT_PAIRS | src/mip/vblift.rs:45 | 10000 | VBLIFT (既定 `lmg`) で調べる組の上限 | N (形: analysis/vblift_20261214) | eff | ○ | 求解の始めに 1 回 |
| ENOMOTO_T_MIP_LIFTSPP_ROWLEN / LIFTSPP_GROW | src/mip/liftspp.rs:146 | 64 / 1.0 × 非零 | LIFTSPP (既定 `m`) で持ち上げる行の長さの上限と、足す非零の予算 | N (形: analysis/typegap_20261214) | eff | ○ | 求解の始めに 1 回 |
| ENOMOTO_T_MIP_CUT_POOL_NNZ_MULT | src/mip/separation.rs:6559 | 20 × 問題の非零 (最低 20 万) | カットのプールの非零の上限 | N (言及: analysis/rootgap_20261121/README.md) | safe | ? | 記憶の上限と効き目の配分の両方 |
| ENOMOTO_T_MIP_POOL_EVICT_TO | src/mip/separation.rs:6666 | 0.8 | 上限を越えたらプールをこの割合まで年齢の古い順に捨てる | H (HiGHS HighsCutPool の agelim の形)・値は N | eff | ? | |
| ENOMOTO_T_MIP_POOL_CUTS_PER_NODE | src/mip/solver.rs:24648 | 10 | ノードでプールから戻す本数の上限 | N (100 を試した: analysis/neos-911970_20261020.md) | eff | ○ | 潜りの外のノードだけ |
| solver:ノードのプールの回数 | src/mip/solver.rs:24642 | 2 | 1 ノードでプールのラウンドを回す回数の上限 (resolves < 2) | N | stall | ○ | |
| ENOMOTO_T_MIP_CUT_AGE_LIMIT | src/mip/separation.rs:7744 | 300 | 木の中で効かないカットの年齢の上限 (上の端) | M analysis/beasleyC3_mc11_20261020.md | stall | ○ | ROWKEEP (試作、既定切) が成果で外す案 |
| ENOMOTO_T_MIP_CUT_AGE_PER_ROW / CUT_AGE_MIN | src/mip/separation.rs:7747, 7754 | 0.5 × 元の行 / 30 | 年齢の上限 = clamp(0.5 × 行, 30, 300) | M analysis/beasleyC3_mc11_20261020.md (40 問) | stall | ○ | 問題の大きさで決まる (成果では動かない) |
| ENOMOTO_T_MIP_HCM_AGE_LIMIT | src/mip/separation.rs:7752 | 100 | HiGHS 流のカット管理での年齢の上限 | M analysis/neos-911970_20261020.md (30 と 100) | stall | ○ | STRONG_AUTO で入った問題だけ。HiGHS は 10 |
| ENOMOTO_T_MIP_CUT_AGING_EVERY | src/mip/solver.rs:23649 | 20 ノード | 年齢を超えたカットを LP から外す間隔 | N (言及: analysis/nodesepcap_20261222/README.md) | eff | ? | 行の削除で LP を作り直すのでまとめる |
| ENOMOTO_T_MIP_D2B_AGE | src/mip/separation.rs:7878 | 5 | HL2_D2 `r` (既定): 潜りで外して戻したカットの年齢の上限 | M analysis/d2adapt_20261113.md | stall | ○ | d2adapt は動的にして失敗した記録 |
| ENOMOTO_T_MIP_CUTPOOL_PROP_TRIAL / _MIN_RATE | src/mip/solver.rs:37727, 37812 | 1000 回 / 0.01 | プールの伝播を 1000 回ごとに見て、(締め + 10 × 刈り) / 回 < 0.01 ならやめる | M analysis/cutpool_prop_20261028.md | th | ○ | 既に成果で止める形 (伝播の分担と重なる) |
| solver:プールの伝播の刈りの重み | src/mip/solver.rs:37820 | 10 | 刈ったノードを締めた境界の 10 個分と数える | N | w | ? | |
| ENOMOTO_T_MIP_CUTPOOL_PROP_PASSES / _CONT / _REFRESH | src/mip/solver.rs:37823 | 2 / 0.1 / 512 | プールの伝播の繰り返し・連続列の扱いの割合・作り直しの間隔 | N | eff | ? | |
| ENOMOTO_T_MIP_NODE_CUT_FREQ | src/mip/solver.rs:12137 | 10 | 木の分離 (TREE_SEP、既定) を深さが 10 の倍数のノードで必ず始める | S (SCIP の freq 10 の形)・N | eff | ○ | |
| ENOMOTO_T_MIP_TREE_SEP_RATE | src/mip/solver.rs:12160 | 0.2 | 木の分離が効いた割合 (EMA) がこれ以上なら毎ノード分離する | N (形: analysis/nodesep_aging_20261020.md) | th | ○ | 既に成果の EMA で動く。HiGHS は毎ノード (analysis/proofcmp_20261222) |
| ENOMOTO_T_MIP_TREE_SEP_PROBE | src/mip/solver.rs:12166 | 10 | 割合が低くても 10 ノードに 1 回は分離して割合を測り直す | N (形: analysis/nodesep_aging_20261020.md) | eff | ○ | |
| ENOMOTO_T_MIP_NODE_CUT_ADAPT_GAIN | src/mip/solver.rs:23303 | 0.02 × 残りのギャップ | 木の分離が「効いた」とみなす伸び | N (言及: analysis/neos-911970_20261020.md) | th | ○ | EMA の入力 |
| ENOMOTO_T_MIP_NODE_CUT_ADAPT_ALPHA | src/mip/solver.rs:23307 | 0.05 | 効いた割合の EMA の重み | N | w | ? | |
| ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC | src/mip/solver.rs:12177 | 0.1 | 木の分離の手間の上限 (経過の手間に対する割合) | N (形: analysis/nodesep_aging_20261020.md) | eff | ○ | TICKS `t` で手間 |
| ENOMOTO_T_MIP_TREE_SEP_LP_FRAC | src/mip/solver.rs:12171 | 0.25 (ノードの LP の手間、最低 0.05e9) | 木の分離の手間の上限 (ノードの LP の手間に対する割合) | N (形: analysis/nodesep_aging_20261020.md) | eff | ○ | |
| ENOMOTO_T_MIP_TREE_SEP_ROUNDS | src/mip/solver.rs:24783 | 5 | 1 ノードの分離のラウンドの上限 | N (言及: analysis/densecut_20261113.md) | stall | ○ | |
| solver:ノードの分離を続ける伸び | src/mip/solver.rs:24776 | 1.01 × 前の伸び | 2 ラウンド目以降、伸びが前の 1.01 倍を超えたら続ける | H (HiGHS の木の分離の続け方) | th | ○ | HCM のノードの分離 (24582) も同じ 1.01 |
| ENOMOTO_T_MIP_NODE_CUT_ADAPT_DENSITY / TREE_SEP_DENSITY_COLS | src/mip/solver.rs:12242, 12265 | 10 × 行の平均の非零 / 0.05 × 列 | カットが密 (この大きい方より) なら深さの規則だけにする | N (言及: analysis/densecut_20261113.md) | th | ○ | |
| ENOMOTO_T_MIP_NODE_MAX_CUTS | src/mip/separation.rs:7118, 7267 | 20 | ノードの 1 ラウンドに加える本数の上限 | N | eff | ○ | NODESEPCAP `c` (既定) で行の数の上限は無し |
| ENOMOTO_T_MIP_NODE_CUT_MAXLEN_MIN / _DIV | src/mip/separation.rs:7396 | max(50, 列 / 40) | ノードの分離のカットの非零の上限 (NODE_CUT_MAXLEN 既定) | N | eff | ○ | |
| ENOMOTO_T_MIP_HCM_NODE_SEP_FRAC / _ROUNDS | src/mip/solver.rs:24585, 24587 | 0.1 / 10 | HiGHS 流のノードの分離の手間の上限と 1 ノードのラウンドの上限 | N (言及: analysis/neos-911970_20261020.md) | eff | ○ | STRONG_AUTO で入った問題だけ |
| ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS | src/mip/separation.rs:6923, 7367 | 100 | HiGHS 流のノードの分離・プールの 1 ラウンドの本数 | N (言及: analysis/comboharm_20261124/beasleyC3.md) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_BG_CUTS_MAX_ROUNDS | src/mip/separation.rs:2790 | 1000 | 裏のカットの写しのラウンドの上限 (時間の上限なし) | N | stall | ? | 4T だけ。止めの合図まで回すので実際の上限は根のヒューリスティクスの長さ |
| ENOMOTO_T_MIP_BG_CUTS_STALL | src/mip/separation.rs:6127 | 20 | 重い写し (heavy) の停滞の回数の上限 | N | stall | ○ | 4T だけ |
| ENOMOTO_T_MIP_BG_CUTS_LP_WORK_MIN | src/mip/separation.rs:3009 | 2000 | 写しのカットの LP の反復の上限の下限 (主の根の反復 × 1 と比べる) | M analysis/bg_lp_work_20261102.md | eff | ○ | 4T だけ。BG_CUTS_LP_WORK 既定 `1` |
| ENOMOTO_T_MIP_BG_CUTS_LP_WORK_TIME_MULT | src/mip/separation.rs:4997 | 5 | 写しの LP の時間の上限の倍率 (安全網) | M analysis/bg_lp_work_20261102.md | eff | ? | 4T だけ |
| ENOMOTO_T_MIP_BG_CUTS_WAIT_WIN / _EPS | src/mip/solver.rs:8625 | 5 / 1e-4 | 写しを待つ間、直近 5 ラウンドの伸びが 1e-4 以下なら待たない | M analysis/bgcuts_wait_20261030.md | th | ○ | 4T だけ。既に進みで止める形 |
| ENOMOTO_T_MIP_BG_CUTS_WAIT_MULT / _FRAC / _MIN_LEFT | src/mip/solver.rs:20531, 20540 | 5 / 0.1 / 0.05 | 根の後に写しを待つ時間の上限 (根の秒の倍率・全体の割合・残りの下限) | M analysis/bg_determ_20261102.md・analysis/bgw_overrun_20261031.md | eff | ○ | 4T だけ |
| ENOMOTO_T_MIP_BG_CUTS_BASIS_X_SECS | src/mip/solver.rs:11498 | 1.0 秒 | BG_CUTS_BASIS_X (`lpw`) で基底を渡す根の LP の秒の閾値 | M analysis/basis_nb_20261102.md | th | ? | 4T だけ。秒で数える |
| ENOMOTO_T_MIP_CUT_LP_CONTINUE_MAX | src/mip/separation.rs:5285 | 2 | 時間の上限で止まったカットの LP を解き続ける回数 | M analysis/physiciansched_r3_20261020.md | eff | ? | POOL の `L`・延長のときだけ (既定の `NS` では使わない、参考) |
| ENOMOTO_T_MIP_PROOF_NUM_TOL | src/mip/rcrow.rs:57 | 1e-9 | RCROW (既定 `re`) の被約費用の行の数値誤差の見積もりの係数 | N | tol | × | RCROW の取り分は閾値なしの成果の比 (既に動的) |

### 動的調整の候補として有望なもの (対象 ○ のうち上位 5)

- **ENOMOTO_T_MIP_CUT_STALL (10) と停滞の伸び幅 1e-4**: 根のループを止める主な判定。効く問題 (neos-1456979 は HiGHS が 66 ラウンド、rootcutoff_20261121 で 30 にすると 340.59 → 342.90) と効かない問題で、良い値が逆を向く記録がもうある。
  そのラウンドの成果 (根の下界の上がり) を手間 (LP の反復 + 分離の手間) で割り、根の LP の「伸び ÷ 手間」と比べる形にすれば、回数も幅も要らなくなる。成果はラウンド単位で帰属がはっきりしていて、すぐ出る。ROOTSTOP の `r` (試作) が先例。
- **ENOMOTO_T_MIP_CUT_LP_WORK (0.1 × 根の反復、最低 1000) と ROBUST の `p`・CUTLPCAP の `a`**: 上限に当たるとそのラウンドのカットを全部捨てるので、外れたときの損が大きい (physiciansched6-2・neos-960392・widden の記録)。
  LP_WORK_PREV・ROBUST の `p` で既に半ば動的。解き切った LP の「伸び ÷ 反復」の実績と、上限で止めた LP の途中の伸びを比べて、続けるか捨てるかを決める形にまとめられる。成果は同じ LP の中で測れて遅れない。
- **ENOMOTO_T_MIP_ROOT_MAX_CUTS (50) と CUTSEL_MAXPAR・MIN_REL (0.3・0.5)**: 1 ラウンドに入れる量と質の門。POOL の比べ (計測 23) と広げの規則 (WIDE_MAX) から、問題ごとに良い値が違うと分かっている。
  ラウンドごとの「入れた本数あたりの伸び ÷ LP の手間の増え」で次のラウンドの本数を増減できる (CUTLPCAP の `n` (試作) が本数の側の先例)。成果はそのラウンドに帰属でき、すぐ出る。
- **ENOMOTO_T_MIP_TREE_SEP_RATE (0.2) と TREE_SEP_TIME_FRAC・LP_FRAC (0.1・0.25)**: 木の分離は効いた割合の EMA で既に動くが、「効いた」の閾値 (NODE_CUT_ADAPT_GAIN 0.02) と手間の割合は決め打ち。
  成果を「伸び ÷ 残りのギャップ」や刈ったノードで測り、手間の時計 (TICKS `t`) で割って、LP・分岐との取り分 (LCGBANK・STAGEEFF の `o` と同じ物差し) にすれば閾値は要らない。ノードの成果は刈りで遅れて出るが、子の LP の値で 1 段遅れて帰属できる。
- **ENOMOTO_T_MIP_CUT_AGE_LIMIT / AGE_PER_ROW (300・0.5 × 行、最低 30)**: 問題の大きさだけで決まり、markshare_4_0 と neos5 で向きが逆 (コメントにある 40 問の記録)。HCM の 100 も neos-911970 だけで決めている。
  外した行がまた破られる割合 (ROWKEEP の観測。既定は切だが仕組みはある) と、行を持つことによる LP の手間の増えを比べて年齢の上限を動かせる。成果 (戻った行の数・ノードの LP の反復) は手間の時計で数えられる。ただし d2adapt_20261113 の失敗の記録があるので、潜りの中の外しと混ぜないこと。
