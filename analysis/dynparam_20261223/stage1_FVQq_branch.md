## 分枝・ノード選び・潜り

範囲: 分枝の変数選び (擬似費用・信頼分枝・強分枝)、子の向き、ノード選び (待ち行列・推定値)、潜り (潜り・兄弟・打ち切り)、4 スレッドの木の分け方。
ファイルは src/mip/pseudocost.rs・queue.rs・plunge.rs・rcstrong.rs・nodeprof.rs・replay.rs と、src/mip/solver.rs の該当部分。
既定の道は `ENOMOTO_MIP_DFSBB=2` (HiGHS 型)・`ENOMOTO_MIP_GAP1=uw`・`ENOMOTO_MIP_DEGEN_BRANCH=l`・`ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP=0.1`・
`ENOMOTO_MIP_GAP1_FFADAPT=e`・`ENOMOTO_MIP_RCSTRONG=k`・`ENOMOTO_MIP_PARSB=1q` で見た。nodeprof.rs・replay.rs は診断 (`ENOMOTO_MIP_BRANCH_REPLAY` などの `env_str!`) だけで載せる値はない。
plunge.rs (`PLUNGEDEEP`)・`NODESEL_BANDIT`・`DFSPQ`・`SB_ADAPT`・`SBDEGEN`・`SB_AGREE`・`ROOTSB`・`HYNORM`・`CWM`・`TREE_RACING`・`POOL2_TAKE` は `env_str!` の試作で既定は切なので除いた (過去の動的化の記録として備考に引く)。

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `ENOMOTO_T_MIP_SB_QUOT` | src/mip/solver.rs:31399 | 0.125 | 強分枝の木の予算の傾き (強分枝以外のノード LP の反復の 0.125 倍) | N (analysis/relps_20261127/scip_compare.md 3 節: SCIP 10.0.2 は 0.5、当方は根の強分枝も予算に入る) | eff | ○ | 動的化の失敗の記録: `SBDEGEN` (予算を効き目のシグモイドで内分、1T 中立・4T 3% 遅く既定にせず、analysis/sbdegen_20261126 5 節)・`SB_ADAPT` (analysis/sbadapt_20261124 6 節、不採用) |
| `select_branch_inner:25000` | src/mip/solver.rs:31400 | 25000 | 強分枝の木の予算の切片 (反復) | N (同上。SCIP は 100000、試作 `SB_BUDGET_HIGHS` は切) | eff | ○ | 上の傾きと同じ仕組み。h80x6320d の主スレッドは 100 ノードほどで予算に当たる (コメント) |
| `select_branch_inner:base_thr` | src/mip/solver.rs:31456-31460 | 1.0〜5.0 | 信頼度の閾値 (観測の回数)。予算の残り prio で 1〜5 を内分 | S (relps の minreliable 1・maxreliable 5、scip_compare.md 1 節) | th | ○ | 既に予算の残りで動く。`ENOMOTO_T_MIP_MINREL` はここに効かない (scip_compare.md 6 節の注意) |
| `ENOMOTO_T_MIP_SB_LOOKAHEAD` | src/mip/solver.rs:31481・31508 | 9 | 最良が更新されない候補がこの数 × (1 + 信頼できない割合) 続いたら強分枝をやめる | S (relps lookahead 9、scip_compare.md 4 節) | stall | ○ | 試作 `PLSB` (確率的な打ち切り、analysis/plsb_20261110.md) は切。根の `ROOTSB` の `l` も切。**訂正 (2026-12-23、Ewwj)**: 既定の打ち切りは PLSB (`ENOMOTO_MIP_PLSB` 未設定で `gxu`、0.1.7 から既定、src/mip/plsb.rs `plsb_cfg`) で、lookahead は PLSB が判定できない (暫定解なし・標本不足) ときの控えと、判定を始める 0.6 × lookahead に効く。lookahead 4.5 で 1T の 11 問中 5 問の道筋が変わる |
| `select_branch_inner:0.5` (先読みの同点) | src/mip/solver.rs:32489 | 0.5 | 最良と同点の候補を先読みに 0.5 回と数える | S (relps:2133-2155) | w | ? | LOOKAHEAD と同じ仕組み |
| `ENOMOTO_T_MIP_SB_MAXCAND` | src/mip/solver.rs:31482・31509 | 100 | 1 ノードで強分枝する候補の上限 | S (relps initcand 100) | eff | ○ | `PARSB` の投機もこの数の内まで |
| `ENOMOTO_T_MIP_SB_ITERMULT` | src/mip/solver.rs:31477・31507 | 4 | 強分枝の子 LP の反復上限 = ノード LP の平均反復の 4 倍 | M (analysis/mip_opt_eval_20261011.md: 2 → 4 で 40 問 SGM −1.7%。SCIP は 2) | eff | ○ | 試作 `SBRESTART` (再スタート前は 1/4) は切 |
| `select_branch_inner:20` | src/mip/solver.rs:31477 | 20 | 子 LP の反復上限に掛ける (1 + 20 / ノード数) (始めのノードで広げる) | S (relps inititer の式) | eff | ○ | ITERMULT と同じ式 |
| `select_branch_inner:10・500` | src/mip/solver.rs:31477 | 10・500 | 子 LP の反復上限の下限・上限 | S (relps maxinititer 500) | eff | ○ | 上限で止まった子の途中の値は擬似費用に入れない (試作 `PCL` の `a`・`RELPS` の `c` は切) |
| `select_branch_inner:0.8・2.0` (退化) | src/mip/solver.rs:31429 | 0.8・2.0 | 双対退化 (被約費用 0 の割合 ≥ 0.8 か、比 ≥ 2.0) のノードでは強分枝しない (根以外) | S (relps degeneracyaware、analysis/sbdegen_20261126 1 節) | th | ○ | 連続化の失敗: `SB_ADAPT` の f_B (analysis/sbadapt_20261124 6 節: 10teams・noswot の得を消す)。対象 3 問では一度も起きず (sbdegen 2 節) |
| `select_branch_inner:5` (境界の変更) | src/mip/solver.rs:32470 | 5 | 強分枝で締めた境界がこの数たまったらノードの LP を解き直す | S (relps maxbdchgs 5、scip_compare.md 2 節) | th | ? | 試作 `SB_FIX_RESOLVE` (毎回解き直す) は切 |
| `ENOMOTO_T_MIP_MINREL` | src/mip/pseudocost.rs:174・454・465 | 8 | 列の観測と全体の平均の混ぜ方 w = min(1, 0.9 + 0.1 n / 8) | N (scip_compare.md 1 節: 当方だけの形) | w | ○ | 強分枝の信頼度には使わない。試作 `CWM` の `ab` で min_reliable を動かす口がある (切) |
| `Pseudocost::avg_up/avg_down:1.0` | src/mip/pseudocost.rs:432・442 | 1.0 | 全体で観測のない向きの単位あたりの伸びの代わり | N | w | ? | 試作 `HYNORM` の `h` (他方の向きの平均) は切。目的の尺度に依存 |
| `ENOMOTO_T_MIP_HY_PS_FLOOR` | src/mip/pseudocost.rs:668・745 | 0.1 | 擬似費用の項の正規化の下限 s(v, max(平均, 0.1)) | S (relpscost calcScore の 0.1) | th | ○ | 目的の刻みが小さい問題で潰れる (neos-957323、pseudocost.rs:654 のコメント)。`GAP1` の `s` (1e-6)・`HYNORM` (analysis/hynormw_20261209) は切 |
| `hybrid_x:0.1` (推論・衝突の s の床) | src/mip/pseudocost.rs:583 | 0.1 | 推論・衝突の項の正規化の下限 | S (同上) | th | ? | PS_FLOOR と同じ閉包 `s` の決め打ち |
| `ENOMOTO_T_MIP_HY_INF_W` | src/mip/pseudocost.rs:665 | 1e-4 | 推論の項の重み | S (relpscost の inference weight) | w | ○ | analysis/p2inf_20261119/README.md 7 節で入れ切りを確かめた。DEGEN_BRANCH の w で 1 へ寄る |
| `ENOMOTO_T_MIP_HY_CUT_W` | src/mip/pseudocost.rs:666 | 1e-4 | 打ち切りの項の重み | S (relpscost の cutoff weight) | w | ○ | 同上 |
| `hybrid_x:0.01` (打ち切りの率の床) | src/mip/pseudocost.rs:746 | 0.01 | 打ち切りの率を定数で割る正規化 | S | th | ? | `HYNORM` の `c` (平均で割る) は切 |
| dynw (`ENOMOTO_T_MIP_HY_DYNW_MULT`) | src/mip/pseudocost.rs:616・658・667 | 1 (`GAP1` の `w`) × 1.0 | 推論・打ち切りの項と擬似費用の項の比重 | M (analysis/gap1_tree_20261109.md: SCIP の dynw = (実行不能の葉+1)/(打ち切りの葉+1) を 1 に固定) | w | ○ | もとは成果 (葉の閉じ方) で動く SCIP の仕組みを既定で止めたもの = 動的から定数へ戻した記録 |
| `ENOMOTO_MIP_CONFLICT_WEIGHT_RAMP` | src/mip/solver.rs:48042・22506 | 0.1 | 衝突の項の重みの上限 w (σ を掛ける) | M (analysis/p2inf_20261119/README.md 8.4 節。SCIP conflictweight 0.01 の 10 倍) | w | ○ | 既に動的 (窓ごとの 衝突/ノード のシグモイド)。主の木だけ。一律の重みは misc07・rout で害 |
| `ENOMOTO_T_MIP_CW_RAMP_MID` | src/mip/solver.rs:22496 | 0.69 | シグモイドの真ん中 (衝突/ノード) | M (p2inf_20261119 8.4 節: 害 ≤ 0.62・得 ≥ 0.76 の間) | th | ○ | 既に動的な仕組みの中の値。試作 `CWM` で Δ を学ぶ口 (切) |
| `ENOMOTO_T_MIP_CW_RAMP_S` | src/mip/solver.rs:22496 | 0.1 | シグモイドの幅 | M (同上) | th | ○ | 同上 |
| `ENOMOTO_T_MIP_CW_DYN_WINDOW` | src/mip/solver.rs:22485 | 200 | 衝突/ノード を測る窓 (ノード) | M (p2inf_20261119 5 節の数え上げ) | eff | ○ | 同上。ノード数で数える (1T 決定的) |
| `run:0.5` (RAMP の移動平均) | src/mip/solver.rs:22495 | 0.5 | 窓の r を前の値と半々にならす | N | w | ? | 同上 |
| `run:0.5` (HiGHS 式の衝突スコアへ) | src/mip/solver.rs:22508 | 0.5 | σ ≥ 0.5 の間だけ HiGHS 式の衝突スコア (`RAMP_HCS`) にする | M (p2inf_20261119 8.4 節) | th | ? | 同上 |
| `bump_conflict_scaled:1.02` | src/mip/pseudocost.rs:347・369 | 1.02 | 衝突スコアの増分を 1 回ごとに 1.02 倍 (古いものほど軽い) | H (increaseConflictWeight) | w | ○ | `CONFBUMP` の `b` (既定) で 1/説明の長さを掛ける (analysis/cwrefit_20261210) |
| `ENOMOTO_MIP_WPROD` (`gain_prod`) | src/mip/pseudocost.rs:792 | min^0.8·max^1.2 | 両側の見積りの組み方 (重み付き幾何平均 0.4・0.6 の 2 乗) | C (Xpress 10、Shah & Dey) + M (analysis/survey_20261202 3・4 節、candp_20261203) | w | ○ | `r` (比の規則) は切 |
| `ENOMOTO_MIP_DEGEN_BRANCH=l` | src/mip/solver.rs:31072 | 真ん中 0.8・傾き 10 | 木の双対退化の平均 r から w = σ を作り、擬似費用の項を (1−w) 倍・推論などを 1 へ寄せる | M (analysis/degenbr_20261130 1 節。0.8 は退化の強分枝省き、10 は HiGHS の物差しの流用) | th | ○ | 既に動的 (r で連続)。スレッドごとの平均 |
| `select_branch_inner:1e-6` (同点) | src/mip/solver.rs:31333 | 1e-6 | `GAP1` の `w` (first fail) で同点とみなす点数の幅 | M (analysis/deep_chromatic_20261203 5 節) | tol | × | 並べ替え自体は下の FFADAPT で動的 |
| `ENOMOTO_MIP_GAP1_FFADAPT` | src/mip/solver.rs:10398・31186 | e | first fail を効いている間だけ使う (並びが変わった分枝の子が実行不能で閉じた割合で比べる) | M (analysis/regress_20261205 の neos-933966・ff_adapt.md) | th | ? | 既に動的 (成果連動)。決め打ちの値はない |
| 子の向き (`prefer_up`) | src/mip/solver.rs:25093-25097 | 値なし (同点は 端数 ≥ 0.5 で上) | 擬似費用の見積りの小さい側へ潜る | N | th | ? | `CHILD_HIGHS` (推論/費用)・`GAP1` の `r` (根の解に近い側) は切。数を持たず、規則の選びだけ |
| 推定値 (`estimate_gain`) | src/mip/solver.rs:25083・src/mip/pseudocost.rs:768 | 値なし | 子の推定値 = LP の値 + Σ min(上, 下の見積り) | S (SCIP の estimate) | w | ? | 擬似費用の質に従って動く |
| `ENOMOTO_MIP_DFSBB` | src/mip/solver.rs:10782 | 2 | 木の進め方 (HiGHS 型: 潜り 100 ノード・k 回に 1 回下界最小) | M (analysis/treeclose_20261114.md 9.37〜9.42、cand1118) | th | ? | 切り替え。`=1`・`3`・`4` と `NODESEL_BANDIT` (9.12〜9.35: 区間の下界の伸びを報酬にした学習が効かず) は切 |
| `ENOMOTO_T_MIP_HGS_BB_EVERY` | src/mip/solver.rs:22160・src/mip/queue.rs:756 | 10 | 下界最小以外をこの回数取ったら下界最小を取る | H (prepareNodes) + M (treeclose_20261114.md 9.42: k = 1・3・10・30 は区間内、k30 0.932 [0.792, 1.076]) | eff | ○ | 4T でも各スレッドの手元の待ち行列で数える |
| `NodeQueue::est_of:0.5` | src/mip/queue.rs:717 | 0.5・0.5 | 優先度 = 0.5 × 下界 + 0.5 × 推定値 | H (popBestNode) | w | ○ | 同点は深い方 |
| `ENOMOTO_T_MIP_HGS_PLUNGE_NODES` | src/mip/solver.rs:27466・21963 | 100 | 1 回の潜り (兄弟への戻りを含む) のノード数の上限 | H (plungeLimit) + M (treeclose_20261114.md 9.42: p300 と区間内) | stall | ○ | 写し違いの見込み (当方は潜りの途中で止める、HiGHS は潜り終えた後だけ、analysis/plunge_20261222 1 節)。Φ・トンプソンの案 (t・n・r) は不採用 (plunge_20261222 8 節)。`HIGHS_CUTMGMT` の間は `HCM_PLUNGE_NODES` 100 も同じ値 |
| `ENOMOTO_T_MIP_PLUNGE_DEPTH_MAX` | src/mip/solver.rs:25344 | 200 | 潜りの通算の深さの上限 (待ち行列から取ったときだけ 0 に戻る) | N (treeclose_20261114.md 9.3 節: 以前の値を変えられるようにしただけ) | stall | ○ | 多くは 100 ノードが先に当たる。`PLUNGEDEEP` の `l` で外す試作は切 (小さな得の気配、plunge_20261222 8 節) |
| `nb_plunge_quot` (潜りの打ち切りの割合) | src/mip/solver.rs:27295-27297・25329 | 1.0 (DFSBB=2) | 子の下界が 全体の下界 + q (打ち切り値 − 全体の下界) を超えたら潜らない | H (cand1116f の PLUNGE_QUOT=1、analysis/gate2_20261117/dfspq/README.md) | th | ○ | 動的化の記録: `DFSPQ` (子の下界の位置のシグモイドで q、特徴で分けられず区切り、gate2_20261117/dfspq)。`HGS_OPT` の `p` で 0.25 (切) |
| `nb_sibling_quot` (兄弟へ戻る割合) | src/mip/solver.rs:27333-27336・22005 | 1.0 (DFSBB=2) | 兄弟の下界が 全体の下界 + q (打ち切り値 − 全体の下界) 以下なら戻る | H (同上) | th | ○ | 兄弟へ戻るかを学ぶ `PLUNGEDEEP` の t・n は不採用 (plunge_20261222 8 節) |
| `ENOMOTO_MIP_MEM1_SIBLU`・`ENOMOTO_MIP_MEM1_SIBLU_ROWS` | src/mip/solver.rs:25290 | 1・1000 | 親の LU を持たせる兄弟の数と、間引く LP の行数の下限 | M (analysis/mem_default_20261104.md・memcap_b_20261104.md) | safe | × | 記憶の上限 |
| `ENOMOTO_T_MIP_INTNODE_BRANCH` | src/mip/solver.rs:23799 | 1 | 整数の LP 解を確かめられないノードを閉じずに分ける | M (analysis/highsfix_20261211) | safe | × | 正しさのための入り切り |
| `ENOMOTO_T_MIP_RCSTRONG_KFRAC` | src/mip/rcstrong.rs:214 | 0.05 | 根の被約費用の行に入れる列の下限 (min(|d|×幅, G) ≥ 0.05 G) | M (analysis/rcstrong_20261111.md) | th | ○ | 打ち切り値が変わるたびに作り直す |
| `ENOMOTO_T_MIP_RCSTRONG_KMAX` | src/mip/rcstrong.rs:215 | 2000 | その行の列の上限 | M (同上) | eff | ○ | `GK_INT` は `g` が既定で切なので効かない |
| `ENOMOTO_T_MIP_TREE_SPAWN_NODES` | src/mip/solver.rs:21595 | 2 | 従のスレッドを始める待ち行列のノード数 | N (analysis/paridle_20261126/README.md に記述) | th | ○ | 4T だけ。`PARIDLE` の `e` (1) は切 |
| `ENOMOTO_T_MIP_TREE_START_NODES` | src/mip/solver.rs:21609 | 8 | 主がノードを渡し始めるまでの控え (待ち行列のノード数) | N (analysis/tree_parallel_profile_20261013.md 表) | th | ○ | 4T だけ。`PARIDLE` の `h` (既定) で、待つ従がいれば控えを早く終える (既に状況で動く) |
| `ENOMOTO_T_MIP_TREE_HOLD_SECS` | src/mip/solver.rs:21606 | 1.0 秒 | 同じ控えの秒の上限 | N (paridle_20261126 2 節: 最初の待ち 3.5%) | th | ? | 4T だけ。壁時計 (手間の時計でない) |
| `ENOMOTO_T_MIP_TREE_SYNC_EVERY` | src/mip/solver.rs:21630 | 64 | 大域の境界・双対証明・衝突を取り込む間隔 (ノード) | N (treeclose_20261114.md 9.75: 診断で口を足しただけ、mas76 で 8 が速い気配) | eff | ○ | 4T だけ |
| `ENOMOTO_T_MIP_TREE_PC_SYNC` | src/mip/solver.rs:21648 | 16 | 擬似費用の観測を共有と合わせる間隔 (ノード) | N (treeclose_20261114.md 9.75 の表) | eff | ○ | 4T だけ。衝突スコアはスレッドごと |
| `run:64` (木の重みの知らせ) | src/mip/solver.rs:21644 | 64 | ヒューリスティクス役の起動の判定に手元の木の重みを出す間隔 | N | eff | ? | 4T だけ。役の判定は HNG2 の分担 |
| `ENOMOTO_T_MIP_TREE_LOCAL_CAP` | src/mip/solver.rs:21760 | 1000 | 手元の待ち行列の上限。超えた分は下界の小さい順に共有へ出す | M (コード 21745 のコメントの 40 問、docs/improvement_history.md 9138 行、analysis/tree_close1_20261104.md) | eff | ○ | 4T だけ。2・8 は証明の問題で遅い。取り込んだノードの 86% が処理前に出し直し (analysis/pool_bound2_20261104.md) |
| `ENOMOTO_T_MIP_TREE_BALANCE_EVERY` | src/mip/solver.rs:21769 | 32 | 共有の待ち行列との下界の釣り合いを見る間隔 (ノード) | N (pool_bound2_20261104.md に記述) | eff | ○ | 4T だけ |
| `ENOMOTO_T_MIP_TREE_BALANCE_Q` | src/mip/solver.rs:45137 | 0.2 | 共有の最小の下界が 自分 − 0.2 × (打ち切り値 − 全体の下界) より良ければ 1 個取る | N (pool_bound2_20261104.md・partree_race_20261021.md で 0 を試した) | th | ○ | 4T だけ |
| `pool_donate:1/2`・`run:2` (渡す数) | src/mip/solver.rs:44099・21741 | 半分・2 | 待つ従に渡す数を手元の半分までにし、手元に 2 個残す | N | eff | ? | 4T だけ。`POOLDON` の `p` (1 個) は切 |

既定の範囲には入るが主の木では効かないもの (載せない): `ENOMOTO_T_MIP_PLUNGE_QUOT` 0.25・`SIBLING_QUOT` 0.25・`PLUNGE_NODES_DIV` 10・`_MAX` 1000・
`BB_EVERY` 10・`BB_EVERY_INC` 4・`PROOF_BB_EVERY` 1 は `DFSBB=2` の主の木では使われず、サブ MIP (`DFSBB` は主の木だけ) でだけ効くので HNG2 の分担。
`NB_*`・`NB2_*`〜`NB5_*`・`DFSBB_W`・`DFSBB_C` などは `NODESEL_BANDIT`・`DFSBB=1/3/4` の中だけ。`PARSB=1q` は投機で、結果は逐次と同じ (道筋を変えない) ので対象外。

### 動的調整の候補として有望なもの (上位 5)

- `ENOMOTO_T_MIP_SB_LOOKAHEAD` (9)・`ENOMOTO_T_MIP_SB_MAXCAND` (100): 成果は同じノードの中ですぐ出る (候補を何本目で最良が更新されたか、
  更新が強分枝の反復の何割の時点か)。「最良の更新の位置の分布 / 1 候補あたりの子 LP の反復」で、先読みの本数の限界効用を手間の時計で直接測れ、
  帰属もそのノードの選びに閉じる。PLSB (確率的な打ち切り) は 0.1.7 から既定 (`gxu`) で、lookahead を置き換えている (2026-12-23 に訂正、Ewwj。初めは「既定では使っておらず」と誤って書いた)。
- `ENOMOTO_T_MIP_SB_ITERMULT` (4) と上限 10〜500: 上限で止まった子の割合と、止まった子が選びを変えたか (止まらずに解けば順位が変わったか) を
  反復で割って測れる。成果が遅れず、1T で決定的に数えられる。M 問題 (dano3_5 など) で子の LP を解き切ると下界が大きく上がる記録 (analysis/disj_20261119.md 9 節) があり、
  良い値が問題ごとに違いそう。
- 強分枝の予算 `ENOMOTO_T_MIP_SB_QUOT` (0.125)・切片 25000: 成果 (強分枝で選びが擬似費用の 1 位から変わった割合、子が切れて固定できた数) を
  強分枝の反復で割る形は SBDEGEN で既に作ってあり測れる。ただし SBDEGEN は 4T で 3% 遅く既定にしなかった (sbdegen_20261126 5 節) ので、
  選びが変わった「割合」でなく、変わった選びの後の木の大きさ (部分木の閉じる手間) まで成果に入れられるかが鍵。帰属が遅れる点に注意。
- `ENOMOTO_T_MIP_TREE_SYNC_EVERY` (64)・`ENOMOTO_T_MIP_TREE_PC_SYNC` (16) (4T): 1 回の取り込みで入った境界・証明が刈ったノード・締めた境界の数を、
  同期にかかった手間 (`tprof.sync_s` が既にある、手間の時計に直せる) で割れる。成果がすぐ出て、取り込みの回に帰属できる。mas76 で間隔 8 が速い気配の記録があり、
  問題によって良い間隔が違いそう。4T だけなので 1T の決定性に触れない。
- `ENOMOTO_T_MIP_HGS_BB_EVERY` (10): 下界最小を取った回の大域の下界の伸びと、推定値で取った回の暫定解の改善・刈った重みを、それぞれの手間で割って比べられる
  (待ち行列の取り出しの種類ごとに帰属できる)。掃引 (treeclose 9.42) で k = 3・30 が区間内ながら 0.95・0.93 で、問題ごとの差がありそう。
  ただし暫定解の改善は遅れて出るので、PLUNGEDEEP の Φ (plunge_20261222 8 節: 深さの重みで勝つ腕が片側に固まった) と同じ偏りを避ける物差しが要る。
  同じ理由で `HGS_PLUNGE_NODES` (100) は上位に入れなかった (Φ・トンプソンの案が不採用)。