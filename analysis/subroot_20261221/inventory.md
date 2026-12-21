# サブ MIP の「根の処理」が本体より軽い所の一覧

- 対象: 作業木 `6a205bb885` (変更なし) の `src/mip/mod.rs`・`src/mip/solver.rs`・`src/mip/separation.rs`・`src/presolve.rs` ほか。行番号は今の作業木のもの。
- 読んだだけ (ビルド・実行なし)。既定値は `env_def!`・`tunable!` の既定から読んだもの。
- 「本体」= 外側の最初の求解 (`submip` 偽・`restarts == 0`・`outer_first`)。「サブ MIP」= `MipParams::submip_base` (solver.rs:148) で作る根の RENS・RINS など (深さ 1、主のスレッドか別スレッドで 1 スレッド)。
- 木の中・発見法・木の探索・再スタート・診断 (eprintln・DEBUG・DIAG・_COUNT) は除いた。試作で既定が切のものは、件数を増やさないよう末尾の「試作 (既定は切)」にまとめた。

## 0. `ENOMOTO_MIP_SUBMIP_HIGHS` の既定 (mod.rs:15668 `fn submip_highs`)

- 既定 `-s` = `p`・`c`・`g`・`t`・`i`・`h`・`f` が入り、`s` は切。`q` はまとめ (`1`・`-…`) に入らないので **既定では切**。
- 根の処理に効くのは `p` (前処理を親と同じ: `pre_submip = params.submip && !submip_highs('p')`、mod.rs:3822 で `presolve_mip` の `submip` 引数が偽になる)、`c` (根のカットを親と同じだけ: 25 ラウンド・停滞 10・時間はサブ MIP の時間の 5 割、`cut_agg` も親と同じ)、`q` (集約カットの枠 50、既定は切。本体の `CUT_AGG` 既定 `f` にも `q` はないので **本体と同じく切**)。`t` はサブ MIP の時間の上限 (根の外側のサブ MIP は残り時間、heuristics.rs:2121-2135)。
- 注意 (重要): `p` が入っても `PRESOLVE_IN_SUBMIP` (mod.rs:3093、mod.rs:3830 で `params.submip` を立てる) を見る段と、`params.submip` を直に見る段 (`solve_problem_inner` の中の後段) は、サブ MIP では今も回らない。`p` で揃うのは `presolve_mip(..., submip, ...)` の **引数** だけを見る段。
- 注意: `ENOMOTO_MIP_SUBMIP_HIGHS_TRIM` (既定 `r`、heuristics.rs:2996 `hs_drop`) は **外側の再スタートの後の根のサブ MIP** で全部の文字を抜く (`SUBMIP_HS_DROP`)。そのサブ MIP (と入れ子) では `p`・`c` が切で、下の表の「既に同じ」の行も軽い形 (`pre_submip` 真、5 ラウンド・停滞 3・時間 1 割) に戻る。

凡例 (最後の列): **危** = サブ MIP で本体と同じにすると外側の状態 (共有の static・Mutex・同じスレッドの thread_local・本体だけの補助スレッド) を書き換える恐れ。**注** = thread_local を外側と共有するが退避・復元の仕組みがある、またはスレッドの数を増やす。**―** = 触らない (その求解の中だけ)。**[スレッド]** = 本体だけの補助スレッドを立てる所。

## (A) 前処理

| ファイル:行 | 中身 | 本体 | サブ MIP | 既定の submip_highs で既に同じか | 外側の状態に触るか |
|---|---|---|---|---|---|
| mod.rs:1291 | VUBAGG (変数上限の行の双対の集約、列 x = y)。`solve_mip` の入口 (前処理の前) でかける | 入 (`ENOMOTO_MIP_VUBAGG` 既定 1) | 通らない (サブ MIP は `solve_problem` を直に呼び入口を通らない。親の問題は既に集約済み) | 違う (p と無関係) | ― |
| mod.rs:3281 | latk (markshare 型を格子点の列挙で解く、`HNFPRE_LAT` の `k`) | 入 (`outer`) | 回さない | 違う | ― |
| mod.rs:3272 | PRR の印 (`PRR_APPLIED`・`PRR_OFF`・`ROOT_LP_FAILED`) を求解の始めに消す | 外側だけ消す | 消さない (外側のものをそのまま持つ) | 違う | **危** (同じスレッドの thread_local を外側と共有) |
| mod.rs:3736 | `premarg::start`・`set_base` (限界の効率で繰り返す段を打ち切る `PREMARG` `g` の記録の始め) | 記録する (既定 `rdgcvsp`) | 記録を始めない (`g` の打ち切りの基準がない) | 違う | **注** (premarg は thread_local。外側の記録を消さないためにサブ MIP では始めない) |
| mod.rs:3767 | 前処理の並列のスレッド数 `PREPAR_THREADS` | `threads` | 1 (`RestorePar` で戻す) | 違う | **注** [スレッド] (並列のプロービングの rayon のプールを作る数) |
| mod.rs:3791 / 3797 / 9180 | PRECHAIN (前処理の途中で FJ・Local-MIP のスレッドを立て、根の FJ に引き継ぐ) | 入 (`PRELCG` に `A` を含む既定 `APQJUK` で `ebLib`) | 立てない (`outer_first`、9180 は `!PRESOLVE_IN_SUBMIP`) | 違う (p では揃わない) | **危** [スレッド] (prechain の thread_local・static `BATON_MODE`。サブ MIP の前処理が連鎖を乗り換えさせた前例: analysis/restchain_20261111.md) |
| mod.rs:3806 | 前処理の重い段の期限 `PRESOLVE_DEADLINE` | 本体の時間の上限 | サブ MIP の時間の上限 (根の外側のサブ MIP は `t` で残り時間、木の中は 7%・6 秒) | 仕組みは同じ (値が違う) | ― (退避・復元あり) |
| mod.rs:3815 / 9261 | 前処理の LP による固定 (`lp_probe`) | `lp_probe_secs` は Some だが **既定の `ROOTLPP=twx` の `x` で前処理の中では飛ばし**、根のカットの後の LP プロービング (C 節) に任せる | `lp_probe_secs` が None (回さない) | 前処理の中では **実質同じ** (どちらも回さない) | ― |
| mod.rs:9153 | 早めのプロービングとかけ直し (`quick_probe_fixings`、列の多くが固定されたら前処理をかけ直す) | 入 (`lp_probe_secs` が Some) | 回さない (`lp_probe_secs` が None) | 違う | ― |
| mod.rs:3825 / 9189 | 前処理の中の早めの FJ (`FEAS_FJ_EARLY` 既定 `fl`、FJ2 と Local-MIP を並べる) | 入 | 回さない | 違う | [スレッド] (`threads` 本で回す) |
| mod.rs:9205 | VBCLQ `e` (LP による固定の前の VB01 の解と pseudoobj の固定、固定したら前処理をかけ直す) | 入 (`ENOMOTO_MIP_VBCLQ` 既定 `e`) | 回さない | 違う | **注** (`VBCLQ_E_RAN`・`VBCLQ_E_SOL` は thread_local。中で入れ子のサブ MIP を解く) |
| mod.rs:3868 / 9239 / 9297 | PRELCG (前処理の LCG の回、境界を締めたら前処理をかけ直す。LP による固定の後の 2 回目もある) | 入 (`APQJUK`) | 回さない (`outer_solve`、`!PRESOLVE_IN_SUBMIP`) | 違う | **危** [スレッド] (static `THREADS`・`MSTAT`、並列の LCG `par_abandon`) |
| mod.rs:3854 | CLRSYM (前処理の一番前で色の組を見つけ、衝突する分割の行を固定した問題にする) | 入 (既定) | 回さない (`outer_solve`) | 違う | **注** (`carry::set_sym_active` を外側の木の知識に付ける) |
| mod.rs:3105 / 10429 | プロービングの後の前処理のかけ直し (`PROBE_REPRESOLVE`、既定 1。最大 2 回、締め付けだけの周は PRR_TIGHT `o` で 0.0008 の打ち切りまで) | 入 | **回さない** (`prr_active` が `PRESOLVE_IN_SUBMIP` で偽、`prr_early_return`) | 違う (p では揃わない。`ENOMOTO_MIP_PROBE_REPRESOLVE_SUBMIP` で入る) | **危** (`PRR_APPLIED` 10347・10525、`PRR_LOOP_OWNER` が同じスレッドの thread_local。外側が根の LP の失敗時の解き直しの判定に使う) |
| mod.rs:10410 | PRR_TIGHT・ENUM_ADAPT の締め付けのかけ直しの繰り返し | 入 (`o`・`1stz`) | 回さない (上と同じく PRESOLVE_IN_SUBMIP) | 違う | **危** (上と同じ) |
| mod.rs:13086 / 14351 | PREMARG `r` (前の回が成果 0 で列の範囲が狭まっただけならプロービングを省く) | 入 (省ける) | 使わない (毎回プロービングする) | 違う (**サブ MIP の方が重い向き**) | **注** (`PROBREP_LAST` は thread_local) |
| mod.rs:13482 / 14062 | 並列のプロービング (`PREPAR` 既定 `ple` の `p`・`e`) | 入 (`PREPAR_THREADS` 本) | 逐次 (`in_submip_thread()` と `PREPAR_THREADS = 1`) | 違う (結果は同じ、時間だけ) | **注** [スレッド] |
| mod.rs:16714 | DLSTRICT `s` (期限を過ぎたら等式の疎化の残りを試さない) | 入 | 使わない (期限まで続ける) | 違う (**サブ MIP の方が重い向き**) | ― |
| mod.rs:4023 | DUALEQ (前処理の最後に双対の議論で不等式行を等式にし、前処理をかけ直す) | 入 (既定 1、`DUALEQ_CS` 1) | 回さない (`!params.submip`) | 違う | ― |
| mod.rs:4089 | HNFPRE (整数列だけの等式の Hermite 標準形) | 入 (既定 `full`) | 回さない | 違う | ― |
| mod.rs:4628 | クリーク行の拡張 (`extend_clique_rows`) | 入 | 入 (`submip_highs('p')`) | **既に同じ** | ― |
| mod.rs:4631 | ROWCLEAN (境界だけで満たされる行を落とす) | 入 (既定 1) | 回さない (サブ MIP で道筋が変わった noswot のため意図して外している、presize240 の 8 節) | 違う | ― |
| mod.rs:4651 | SMS `p` (単一機械の位置の行を足す) | 入 (既定 `p`) | 回さない | 違う | **注** (`sms::note_found(chain_id)` の記録) |
| mod.rs:4690 / 4778 | DEPDROP `sa` (構造の検出の後・対称性の検出の後に従属な等式を消す) | 入 | 回さない (solver.rs:8922 の `depdrop` もサブ MIP ではしない) | 違う | ― |
| mod.rs:4695 | `build_prestruct` (変数上下限などの構造を 1 回だけ作り全スレッドで共有) | 入 | 作らない (分離が呼ぶたびに作る。結果は同じ、手間だけ) | 違う | ― |
| mod.rs:4724 | ROWDOM (ほかの行と境界から出る不等式の側を外す) | 入 (既定 1) | 回さない | 違う | ― |
| mod.rs:4742 | 成分分解 (`compsplit::try_solve`) | 入 | 入 (`ENOMOTO_MIP_SUBCOMP` 既定 1) | **既に同じ** | ― |
| mod.rs:4743 | 対称性の検出と対称性の行 (`add_symmetry_rows`)、solver.rs:9954-9995 の orbitope・軌道の表 | 入 | 回さない (表は空。`ENOMOTO_MIP_SUBB_SYM` の試作だけ入る) | 違う | **危** (`SYM_CUT_GENS` などの thread_local を外側と共有。`subb::SymScope` が退避・復元する仕組みは試作の中だけ) |
| mod.rs:8751 / 8776 / 9341 / 8980 / 13356 / 13418-13436 / 15471 / 8852 | `presolve_mip` の引数 `submip` だけを見る段: 支配される 0-1 列の固定 (DOMCOL・INTSING `o`)、VBLIFT (`lmg`)、プロービングの成果連動の上限 (3 秒・手間 1.15e9/3e9。偽ならサブ MIP 用の 0.5 秒・5e8)、同値な列・EQUIV2・含意のクリーク、幅の小さい列の余裕、premarg の一時停止 | 入 | 入 (`p` で引数が偽) | **既に同じ** (TRIM でサブ MIP が `p` を抜くときは全部切) | **注** (DOMCOL の `PREMARG_DOM`、`knowscope::add` は thread_local。前処理の中の入れ子のサブ MIP では外側の前処理の途中の値と混ざりうる) |
| presolve.rs:161 | `ENOMOTO_MIP_SUBMIP_FEASTOL` (前処理の実行不能の判定を MIP の許容誤差より厳しくしない) | 使わない | 使う | 違う (軽くするものではない。緩める向き) | ― (スコープで戻す) |

件数: 30 行 (うち既に同じ 3 行、サブ MIP の方が重い向き 2 行)。

## (B) 根のカットのループ

| ファイル:行 | 中身 | 本体 | サブ MIP | 既定の submip_highs で既に同じか | 外側の状態に触るか |
|---|---|---|---|---|---|
| separation.rs:2563 / 2567 | 根のカットのラウンドの上限 | 25 (`ENOMOTO_T_MIP_CUT_ROUNDS`) | 25 (`c`、`ENOMOTO_T_MIP_SUBMIP_HC_CUT_ROUNDS`)。`c` なしは 5 (`ENOMOTO_T_MIP_SUBMIP_CUT_ROUNDS`) | **既に同じ** | ― |
| separation.rs:5924 | 停滞の回数の上限 | 10 (`ENOMOTO_T_MIP_CUT_STALL`) | 10 (`c`)。`c` なしは 3 (`ENOMOTO_T_MIP_SUBMIP_CUT_STALL`) | **既に同じ** | ― |
| separation.rs:2573 / 2574 | 根のカットの時間の上限 | 0.1 × 元の時間の上限 (`frac_tl` = `tl_base`) | 0.5 × サブ MIP の時間の上限 (`ENOMOTO_T_MIP_SUBMIP_CUT_AGG_TIME_FRAC`)。`c` なしは 0.1 × サブ MIP の時間 | 形は違う (割合は大きいが基準が小さい) | ― |
| separation.rs:2725 / 2726 / 2763 | `CUT_CAP_FROM_LOOP` (時間の上限をループの始めから数える) と最低ラウンド 8 (`ENOMOTO_T_MIP_CUT_MIN_ROUNDS`) | 入 | 切 (求解の始め `cpu0` から数え、最低ラウンド 0。前処理・根の LP が長いとカットが 0 ラウンドになりうる) | 違う | ― |
| separation.rs:2009 | `cut_agg` (面の頂点の分離をしないなどの部分、既定 `f`) | `f` | `f` (`c`、部分は親と同じ値) | **既に同じ** | ― |
| separation.rs:4324-4328 | 集約カットの枠 (tableau・経路集約を質の上位 50 本先に採る) | 切 (`CUT_AGG=f` に `q` なし) | 切 (`q` は既定で切) | **既に同じ** | ― |
| separation.rs:2515 / 9783 | クリークのカット (`CLIQUE_CUTS` 既定 `sigmoid`: 根の始めに点数 f を決め、1 ラウンド最大 f × 100 本) | 入 | **0 本** (`clique_sig_init` を呼ばず `clique_auto` が None のまま、`clique_on` が偽) | 違う | **注** (`CLIQUE_SIG_FIRST`・`CLIQUE_AUTO_FIRST` は thread_local で、再スタートの後の外側の根が読む) |
| separation.rs:2433 / 2730 / 2336 / 2350 / 2355 / 2369 | カットの選び方の比べ (`CUTSEL_PROBE` 既定 `rate`) と、それで選ぶ POOL 一式・HiGHS の点数 (`CUTSEL_HSCORE` 既定 `au`、決まらないときは強制)・`root_cut_highs`・`pool_part` (`CUTSEL_PROBE_ALT` 既定 `NS`) | 入 | 全部切 (既定の効き目の選び方のまま) | 違う | **危** (`CUT_PROBE_CHOICE` は static の AtomicU8 (separation.rs:637)。サブ MIP が比べると外側の選択を書き換える) |
| separation.rs:2778 / 12258 | MPSEP (複数の点での分離、既定 `oqmgs`、主の根のループだけ。根の LP が 0.5 秒未満・行 5000 未満の門) | 入 | 切 (`mpsep_flags` が `submip` で None) | 違う | ― |
| separation.rs:9143-9146 | 面の頂点での分離 (`FACE_SEP` 既定 `int2`) | 入 (ただし `cut_agg` の `f` で列/行 ≤ 100 なら外す) | 切 (同じ `f` の判定の外では常に切) | 違う (列/行 ≤ 100 の問題では同じ) | ― |
| separation.rs:2882 | 1 ラウンドの上限を広げる (停滞したら 1000 本・2 倍、`CUT_WIDEN_DOUBLE` 1) | 入 | 切 | 違う | ― |
| separation.rs:3192 / 3194 | CUT_STRONG_AUTO (上限に当たっても伸びていれば第 2 段階へ進み HiGHS 流のカット管理を有効に) | 入 | 切 | 違う | ― |
| separation.rs:4645 | 選んだカットのクリーク拡張 (`CUT_CLIQUE_EXTEND` 1) | 入 | 切 | 違う | ― |
| separation.rs:10338 | 多品種フローの cut-set のカット (`SEPA_MCF` 既定 `auto`) | 入 | 切 | 違う | ― |
| separation.rs:2426 / 2818 | 固定費用ネットワーク型の判定 (`fc_network`、選び方の重み `fc_relax` に使う) | 入 | 偽のまま | 違う | ― |
| separation.rs:3067 / 3025 / 3042 | 1 回のカットの LP の上限: `CUTLPCAP` (`ac`)、`CUT_LP_WORK` (0.1)、`CUT_LP_CAP_ROBUST` (`p`) | 入 | 切 (上限がない) | 違う (**サブ MIP の方が重くなりうる向き**) | ― |
| separation.rs:4680 | 選んだカットをカットプールに残す | 入 | 残さない (木の中で戻せない) | 違う | ― |
| separation.rs:3976 | FACEEFF (今の頂点と面の頂点の分離の手間を分けて数え、面の分離を止める判定) | 入 | 切 (面の分離自体がない) | 違う | ― |
| separation.rs:9791 / 10300 / 10624 | 根の分離の並列 (経路集約・tableau 行の生成と仕上げ) | 入 (`threads > 1`) | 逐次 (`!submip`、そもそも 1 スレッド) | 違う (結果は同じ) | [スレッド] |
| solver.rs:19086-19087 | 裏のカットの写し (`BG_CUTS` 既定 1、根のヒューリスティクスと並べてカットを強める) | 入 (`threads > 1`) | 起こさない | 違う | **危** [スレッド] (`CUT_JOB`・裏の写しの合流) |

件数: 20 行 (うち既に同じ 4 行、サブ MIP の方が重くなりうる向き 1 行)。

## (C) 根の LP

| ファイル:行 | 中身 | 本体 | サブ MIP | 既定の submip_highs で既に同じか | 外側の状態に触るか |
|---|---|---|---|---|---|
| solver.rs:8016 (mod.rs:1231-1233) | 基底のない根の LP の同時実行 (二段解法と内点法 + クロスオーバー、`set_cold_race_threads`) | `threads` 本 (thread_budget なら −1) | 1 (二段解法だけ) | 違う (`submip_highs` に対応する文字なし) | **注** [スレッド] (thread_local。`prev_race` で戻すが、同時実行の写しは外側のスレッドの枠を食う) |
| mod.rs:1234 | G5SEQ (1 スレッドの大きい基底のない LP: 二段解法を上限で止めて内点法 + クロスオーバー) | 1 スレッドなら入 (既定 1) | 外側の設定をそのスレッドで引き継ぐ (外側が 1 スレッドなら同じスレッドのサブ MIP も入、外側が複数スレッドなら切。別スレッドのサブ MIP はそのスレッドの既定) | 場合による | **注** (thread_local `SEQ_IPM`) |
| solver.rs:17818-17829 / heuristics.rs:2634 | 根の LP の初めの基底 | 前処理の LP による固定の基底 (`ROOT_BASIS`、solver.rs:17837)。既定の `ROOTLPP` `x` では前処理の LP による固定を飛ばすので、多くは基底なし (同時実行) | 親の LP の列の基底 (`SUBMIP_BASIS`、`ENOMOTO_MIP_NO_SUBMIP_BASIS` で切) | 違う (**サブ MIP の方が軽い・速い向き**、HiGHS の `rootbasis` と同じ) | **注** (`SUBMIP_BASIS` は thread_local。heuristics.rs:2738 で消す) |
| solver.rs:18201 | ROOTLP_SCALE (行 1 万以上・係数の幅 1e4 以上なら行と列の尺度を調整した写しで解く) | 入 (種類 3・4) | 切 (種類 0) | 違う | ― |
| solver.rs:18228 | ROOTLP_SAFEBD (時間切れの根の LP の双対から下界) | 入 | 切 | 違う | **注** (`safebd_begin` は同時実行の写しの下界も拾う) |
| solver.rs:18268 | PRELCG の段 1b (1 スレッドの根の LP の反復の合間に前処理の LCG の続きを回す) | 入 (1 スレッド・前処理の LCG に成果があったとき) | 切 | 違う | **危** (前処理の LCG の状態) |
| solver.rs:9482 / 11739 | サブ MIP の LP の反復の上限 (`TIMEDEP` の `u`) | なし | なし (既定の `TIMEDEP=b` に `u` なし) | **既に同じ** | ― |
| solver.rs:10201 | DSE の重みの引き継ぎ (`SUBMIP_NO_DSE` で切) | 入 | 入 | **既に同じ** | **注** (`WARM_DSE_ON` は static。退避・復元あり) |
| solver.rs:19293-19294 | 根の被約費用の早めの記録と固定 (根のヒューリスティクスの前) | 入 | 切 (根の終わり solver.rs:20845 の 1 回だけ) | 違う | ― |
| solver.rs:20903-20904 / 35211 | ROOTLPP (`twx`): 根のカットの後の打ち切り値つき LP プロービング (`t` は手伝いのスレッドで並べる、`w` は LCG の受け口) | 入 | 切 | 違う | **危** [スレッド] (手伝いのスレッドと `RlppShared`) |
| solver.rs:20877 | 根の目的の probing (`root_obj_probe`、0-1 列のどちらの値でも打ち切り値より良い解がないかを確かめる) | 入 | 切 (`ENOMOTO_MIP_ROOT_OBJ_PROBE_SUBMIP` で入る) | 違う | ― |
| solver.rs:18554 / 18590 / 18599 / 18607 | 根の下界・根の LP の記録 (`record_root_bound`・`record_root_lp`・`HO4_ROOT_LP_SECS`・`phase_inc`) | 記録する | 記録しない | 違う (根の処理そのものではない) | **危** (static の AtomicU64・Mutex。`record_root_*` は `in_submip()` でも守る) |

件数: 12 行 (うち既に同じ 2 行、サブ MIP の方が軽い・速い向き 1 行)。

## 本体だけの補助スレッド (まとめ)

- PRECHAIN の FJ・Local-MIP (mod.rs:3791・3797・9180、根で solver.rs:17530 `attach_prechain`)
- PRELCG の並列の LCG (mod.rs:3868、`prelcg::par_abandon`)
- 前処理の早めの FJ2 + Local-MIP (mod.rs:9193)
- 並列のプロービング (rayon、mod.rs:13483・14062)
- 根の LP の同時実行 (solver.rs:8016、内点法の写し)
- 根の FJ のスレッド (solver.rs:17532)・`fj::root_begin` (solver.rs:18728)・LCG の専用スレッド (`lcgt`)
- 裏のカットの写し (solver.rs:19087)・ROOTRACE の写し (試作)
- ROOTLPP `t` の手伝い (solver.rs:35211)
- 根の分離の並列 (separation.rs:10300・10624)

## 試作 (既定は切) で、サブ MIP を除いているもの (参考、件数に入れない)

TPRE (mod.rs:3746・3750)、HYBRID `e` の副の流れ (mod.rs:3866)、SYMKEEP・PRELCG `F` (mod.rs:3887)、FACTOR (mod.rs:4633-4636)、DOMIMPL (mod.rs:4741)、LINPRE (mod.rs:4760)、FINCLEAN (mod.rs:4781)、SPARSIFY (mod.rs:9028)、CLQACT (mod.rs:9147)、PRBORD・PRB_RESUME (mod.rs:13160・13164)、PRBWORK (mod.rs:12611)、PROBREP (mod.rs:13087)、DUALEQ=early (mod.rs:8864)、HNFSUBST (mod.rs:4098)、PRESOLVE_DEPEQ (solver.rs:8617)、SEPALLOC (separation.rs:2391)、ROOTSTOP (separation.rs:2478・2927)、CUTSTALL_GAP (separation.rs:2476、static `CUTSTALL_BASE`)、GAP2_FLAT・FRACCUT・CUT_STALL_FRAC・CUT_STALL_HIGHS、CUT_PHASE2 (separation.rs:2680)、CUTLEN、CUT_ADAPT_*、CUTMARG、LASSOAGG `s`、ROBUST `s`、MUSHAGG、SMS `q`・`t`・LSCUT・SNFMODK のカット、OBJSTEPCUT、SEP_PARALLEL、LOCALCUT、ROOTLP_BOTH・RACEVTX・XO_INTFIRST・ROOTLP_PERTURB・ROOTLCGCORE・PDLRC・IPMRC・G5SEQ_CONT `q` (solver.rs:18176-18256)、ROOTLP_PRESOLVE・ROOTLP3 (種類 3・4 だけ)、FJLCG1T (solver.rs:18287)、SUBMIP_CUTS (heuristics.rs:2354、親のカットを渡す)。

## 根の処理を本体と同じにするとき、変えるべき所の候補

- 前処理のかけ直し (`PROBE_REPRESOLVE`、mod.rs:3105 `prr_active`): 既に `ENOMOTO_MIP_PROBE_REPRESOLVE_SUBMIP` の口がある。`PRR_APPLIED` などの thread_local をサブ MIP の間だけ退避・復元する形にすれば、`PRESOLVE_IN_SUBMIP` を見る残り (10347・10410・10525) も揃えられる。
- クリークのカット (separation.rs:2515): サブ MIP でも `clique_sig_init` を呼ぶ。ただし `CLIQUE_SIG_FIRST` (thread_local、再スタートの後の外側の根が読む) を書かない形 (サブ MIP では `restarts == 0` でも書かない) にする。
- `CUT_CAP_FROM_LOOP` と最低 8 ラウンド (separation.rs:2725): `!self.params.submip` を外すだけで閉じる (状態に触らない)。`c` の 25 ラウンド・停滞 10 と組で効く。
- MPSEP・FACE_SEP `int2`・1 ラウンドの上限を広げる・CUT_STRONG_AUTO・カットのクリーク拡張・SEPA_MCF・`fc_network` の判定 (B 節): どれもその求解の中だけで閉じるので、`!self.params.submip` を外す候補。
- 1 回のカットの LP の上限 (`CUTLPCAP`・`CUT_LP_WORK`・`CUT_LP_CAP_ROBUST`): 本体と同じにすると、サブ MIP はむしろ軽くなる向き。
- 前処理の後段の DUALEQ・HNFPRE・ROWCLEAN・ROWDOM・DEPDROP・`build_prestruct`・quick_probe (A 節): `params.submip` を直に見る段。状態に触らないので外す候補。ROWCLEAN は noswot でサブ MIP の道筋が変わって外した経緯がある (presize240 の 8 節)。
- 根の LP の ROOTLP_SCALE (`root_kind` 0 を足す)・早めの被約費用の固定・根の目的の probing (既存の `ROOT_OBJ_PROBE_SUBMIP` の口)。
- TRIM (`ENOMOTO_MIP_SUBMIP_HIGHS_TRIM` 既定 `r`): 再スタートの後の根のサブ MIP では `p`・`c` まで抜くので、揃えるならこの既定も見直す。

## 触ると危ない所

- PRECHAIN (mod.rs:3791・9180) と PRELCG (mod.rs:3868・9239・9297、solver.rs:18268): 外側の連鎖・LCG のスレッドと共有の状態を持つ。サブ MIP の前処理が連鎖を乗り換えさせた前例がある (analysis/restchain_20261111.md)。
- カットの選び方の比べ (`CUT_PROBE_CHOICE`、static の AtomicU8、separation.rs:637): サブ MIP が比べると外側の根・裏の写し・再スタートの根の選択を書き換える。揃えるならサブ MIP の中だけの値に分ける必要がある。
- `PRR_APPLIED`・`PRR_LOOP_OWNER`・`PROBREP_LAST`・`PREMARG_DOM`・`CLIQUE_SIG_FIRST`・`CLIQUE_AUTO_FIRST`・`SYM_CUT_GENS`・`SUBMIP_BASIS`・`SEQ_IPM`・`COLD_RACE_THREADS`: 同じスレッドの thread_local。主のスレッドで解くサブ MIP は外側の求解と同じスレッドなので、退避・復元なしに書くと外側の判定が変わる。
- 対称性の検出 (mod.rs:4743): 退避・復元の仕組み (`subb::SymScope`) が試作 `SUBB_SYM` の中だけ。
- スレッドを増やす所 (同時実行 solver.rs:8016、並列のプロービング mod.rs:3767・13482、裏のカット solver.rs:19087、ROOTLPP `t`、前処理の早めの FJ): 並列のサブ MIP (別スレッド) は外側のスレッドの枠の外で回るので、揃えるとスレッドが溢れる。
- 根の記録 (`record_root_bound`・`HO4_ROOT_LP_SECS`・`phase_inc`、solver.rs:18554-18607): static。サブ MIP の値で外側の根の秒・下界の記録を上書きする。
- 期限・時間の上限 (`PRESOLVE_DEADLINE`・カットの時間の基準 `frac_tl`): 揃えるときに本体の `tl_base` を持ち込むと、サブ MIP の時間の上限を越えて回る (`frac_tl` はサブ MIP では `time_limit` を使う、solver.rs:171)。
