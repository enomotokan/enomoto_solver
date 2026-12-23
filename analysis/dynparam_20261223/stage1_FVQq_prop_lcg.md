## 伝播・LCG・節の共有

範囲: 木の中の伝播 (domain.rs・ノードの伝播・カットプールの伝播)、衝突解析、衝突池・証明の溜め、LCG の探索役 (lcg.rs)・専用スレッド (lcgthread.rs)・1T の LCGBANK、スレッド間の節と証明の共有、LINLEARN、ticks.rs の LCG の手間の重み。前処理の伝播・PRELCG・prechain は除く (HNG2)。
行の番号は 2026-12-22 の作業木で数えた。「既定の道」は env_str! の試作が全部未設定、env_def! が既定の文字のときの道。

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| `ENOMOTO_T_DOMAIN_PROP_WORK_MULT` | src/mip/domain.rs:1269 | 20 (上限 = 20 × (行 + 列) + 100_000) | ノードの行の伝播 1 回で調べる非零の上限 (超えたらそこまでの締めで止める) | N (analysis/probefuse_20261207 は止まり方の記述だけ) | eff | ○ | 木・LCG・根の伝播すべてで同じ式 |
| `propagate_impl:100_000` | src/mip/domain.rs:1269 | 100_000 | 上の上限の下駄 (小さい問題でも最低これだけ回す) | N | eff | ○ | 上の行と一緒に扱う |
| `ENOMOTO_T_MIP_S3PROP_CONT_FRAC` (`cont_step_frac`) | src/mip/domain.rs:3158 (使い 1593・1616) | 0.3 | 連続列の境界の締めを採る最小の幅 (今の幅に対する割合) | H (HiGHS v1.12.0 の `HighsDomain::adjustedUb`・`adjustedLb` が同じ 0.3。2026-12-23 訂正、TABROWS の指摘。analysis/rootbound_20261126 で SCIP の boundstreps 0.05 との違いを記録) | th | ○ | 0 にすると murg・glass4 が悪く、supportcase33 が良い (kakapo は解・下界が同じでノードの速さが 0.50 倍に落ちただけ、2026-12-23 訂正、TABROWS の指摘、bigm_20261209 4 節) (analysis/bigm_20261209 の 4 節)。PRELCG も同じ関数を読む |
| `propose_upper:1e-3` (無限 → 有限の締め) | src/mip/domain.rs:1593・1616 | 1e-3 × (1 + \|v\|) | 幅が無限の連続列の境界を有限にするときの最小の締め | N | tol | × | |
| `reset_to_root:64` | src/mip/domain.rs:1110 | 64 | 根に戻る 64 回ごとに行の活動量を計算し直す (誤差のたまりを消す) | N | safe | × | |
| `HUGE_ACT`・`ACT_CANCEL_TOL`・`bound_tol`・`row_tol` | src/mip/domain.rs:3170・3183・2969・2993 | 1e15・1e-3 × FEASTOL・FEASTOL × min(1+\|v\|, 1e3)・FEASTOL × min(…, 1e6) | 伝播の大きい値の扱いと許容 | S (HUGE_ACT は SCIP の numerics/hugeval) / N | tol | × | |
| `ENOMOTO_T_MIP_FIXMORE_ROUNDS` | src/mip/domain.rs:1123 | 50 | 根で待ち行列を伝播し切る回数の上限 (GLOBALFIX の `b`、既定 `abc`) | N (analysis/globalfix_20261124 は FIXMORE の値の流用と記すだけ) | stall | ○ | 手間の上限で打ち切られたら続ける回数。当たる頻度は未確認 |
| `ENOMOTO_T_MIP_PROP_FIXPOINT_PASSES` | src/mip/solver.rs:37623 | 10 | ノードの伝播の各段 (行・衝突池・証明・カットプール・目的) を回し直す回数の上限 | N (analysis/cutpool_prop_20261028 は不動点化の記録、値の記録なし) | stall | ○ | |
| `ENOMOTO_T_MIP_CUTPOOL_PROP_TRIAL` | src/mip/solver.rs:37727 | 1000 | カットプールの伝播の効き目を測る呼び出しの区切り | M analysis/cutpool_prop_20261028.md | stall | ○ | 既に効き目で止める仕組み (一度止めたらその求解では戻らない。TC の `c`・`v`・`w` の戻す形は試作で既定外。既定の TC は `bs`) |
| `ENOMOTO_T_MIP_CUTPOOL_PROP_MIN_RATE` | src/mip/solver.rs:37812 | 0.01 | 効き目 (締めた境界 + 10 × 刈ったノード) / 呼び出し がこれ未満なら止める | M analysis/cutpool_prop_20261028.md | th | ○ | neos5 は木の始めは効かず後で効く (TC の記録、analysis/treeclose_20261114.md) |
| `propagate_cut_pool_incr:10` (刈りの重み) | src/mip/solver.rs:37809 付近 | 10 | 効き目で刈ったノードを締めた境界の何本分に数えるか | N | w | ○ | TC `v`・`w` (既定外) も同じ 10 |
| `ENOMOTO_T_MIP_CUTPOOL_PROP_PASSES` | src/mip/solver.rs:37823・38262 | 2 | カットプールの伝播の 1 回のパス数 | N | eff | ○ | |
| `ENOMOTO_T_MIP_CUTPOOL_PROP_CONT` | src/mip/solver.rs:37824・38263 | 0.1 | カットプールの伝播で連続列を採る最小の締め幅 (幅の割合) | M analysis/cutpool_prop_20261028.md | th | ○ | 行の伝播の 0.3 と別の値 |
| `ENOMOTO_T_MIP_CUTPOOL_PROP_REFRESH` | src/mip/solver.rs:37825 | 512 | カットの活動量を計算し直す間隔 | M analysis/cutpool_prop_20261028.md | safe | × | |
| `ENOMOTO_T_MIP_HO2_GOBJ_PASSES` | src/mip/solver.rs:25971 | 5 | 暫定解が良くなったときの大域の目的の行の伝播の回数 (OBJPROP_REDO の `g`、既定) | N | stall | ○ | 既定の道は `all` なので `HO2_GOBJ_MAX_COLS` (16) は効かない |
| `ENOMOTO_T_MIP_CONFLICT_WORK` | src/mip/domain.rs:2107 | 200_000 | 衝突解析 1 回で調べる理由の行の項の上限 | N | eff | ○ | 木と LCG の解析の両方 |
| `ENOMOTO_T_MIP_CONFLICT_LEVELS` | src/mip/domain.rs:3165 (使い 2769) | 5 | 決定の段を遡り、この段数以上で新しい衝突が出なければ止める | H (HiGHS と同じ打ち切り、domain.rs のコメント) | stall | ○ | analysis/p2inf_20261119 で bnatt400 の切り分けに使った |
| `analyze_multi_bumps:4×max_len+100` | src/mip/domain.rs:2586・2885 | 4 × max_len + 100 | 解析の途中の組の大きさの上限 (超えたら諦める) | N | eff | ○ | max_len は下の `conflict_max_len_of` |
| `rec_minimize:20×組+100` | src/mip/domain.rs:2513 | 20 × \|組\| + 100 | 再帰の自己包摂で調べる変更の数の上限 | N | eff | ○ | LCG の LCGCONT の既定 5 で使う |
| `analyze_conflict:10_000` | src/mip/domain.rs:2884 | 10_000 | 旧形の衝突解析の歩数の上限 | N | safe | × | |
| `ENOMOTO_MIP_CONFLICT_INT_TOL` `t`・`CONFLICT_CONT_TOL` `1` | src/mip/domain.rs:2976・2984 | 許容を余裕の 1/10 以下 | 説明が足りるかの判定の許容 | M analysis/wrongans_blend2_20261113.md | tol | × | |
| `ENOMOTO_T_MIP_CONFLICT_LEN_INT`・`_LEN_BASE` (`conflict_max_len_of`) | src/mip/solver.rs:35222 | 0.3 × 整数列 + 100 | 木の HiGHS 式の解析と LCG の探索役が学ぶ節の長さの上限。4T の専用スレッドが木に渡す節の上限も同じ | N (analysis/confdeep_20261122 で短くする試しだけ) | th | ○ | 渡す長さを群ごとの成果で選ぶ CLAUSELEN (analysis/clauselen_20261211) は試作で既定外。LCG では `learned.len() <= max_len` で木に渡すかを決める (lcg.rs:3432) |
| `ENOMOTO_T_MIP_CONFLICT_LEN`・`_MAXLEN` (`conflict_max_len`) | src/mip/solver.rs:35490 | min(0.1 × 列 + 10, 50) | 旧形の解析・証明からの衝突の長さの上限 (HiGHS 式で 0 本のときの後ろの道) | N (コメントに eil33-2 の例のみ) | th | ○ | |
| `ENOMOTO_T_MIP_CONFLICT_ROW_MAXLEN` | src/mip/solver.rs:38742・38748 | 50 | 旧形の衝突を行 (証明の溜め) にする長さの上限。長ければリテラルのまま | N (analysis/confcut_20261124 で言及) | th | ○ | |
| `ENOMOTO_T_MIP_CONFLICT_TIME_FRAC` | src/mip/solver.rs:35249 | 0.1 (+ 0.05e9 手間) | 解析の手間が求解の始めからの手間の 1 割を超えたら解析を休む | M analysis/mip_opt_eval_20261011.md (0.05 / 0.2 で +0.7% / +1.7%)、docs/backlog.md の PARAMFN | eff | ○ | 1T は手間の時計 (analysis/trgain_20261212)、4T は壁時計の秒。測った割合は 0.01〜2.4% (analysis/treeconf_20261203) |
| `ENOMOTO_T_MIP_LIT_EXPLAIN_BUDGET` | src/mip/solver.rs:35277 | 16 | 解析 1 回でカット・証明の理由を遡る数 round(σ × 16) | M analysis/p2inf_20261119 の 5.5 節 | eff | ○ | 既定 `LIT_EXPLAIN=sig`。σ は RAMP の今の σ で既に動的 |
| `ENOMOTO_T_MIP_PROOF_DENSITY` | src/mip/solver.rs:34241・34350 | 0.5 × 列 + 20 | 双対証明を密すぎとして側別に移す・捨てる長さ | N | th | ○ | |
| `ENOMOTO_T_MIP_PROOF_NUM_TOL` | src/mip/solver.rs:34232、src/mip/lcgthread.rs:1156 | 1e-9 | 証明の行の破れの余裕 (\|y\| × 許容) | M analysis/partree_race_20261021.md §9.6 | tol | × | |
| `ENOMOTO_T_MIP_LIT_CONFLICT_POOL` | src/mip/solver.rs:10232 | 5000 | 木の衝突池の本数 (埋まれば古い順に上書き)。LCG から取り込んだ節も同じ輪 | N (HiGHS の HighsConflictPool の形の簡略、値は HiGHS と別) | eff | ○ | analysis/treeclose2_20261117 で揺らして決め手でない。上書きで消えた LCG の節は analysis/lcgwaste_20261207 で数えた |
| `ENOMOTO_T_MIP_LIT_CONFLICT_AGE` | src/mip/conflict_pool.rs:354 (使い 1229・1481) | 1000 | 伝播で調べられて使われない回数がこれを超えた節を消す | N (HiGHS の conflict aging の形) | stall | ○ | LCG の探索役の溜め (`new_with`) も同じ値。analysis/exact_20261202 に記述 |
| `LitConflictPool:2×生きた文字+1024`・`4×生きた文字+1000` | src/mip/conflict_pool.rs:515・978 | 2 倍 + 1024・4 倍 + 1000 | 平たい写し・索引を作り直す大きさ | N | safe | × | |
| `ENOMOTO_T_MIP_PROOF_POOL`・`_PROOF_POOL_IMPORTED` | src/mip/solver.rs:34718 | 2000・500 | 双対証明の溜めの本数 (自前・取り込み) | M analysis/proofcost_20261123 (記述) | eff | ○ | 埋まれば使われた印のないものから捨てる (PROOFCOST `a` の clock) |
| `ENOMOTO_T_MIP_PROOF_POOL_PER_COL` | src/mip/solver.rs:34723・34736 | 4 (下限 200) | 証明の溜めの本数を max(200, 4 × 列) 以下にする | M analysis/proofcost_20261123 (`p` で 1T にも) | eff | ○ | 1T・4T とも (PROOFCOST `p` 既定) |
| `push_pool_row:10×非零+100_000` | src/mip/solver.rs:34714 | 10 × nnz + 100_000 | 証明の溜めの非零の合計の上限 | N | safe | × | |
| `ENOMOTO_T_MIP_TREE_SYNC_EVERY` | src/mip/solver.rs:21630 | 64 | 4T: 大域の境界・証明・衝突を取り込む間隔 (ノード数) | N (analysis/treeclose_20261114.md 9.75 節で診断として足し、analysis/share_20261117 で 8 を試した) | eff | ○ | 4T だけ |
| `ENOMOTO_T_MIP_TREE_LEARNED_MAX` | src/mip/solver.rs:5804 | 20000 | 4T: 共有の記録 (証明・節・カット) の輪の長さ。古いものから捨てる | N (analysis/knowstore_20261208 に記述) | eff | ? | 4T だけ。読まれる前に落ちる頻度は未確認 |
| `ENOMOTO_T_MIP_TREE_SHARE_PROOF_USES` | src/mip/solver.rs:34648 | 3 | 4T: 自前の証明がこの回数使われたら他のスレッドに渡す | N (analysis/tree_parallel_profile_20261013.md に記述) | th | ○ | 4T だけ |
| `take_used_unshared:1` (節を渡す使用回数) | src/mip/conflict_pool.rs:790、src/mip/solver.rs:38372 | 1 | 4T: 自前の衝突が 1 回使われたら渡す | N | th | ○ | 証明 (3 回) と揃っていない。長さの上限 `TREE_SHARE_LITS_LEN`・`_PROOF_LEN` は既定で無制限 |
| `Engine:restart_unit` (Luby) | src/mip/lcg.rs:1287・1288・3590 | 100 衝突 × Luby 列 | LCG の再スタートの間隔 | C (Exact・MiniSat の既定、lcg.rs 冒頭) | stall | ○ | 4T の区切りは再スタート 1 回か木の手間の早い方。PRELCG の回は `set_restart_unit` で変える (HNG2) |
| `Engine:0.95` (VSIDS の減衰) | src/mip/lcg.rs:3353 | 0.95 | LCG の決定の活動度の増分を毎回 1/0.95 倍 | C (MiniSat・Exact、lcg.rs 冒頭) | w | ○ | |
| `POOL_CAP` | src/mip/lcg.rs:51・1274・1310・1311・1323 | 10_000 | LCG の学んだ節の溜め・印付き・写しの溜め、LinPool の本数 | N (analysis/lcg_20261202 の 437・1516 行で働きを確かめただけ) | eff | ○ | 埋まると LBD の大きい半分を捨てる (Glucose 型、conflict_pool.rs:581)。成果で消す LCGX `c` は試作で既定外 |
| `solve_under:64`・`255` (期限を見る間隔) | src/mip/lcg.rs:2956・2958 | 64・256 歩 | LCG の中で壁時計の期限を見る間隔 | N | safe | × | |
| LCGTHREAD の役の入れ替え (`e`) | src/mip/lcgthread.rs:703・1756 | 待ち = 木に移った時刻 (経過が 2 倍で戻る)、効率 = 成果 / 秒 | 4T: LCG と木の役を効率の比べで入れ替え、木の役は暫定解の変化か待ちの倍で LCG に戻す | M analysis/lcgthread_20261206・analysis/lcgharm_20261210 | stall | ○ | 既に動的 (効率の比べ)。待ちの倍は暗黙の 2。成果の物差し `g`・`u` は既定外 |
| LCGTHREAD の区切りの長さ (`LCGTCLK` `a`) | src/mip/lcgthread.rs:127 | 前の区切りの間の木の手間の進み | 4T: 専用スレッドの 1 区切りの長さ | M analysis/lcgtclk_20261214 | eff | ○ | 既に動的 (決め打ちの値なし)。参考に載せる |
| 開いたノードの重み Σ 0.5^深さ | src/mip/lcgthread.rs:600 付近 (`account`) | 0.5 | 4T: 木と LCG の成果の物差し (重みの減り) | M analysis/lcggain_20261208 | w | ? | 物差しの定義で、動かす対象ではないと思う |
| `Handle:500µs` (待ちの間隔) | src/mip/lcgthread.rs:1227・1258・1585 | 500 µs | 4T: 専用スレッドが役を待つときの眠りの最小 | N | eff | × | 成果に関わらない待ちの刻み |
| `TCLK_N` | src/mip/lcgthread.rs:135 | 32 | 木の手間を書く欄の数 | N | safe | × | |
| `ENOMOTO_MIP_LCGBANK` `pieqo6R` (取り分) | src/mip/hybrid.rs:185・235 | q = f · d · c · p0、事前 1/2、待ち 1 区切りから倍々 (`R`) | 1T: 木の合間に LCG を回す取り分と測り直し | M analysis/lcgbank1t_20261210・analysis/lcg_20261202 24・25・38 節 | eff | ○ | 既に動的 (成果の付け方で配る、成功の記録)。hybrid.rs は目安では HNG2 だが LCG なので参照で載せる |
| `lcg_use_share` (+1・+2) | src/mip/hybrid.rs:181 | (使われた + 1) / (入れた + 2) | 締めだけの窓の重みの減りを LCG に付ける割合 | M analysis/lcgharm_20261210 の案 1 | w | ? | 事前の値。LCGBANK・LCGTHREAD `p` (既定外) が使う |
| LINLEARN `1cdrg` の溜めと門 | src/mip/linlearn.rs:41・724 | 溜め = POOL_CAP、門は成果の比 | LCG が学ぶ線形の制約を入れるか・解析を間引くか | M analysis/linlearn_20261207 22 節 | eff | ○ | 既に動的 (成果 / 手間の比べ、閾値なし) |
| `strengthen:2^26`・`DL_CHUNK` | src/mip/linlearn.rs:171 | 2^26・2^22 手間 | c-MIR の倍率の目安・期限を見る間隔 | N | tol | × | |
| `lx_weights` (LCG の手間の重み 15 個) | src/ticks.rs:175・183〜185・190 | 例: 索引 2.843・説明 0.809・溜め 1018・見張り 121・tight 4.988・lin 9.252・walk 13.364・LUB 1.994 | LCG の間の仕事を手間の時計に足す重み | M analysis/det1t_20261208 (`fit3.py`)・analysis/worse_primal_20261211 7 節・analysis/sat40lcg_20261212 3 節 | eff | ? | 手間の物差しそのもの。動かすと 1T の決定性と手間 / 秒の当てはめが崩れるので対象外が妥当と思う |
| `ENOMOTO_T_MIP_SYM_OF_ORBIT_MEM_MB`・`_SCHREIER_ORBIT`・`_SCHREIER_MEMO`・`_SCHREIER_GENS` | src/mip/solver.rs:5852・5855・33808・33816 | 256 MB・256・20000・64 | 木の orbital fixing の控えの記憶と生成元の上限 | M analysis/slow_coll_20261219/neos-826650.md (記憶の枠) / N | safe | × | |

除いたもの (既定で切・診断): PROPB・PROPROW・PROPAGG (`env_str!`、`CUTSEL_MAXPAR`・`PATH_STARTS` も)、BIGMPROP (`BIGMPROP_FRAC`・`_RATIO`)、LIFTEXPL、SYMDYN・SYMREFL (`SYMDYN_*`・`SYMREFL_*`)、`ORBITOPE_REASON_*`、CLAUSELEN、CLSIMP、LCGZERO・LCGLPARM・LCGPRIMAL・LCGCLQ・LCGNBR・LCGPASS・LCGX、LBBOARD、KNOWSCOPE の数え、LCGWASTE (診断)、CUTCONF (`CUTCONF_TIME_FRAC`)、`PE_SIG_BUDGET`、TC の `f`・`c`・`v`・`w` (`TC_*`)、`TREE_SHARE_LEN_FRAC`・`_PROOF_LEN`・`_LITS_LEN` (既定 0・無制限)、`OBJPROP_REDO` の `p` (`ROOT_OBJ_PROBE_*`)、`LCG2_FRAC`、PRELCG の探り (`PRBSIMPLE`・`PRBENUM`、HNG2)。衝突の点数の増し (`CONFBUMP`、1.02) は分枝の分担に回す。

有望な 5 個 (対象 ○ のうち):

- `ENOMOTO_T_MIP_CONFLICT_TIME_FRAC` (0.1): 既に PARAMFN の一覧にあり、半分・2 倍で SGM が動いた記録がある (analysis/mip_opt_eval_20261011.md)。成果 (学んだ衝突が刈り・締めに使われた回数) は衝突池の `uses` で数えられ、手間は 1T で手間の時計に入っているので「解析の手間あたりの成果」と「木の 1 ノードの手間あたりの進み」を比べる形 (LCGBANK と同じ) にしやすい。測った割合が 0.01〜2.4% と問題ごとに大きく違う。
- `ENOMOTO_T_MIP_LIT_CONFLICT_POOL` (5000)・`_LIT_CONFLICT_AGE` (1000): 木の衝突池は古い順の上書きと年齢だけで、使われた回数・LBD の情報を持っているのに使っていない。LCG の溜めと同じ順位 ((使われた + 1) / LBD) で半分を捨てる形にすれば本数の決め打ちが要らなくなる見込み。成果 (使われた数) はすぐ出て、節ごとに帰属できる。LCG の節が上書きで消える損は analysis/lcgwaste_20261207 で数えてある。
- `conflict_max_len_of` (0.3 × 整数列 + 100): 学ぶ長さと渡す長さの両方を決め、LCG と木の両方に効く。長さの群ごとの成果 / 手間で選ぶ CLAUSELEN の仕組みが既にあり、成功の記録もあるので、それを学ぶ側の上限にも広げる道がある。
- `ENOMOTO_T_MIP_CUTPOOL_PROP_TRIAL` (1000)・`_MIN_RATE` (0.01): 既に効き目で止める形だが、一度止めたら戻らず、木の始めは効かず後で効く問題 (neos5) を取りこぼす (TC の記録)。効き目 (締め・刈り) と手間 (`cpp.work`) が既に数えてあり、試し直しの間隔を効率で伸び縮みさせる形にしやすい。
- `ENOMOTO_T_MIP_S3PROP_CONT_FRAC` (0.3): 0 にすると良くなる問題 (supportcase33 (kakapo は解・下界が同じでノードの速さが 0.50 倍に落ちただけ。2026-12-23 訂正、TABROWS の指摘、bigm_20261209 4 節。原典で下界がはっきり良くなったのは supportcase33 の −∞ → −425 だけ)) と悪くなる問題 (murg・glass4) があり (analysis/bigm_20261209 の 4 節)、問題ごとに良い値が違う見込みが高い。締めた本数と伝播の手間は数えられるが、成果 (LP の下界・ノード数) は遅れて出るので帰属は難しく、段 2 の (b) で確かめが要る。
