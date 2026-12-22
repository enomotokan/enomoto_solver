# 当方の木の中の暫定解の見つけ方 (1T・既定、コードを読んだまとめ)

対象: `ENOMOTO_*` を何も付けない 1 スレッドの外側の求解 (`params.submip = false`、`pool = None`)。根の後の木のループ
(`src/mip/solver.rs` の 21091 行付近から 25090 行付近まで)。行番号は 2026-12-21 の作業木のもの。推測には「(推測)」と書く。
コードは変えていない。

## 0. 先に要点

- 既定の潜り方は `ENOMOTO_MIP_DFSBB=2` (HiGHS 型) で、0.1.7 までの SCIP 型 (`PLUNGE_QUOT` 0.25 など) は**外側の木では使われない**
  (solver.rs:10644-10647 の既定値 `"2"`、`dfsbb_on` 27048)。0.25 などの値が効くのはサブ MIP の中と `DFSBB=0` のときだけ。
- 取り出し: 前に下界最小を取ってから 10 回以上取り出していれば下界最小、そうでなければ 0.5×下界 + 0.5×推定値 の最小 (同じなら深い方)。
  暫定解の有無では変わらない。
- 潜り: 子の下界が打ち切り値以下ならいつも子へ潜り、葉・刈り込みで兄弟へ戻る。1 回の潜り (兄弟への戻りを含む) は 100 ノードまで。
- 木の中の大近傍探索 (ALNS-CP、近傍は rins・random・graph の 3 本) は、**暫定解があるときだけ**、待ち行列から取ったノードで
  50 ノードおき、手間 (ticks) の貯え (割合 0.02〜0.25 × 木の手間) が正のときに回る。暫定解がない間は木の中でサブ MIP は回らない。
- 安い発見法: 単純丸め + ZI round は毎ノード、ランダム丸めは取り出したノードで LNS を回さないとき、ダイビングは深さ % 10 が 3・7 のノード。
- そのほか 1T 既定で木の中に入るもの: LCGBANK (LCG の探索役を取り分で回す。解は `[tree (LCG)]`)、木の中の再スタート (`TREEEFF` の `r`)。

## 1. ノード選択と潜り

### 1.1 待ち行列の並び (src/mip/queue.rs)

| 項目 | 内容 | 根拠 |
|---|---|---|
| 並び 2 本 | `by_lb` (下界の昇順)、`by_est` (優先度の昇順、同じなら深い方 = キー `-depth`) | queue.rs:548-549, 623-624 |
| 優先度 | `0.5 * lower_bound + 0.5 * estimate` (`prio_only` は診断用 `BRANCH_REPLAY` だけ) | queue.rs:705-711 |
| 推定値 | 子の `estimate` = 親のノードの LP 値 + Σ_分数の整数列 min(pc_up×(1−f), pc_down×f) (両方の子に同じ値) | solver.rs:24812-24813, pseudocost.rs:767-769, 子への代入 24967-24990 (`mk`) |
| 子の下界 | 親の LP 値 (強分岐で子の LP を解いていればその値と大きい方) | solver.rs:24971-24974 |
| 取り出し (既定) | `pop_hgs(ENOMOTO_T_MIP_HGS_BB_EVERY=10)`: `hgs_since >= 10` なら下界最小 (`pop_best`) で数え直し。そうでなければ優先度最小を取り、それがたまたま下界最小 (≤ 最小の下界) なら 0 に戻し、違えば +1 | queue.rs:748-762, solver.rs:21934 |
| 取り出しの前 | 刈り込みの上限で待ち行列を刈る (`prune_queue`)、`QREPRUNE`・`proof_phase_check` (既定は何もしない) | solver.rs:21901-21908 |

- 「下界最小へ戻る頻度」= 待ち行列からの取り出し (= 潜りの始め) 10 回に 1 回以上。ノード数で数えるのではない。
  潜り 1 回が最大 100 ノードなので、最良下界のノードを取るのは最大でおよそ 1000 ノードに 1 回 (推測: 潜りが短く終われば頻度は上がる)。
- 暫定解の有無で変わるもの: 既定の道では無し。`bb_every` の 3 段 (`PROOF_BB_EVERY` 1 / `BB_EVERY_INC` 4 / `BB_EVERY` 10、
  solver.rs:21911-21917) は `DFSBB=0`・サブ MIP・`TREE1_POOL` の道だけで使われる (`pop(bb_every)` は 21943 行の `_` の枝)。
- 証明の段階 (`in_proof_phase`) は `ENOMOTO_MIP_PROOF_SWITCH` が無ければ入らない (solver.rs:26113-26115)。

### 1.2 潜る条件 (子を作った直後、solver.rs:25031-25082)

子を 2 つ作り、2 つ目 (`second_c`) は必ず待ち行列へ入れて `dive_stack` に (枠, 世代, 親の LU) を積む (solver.rs:25004-25017)。
1 つ目の子 (`first_c`) に潜るのは次の 3 つが全部成り立つとき:

1. `plunge_ok`: 打ち切り値 (刈り込みの上限) が有限なら `child.lower_bound <= glb + q × (cutoff − glb)`、glb = min(待ち行列の最小の下界, 親の LP 値)。
   既定では q = 1 (`nb_plunge_quot` が `dfsbb_on` で 1.0 を返す、solver.rs:26981-26985)。つまり子の下界が打ち切り値以下なら潜る
   (子の下界は親の LP 値なので、ほぼいつも潜る。強分岐で子の値が打ち切り値を超えたときだけ止まる)。打ち切り値がなければ常に真 (25048-25057)。
2. `plunge_depth <= ENOMOTO_T_MIP_PLUNGE_DEPTH_MAX (200)`。`plunge_depth` は分枝のたびに +1 し、**待ち行列から取り出したときだけ** 0 に戻る
   (兄弟へ戻っても戻らない。solver.rs:21828-21834 の条件は既定ではどれも偽: `TC` 既定 `bs` に `k` なし、`HGS_OPT` なし)。
3. `dfsbb_budget_ok`: `self.nodes - plunge_start < ENOMOTO_T_MIP_HGS_PLUNGE_NODES (100)` (solver.rs:27149-27153)。
   `plunge_start` は待ち行列から取り出したときの `self.nodes` (21880)。

成り立たなければ子も待ち行列へ入れる (25080)。実際には 3 (100 ノード) が 2 (200 分枝) より先に効く (推測: 分枝の数 ≤ 処理ノード数のため)。

### 1.3 兄弟へ戻る (backtrackPlunge、solver.rs:21769-21799)

潜りが終わった (葉・刈り込み・実行不能) とき、`dive_stack` の新しい方から、まだ待ち行列にあり下界が
`min(glb + s × (cutoff − glb), cutoff)` 以下の兄弟を取る。既定は s = 1 (`nb_sibling_quot`、27016-27020) なので打ち切り値未満なら戻る。
条件: `ENOMOTO_MIP_NO_SIBLING_BACKTRACK` なし、潜りのノード数 `nodes − plunge_start < 100` (`nb_plunge_nodes_cap` は `dfsbb_on` で
`u64::MAX`、27028-27031。`dfsbb_budget_ok` が 100 で止める。HiGHS 流のカット管理 `hcm_auto` が根で立っても同じ 100)。
戻った兄弟は根から境界を積み直し、親の基底・LU を置く (21819-21876)。

### 1.4 どちらの子から潜るか (solver.rs:24822-24867)

`f` = 分枝値の小数部、`cu = pc_up × (1 − f)`、`cd = pc_down × f`。**擬似費用の見積りの悪化が小さい側**へ潜る
(`cu < cd` なら上)。ほぼ等しい (相対 1e-12) なら `f >= 0.5` で上。`ENOMOTO_MIP_CHILD_HIGHS` (HiGHS の推論/費用の比)、
`ENOMOTO_MIP_GAP1` の `r` (根の LP 解寄り。既定 `uw` に `r` なし、pseudocost.rs:5-8) で替えられる。`race_div` は並列だけ。

### 1.5 サブ MIP の中 (参考)

`dfsbb_on` は `!params.submip` が条件 (27048-27050) なので、木の中の大近傍探索のサブ MIP は以前の SCIP 型:
`pop(bb_every)` (暫定解ありなら 4 回、なければ 10 回に 1 回下界最小、queue.rs:724-733)、`PLUNGE_QUOT`・`SIBLING_QUOT` 0.25、
潜りのノード数 min(ノード数/10, 1000)、深さ 200。さらにサブ MIP は暫定解があって推定値 ≥ 打ち切り値のノードが 12 回続くと止まる
(`ENOMOTO_T_MIP_SUBMIP_STALL`、21964-21975)。

## 2. 木の中で呼ばれる発見法

### 2.1 呼ぶ場所と順 (solver.rs:23645-24320、ノードの LP を初めて解いた直後 `resolves == 0` のときだけ)

`tree_heur_off()` (証明専用のプロファイル) でなければ、毎ノード次の順に評価する。`heur_ok = tree_heur_allowed()` は 1T では
証明の段階でない限り真 (26191-26197)。`plunge_depth == 0` は「待ち行列から取り出したノード (潜りの始め)」の意味。

| 順 | 発見法 (ログの名札) | 呼ぶ条件 | 手間の上限 | 根拠 |
|---|---|---|---|---|
| a | 単純丸め (`tree rounding`) | 毎ノード (潜りの途中も) | 無し (O(nnz)) | 23646-23647 |
| b | ZI round (`tree rounding`) | 毎ノード。`ZIROUND_ADAPT` で成功 2% 未満を止める (既定は止めない) | 無し | 23652-23662 |
| c | rounding / shifting / intshifting | 既定は根だけ (`SHIFT_HEURS=root`)。木では呼ばれない | — | 215-229, 23668-23675 |
| d | 木の大近傍探索 ALNS-CP (`tree ALNS-CP rins` / `random` / `graph`) | 暫定解あり・深さ > 0・`plunge_depth == 0`・前回から 50 ノード以上 (`LNS_FREQ`)・手間の貯え > 0 | 1 回 = max(2×貯え, 0.3 手間秒)。近傍 1 本ごとに 0.3 手間秒・500 ノード | 23783, 23832-23834, 2.2 節 |
| e | ランダム丸め (`tree randomized rounding`) | d を回さなかったノードで、深さ > 0・`plunge_depth == 0`・ヒューリスティクスの反復 (根の分を除く) < 全 LP 反復/20 + 10000 | 1 回 (試行 1 回、閾値 0.5 の決定的な丸め) | 23677, 23928-23931, heuristics.rs:517-531 |
| f | LCGBANK の LCG 探索役 (`tree` + 札 `(LCG)`) | 深さ > 0 (潜りの途中も)。取り分の勘定 (`lcgbank` 既定 `pieqo6R`) で貯えが前回の 1 回分以上あるとき | 1 回 = min(貯え, 残り秒の半分, 直前の木の窓の秒 (`LCGBANK_FIX` の `b`))。時計は手間 (`DET1T` の `k`) | 24103-24108, 29484-29760, hybrid.rs:185-245 |
| g | ダイビング (`tree diving`) | 深さ % 10 が 3 か 7 (潜りの途中も可)、ダイビングの累計反復 < quota | 1 回 = quota − 累計 (LP 反復)、後戻り 0 回 | 24165-24290 |
| h | 整数解のノード LP (`tree`) | LP 解が整数 | — | 23522-23538 (`try_lp_solution`) |

- ダイビングの quota = 0.05 × (成功 + 1)/(呼んだ回数 + 1) × ノードの LP 反復の累計 + 1000 (24166)。**成功すると配分が増え、
  失敗が続くと減る**。種類は呼んだ回数で順に回す (24246): 暫定解あり = Fractional・VectorLength・Coefficient・Pseudocost・Guided・Farkas・Conflict
  の 7 種、なし = Guided を除く 6 種 (24180-24184)。潜りを打ち切る目的値の上限 = lb + quot×(cutoff − lb)、quot = 暫定解(打ち切り値)ありで 0.8、
  なしで 0.1 (24249-24252)。木の中の後戻りは `ENOMOTO_T_MIP_NODE_DIVE_BACKTRACKS` (0) (heuristics.rs:652)。
- 1T 既定で**呼ばれない**もの: TREERENS (暫定解なしの木の RENS)、NOINC_HEUR の RENS・FP・ダイビング、ROBUST_TSTALL、SUBMIPBANK、GAPALLOC、
  T1PRIMAL、BLOCKLNS、NODEROLE、LSDIVE、OBJDIVE、FJSUB、OBJ_BISECT (どれも env_str で付けたときだけ)。
- 根で始めた FJ・Local-MIP のスレッドの受け渡し箱は、木のループの中では読まない (推測: 木のループ 21091-25090 に
  `poll_fj_thread`・`poll_lmip_thread` の呼び出しがない。21047 は木に入る前)。
- 暫定解が無い間に木の中で回る解探しは a・b・e・f・g・h だけで、**サブ MIP は回らない**。

### 2.2 木の大近傍探索の予算と 1 回の中身

1. 割合 `frac` (1T・暫定解あり、`ENOMOTO_MIP_ALNS` 既定 `1bi` の `b`): `alns_budget_frac` = `LNS_TIME_MIN` (0.02) +
   (`HEUR_ROLE_FRAC` (0.25) − 0.02) × r_lns/(r_lns + r_tree) (solver.rs:41500-41537)。r_tree = 測り始めからの Φ (主ギャップ × 未処理の重み Σ0.5^深さ)
   の減り ÷ 木の手間、r_lns = ALNS-CP の改善による Φ の減り ÷ 大近傍探索の手間 (直前に暫定解が変わってからの窓、仮の 1 回を足す)。
   **成功すれば割合が上がり、効かなければ 0.02 へ下がる**。`LNS_TIME_FRAC` (0.08) の式 (23681-23683) は 1T で暫定解があると上書きされる。
2. 貯え (`i`、23728-23742): ノードごとに `bank += frac × Δ手間` を積み (起点は木の始まり、`ALNS_TREE0` 既定 1)、avail = bank − 使った手間。
3. 1 回の上限 (`TICKS` 既定 `ntwumcflshk` の `n`、23830-23834): cap = max(2 × avail, `LNS_CALL_MIN` 0.3 × 1e9 手間)。
   `submip_time_max` を min(6 秒, 10×cap 秒) に絞る (壁時計は安全網)。
4. 中身 (`alns`、heuristics.rs:4343-4392): 手間の期限があるので 0.3 手間秒ずつに分け、UCB1 で近傍を選んでサブ MIP を解き、
   改善するか期限が尽きるまで次の近傍を試す。近傍 (alns_cp.rs:1-11, 81-96): 外す整数列の数 = ⌈d × 動ける整数列⌉、残りは暫定解に固定。
   d は近傍ごとに初め 0.5、解き切れば上げ、上限で止まれば下げる (CP-SAT の AdaptiveParameterValue)。`ALNS_ARMS` 既定 `0` で 3 本だけ
   (crossover・dins・mutation などは使わない、alns_cp.rs:73-75)。サブ MIP はノード上限 500 (alns_cp.rs:772)。
5. 使った手間・反復・秒を `lns_ticks`・`lns_iters`・`lns_secs` に足す (23903-23906)。`last_rins = nodes` (23792)。
6. 状態 (d・UCB の平均) はプロセスに 1 つの共有 (alns_cp.rs:231)。

### 2.3 LCGBANK (1T 既定で入る木の中の解探し)

- 条件: `hy_metrics_on()` (= `lcgbank('*')` かつ主のスレッド・外側の求解、solver.rs:30257-30259)、深さ > 0、`proof_only` でない、木が閉じていない
  (24103-24108)。`GAPALLOC`・`LCGTHREAD` (2 スレッド以上) が無いときの枝。
- 取り分 q = f × d × c × p0 (改善の止まった時間の割合・双対退化・実行不能で閉じた葉の割合・整数の割合) × w (LCG と木の当たりの比)、
  `e`・`o`・`R` などで成果 / 秒の比べと試し直しを入れる (hybrid.rs:185-233 の説明、solver.rs:29575-29700)。`ROOTLCG` 既定 `lo` で時計は求解の始めから。
- 出た解は `INCSRC_TAG` が `"LCG"` になり、ログは `[tree (LCG)]` (solver.rs:839-844, 12925-12927)。乱数は `self.rng` 由来 (13046)。

### 2.4 `MIP: new incumbent ... [手段]` の手段 (solver.rs:12923-12927)

書式は `[{other}{heur_label または "tree"}{ (INCSRC_TAG)}]`。`other` は他スレッドの解 (1T では付かない)。木の中で出うる名札:

| 名札 | 発見法 | 既定 1T で出るか |
|---|---|---|
| `tree` | 整数解のノード LP (`try_lp_solution`、23538) | 出る |
| `tree (LCG)` | LCGBANK の LCG 探索役 (heur_label 空 + 札 LCG) | 出る |
| `tree rounding` | 単純丸め・ZI round (・`SHIFT_HEURS` を木で使えば rounding/shifting も) | 出る |
| `tree randomized rounding` | ランダム丸め | 出る |
| `tree diving` | ノードのダイビング 7 種 (種類の区別はログに出ない) | 出る |
| `tree ALNS-CP rins` / `random` / `graph` | ALNS-CP の 3 近傍のサブ MIP (alns_cp.rs:190-194) | 出る (暫定解の後) |
| `tree ALNS-CP crossover` / `dins` / `mutation` / `bigm` / `packdp` / `xo` / `guide` / `rnd_cst` / `graph_cst` / `lcgnbr` | 同、試作の近傍 (`ALNS_ARMS`・`ALNS_XO`・`ALNS_CST`・`LCGNBR`) | 出ない |
| `tree RINS` / `tree local branching` / `tree proximity` / `tree mutation` / `tree crossover` / `tree DINS` | 以前の 6 腕の ALNS (`ENOMOTO_MIP_ALNS=0`、heuristics.rs:4407) | 出ない |
| `tree objective diving` / `tree line search diving` | `OBJDIVE`・`LSDIVE` | 出ない |
| `tree RENS (no incumbent)` | `TREERENS` (solver.rs:26011) | 出ない |
| `tree robust` / `tree robust local branching` / `tree robust proximity` | `ROBUST_TSTALL` | 出ない |
| `tree LP dive (NODEROLE)` | `NODEROLE` の `t` | 出ない |
| `tree pool crossover` / `tree pool mutation` | `SUBB_POOL` | 出ない |
| `BLOCKLNS`・`FJSUB`・`GAPALLOC ...`・`FJLCG polish` | 各試作 | 出ない |
| `RUINLM`・`LCGPRIMAL`・`LOCKFILL` (札) | `LCGPRIMAL` の `r`・`b`/`c`、`LOCKFILL` | 出ない |
| `other thread ...`・`feasibility jump (parallel)`・`Local-MIP` | 並列・根の裏のスレッド | 木の中の 1T では出ない (推測) |

注: `NOINC_HEUR` の RENS・FP は根と同じ関数で、名札は根の名前のまま出る (推測、未確認)。

### 2.5 暫定解が出たときに木で変わること

`try_incumbent` (solver.rs:12880-12930): 根の被約費用による大域の固定、待ち行列の刈り込み (`prune_queue`)、再スタートの確認の印。
潜りの打ち切りの式・ダイビングの上限 (0.8/0.1)・局所の被約費用固定 (`has_cutoff_value`、23604) が打ち切り値を使い始める。
木の中の再スタートは `ENOMOTO_MIP_TREEEFF` 既定 `rpshgf` の `r` で HiGHS 式の判定 (`force`) が入る (solver.rs:5423-5446, 21229-21270)。

## 3. 変えられる環境変数 (1T 既定の木に効くもの)

`tunable!` は数値 (プロセスで 1 回だけ読む、src/lib.rs:26-32)、`env_str!` は付けたら入、`env_def!` は既定値つきで `0`・`off` で切 (lib.rs:56-79)。

### 3.1 ノード選択・潜り

| 変数 | 既定 | 効き方 |
|---|---|---|
| `ENOMOTO_MIP_DFSBB` | `2` | 潜り方の型。`0`/`off` = SCIP 型 (下の PLUNGE_QUOT 等が効く)、`1` = 手間 W で打ち切り・常に下界最小、`3` = 2 の 100 ノードを手間 W に、`4` = 深さの目安 × C (10644-10647, 27055-27066) |
| `ENOMOTO_T_MIP_HGS_BB_EVERY` | 10 | 下界最小を取るまでの取り出しの回数 (21934) |
| `ENOMOTO_T_MIP_HGS_PLUNGE_NODES` | 100 | 1 回の潜り (兄弟込み) のノード数の上限 (27152) |
| `ENOMOTO_T_MIP_PLUNGE_DEPTH_MAX` | 200 | 取り出しから数えた分枝の数の上限 (25072) |
| `ENOMOTO_MIP_HGS_OPT` | なし | `p`: 潜りの打ち切りに `PLUNGE_QUOT` を使う、`q`: 兄弟に `SIBLING_QUOT`、`s`: 兄弟へ戻ったら `plunge_depth` を 0 に (10635, 26982, 27017, 21829) |
| `ENOMOTO_T_MIP_PLUNGE_QUOT` / `_SIBLING_QUOT` | 0.25 / 0.25 | 既定の外側の木では効かない (HGS_OPT の p/q か DFSBB=0 のとき)。サブ MIP では効く |
| `ENOMOTO_T_MIP_BB_EVERY` / `_BB_EVERY_INC` / `_PROOF_BB_EVERY` | 10 / 4 / 1 | DFSBB=0・サブ MIP の取り出し (21911-21917) |
| `ENOMOTO_T_MIP_PLUNGE_NODES_DIV` / `_MAX` | 10 / 1000 | DFSBB=0・サブ MIP の潜りのノード数 min(nodes/DIV, MAX) (27042-27044) |
| `ENOMOTO_T_MIP_DFSBB_BB_EVERY`・`_W`・`_MIN_ITERS`・`_C`・`_LMIN` | 1・5・1000・3・10 | DFSBB=1/3/4 のとき (21936-21939, 27068-27090) |
| `ENOMOTO_MIP_DFSPQ` (+`ENOMOTO_T_MIP_DFSPQ_*`) | なし | DFSBB=2 で潜りの打ち切りの割合を子の下界の位置で決める (26997-27009) |
| `ENOMOTO_MIP_NO_PLUNGE_ABORT` / `_NO_SIBLING_BACKTRACK` | なし | 潜りの打ち切り判定を外す / 兄弟へ戻らない (25044, 21771) |
| `ENOMOTO_MIP_CHILD_HIGHS` (`up` も可) | なし | 潜る子の選び方 (24829-24838) |
| `ENOMOTO_MIP_PROOF_SWITCH` (+`ENOMOTO_T_MIP_PROOF_*`) | なし | 証明の段階: 下界最小に切り替え、木の LNS・ダイビングを止める (26113-26180, 26193) |
| `ENOMOTO_MIP_NODESEL_BANDIT` | なし | 潜り方の腕を選ぶ。DFSBB=2 では値 1.0 が先に返るので潜りの割合には効かない (推測、26982-26987) |

### 3.2 木の中の発見法の頻度・手間

| 変数 | 既定 | 効き方 |
|---|---|---|
| `ENOMOTO_T_MIP_LNS_FREQ` | 50 | 木の大近傍探索の最小間隔 (ノード) (23752) |
| `ENOMOTO_T_MIP_LNS_TIME_MIN` | 0.02 | 割合の下限 (alns_budget_frac の下端) (41510) |
| `ENOMOTO_T_MIP_HEUR_ROLE_FRAC` | 0.25 | 割合の上限 (同、上端) (41511) |
| `ENOMOTO_T_MIP_LNS_TIME_FRAC` | 0.08 | 暫定解ありの 1T では使われない (上書き) |
| `ENOMOTO_T_MIP_LNS_CALL_MIN` | 0.3 | 1 回の下限と、近傍 1 本の手間の切れ (×1e9 手間) (23832, heuristics.rs:4356) |
| `ENOMOTO_MIP_ALNS` | `1bi` | `0`=以前の 6 腕、`1`=割合固定式 (LNS_TIME_*)、`1b`=割合を全体の経過に掛ける形、`w`=1 回 1 本 (alns_cp.rs:17-43) |
| `ENOMOTO_MIP_ALNS_ARMS` | `0` | 近傍を足す (`c` crossover・`d` dins・`m` mutation・`b` bigm・`p` packdp) |
| `ENOMOTO_MIP_ALNS_TREE0` | `1` | 貯えの起点を木の始まりに (`0` で求解の始め) (10291-10293) |
| `ENOMOTO_MIP_ONLY_RINS` / `ENOMOTO_MIP_NO_ALNS` | なし | 腕を RINS だけ / RINS→LB→Proximity の順回し (23815-23822) |
| `ENOMOTO_T_MIP_SUBMIP_TIME_FRAC` / `_TIME_MAX` | 0.07 / 6 | サブ MIP の壁時計の上限 (残り×割合、最大) (9603-9604, heuristics.rs:2124-2128) |
| `ENOMOTO_T_MIP_SUBMIP_STALL` | 12 | サブ MIP の停滞の打ち切り (21964) |
| `ENOMOTO_MIP_TICKS` | `ntwumcflshk` | `n` を外すと LNS の予算が壁時計の秒 (23725) |
| `ENOMOTO_MIP_NO_NODE_DIVE` | なし | ノードのダイビングを止める (24169) |
| `ENOMOTO_MIP_DIVE_OLD_KINDS` / `_NO_SCIP_DIVES` | なし | 種類を 2 種 / Farkas・Conflict 抜きに (24173-24178) |
| `ENOMOTO_MIP_DIVEQUOTA` (`s`/`e`) + `ENOMOTO_T_MIP_DIVEQUOTA_FRAC` (0.05) | なし | 種類ごとの配分 (24168-24245) |
| `ENOMOTO_MIP_DIVEBUDGET` / `ENOMOTO_MIP_DIVESEL` (`u`,`g`,`b`) | なし | SCIP 形の配分 / UCB で種類を選ぶ (5997-6031) |
| `ENOMOTO_T_MIP_NODE_DIVE_BACKTRACKS` | 0 | 木のダイビングの後戻り (heuristics.rs:652) |
| `ENOMOTO_MIP_LSDIVE` / `ENOMOTO_MIP_OBJDIVE` | なし | 深さ%10==6 の線探索ダイビング / 目的ダイビングを足す |
| `ENOMOTO_MIP_NO_ZIROUND` / `ENOMOTO_MIP_ZIROUND_ADAPT` | なし | ZI round を止める / 成功率で止める |
| `ENOMOTO_MIP_SHIFT_HEURS` | `root` | `1` で木でも毎ノード rounding、10 ノードおきに shifting・intshifting (`noinc`・`noint` も) |
| `ENOMOTO_T_MIP_RR_TRIES` | 1 | ランダム丸めの試行数 (2 回目から乱数の閾値) (heuristics.rs:525) |
| `ENOMOTO_MIP_NOINC_HEUR` (+`_BANDIT`・`_BUDGET`・`ENOMOTO_T_MIP_NOINC_TIME_FRAC` 0.3・`_DIVE_ITERS` 50000) | なし | 暫定解のない間、取り出したノードで RENS→FP→ダイビング (23940-24060) |
| `ENOMOTO_MIP_TREERENS` | なし | 暫定解のない間の木の RENS (5867-5869, 23766-23769) |
| `ENOMOTO_MIP_ROBUST_LNSFREQ` (+`ENOMOTO_T_MIP_ROBUST_LNSFREQ_*`) | なし | 停滞時に LNS を 10 ノードおき・割合下限 0.1 (23686-23692, 23753) |
| `ENOMOTO_MIP_HEUR1T` の `l` / `ENOMOTO_MIP_HEUR_ADAPT` / `ENOMOTO_MIP_HO1_LNSBANK` | なし | 1T の LNS 割合を 0.25 に / 寄せる / 貯めてから呼ぶ (23700-23721, 23746-23750) |
| `ENOMOTO_MIP_LCGBANK` / `_LCGBANK_FIX` | `pieqo6R` / `abc` | LCG 探索役の取り分 (`0` で切) |
| `ENOMOTO_MIP_TREEEFF` / `ENOMOTO_MIP_TREE_RESTART` | `rpshgf` / なし | 木の中の再スタート |

## 4. 種 (`ENOMOTO_T_MIP_SEED`、`MipParams::seed`) が木で効く所

- 種は `Model.solve(seed=...)` → なければ `ENOMOTO_T_MIP_SEED` → 0 (solver.rs:143-145, mod.rs:1208-1209)。
- `Solver::rng` の初期値 = 定数 ^ seed × 0xD1B5… (主・1T、solver.rs:9450-9458)。`rand()` は xorshift (heuristics.rs:175-182)。
- 木の中でこの乱数が効くもの:
  - ALNS-CP の近傍の作り方 (rins・random・graph の並べ替え・起点、alns_cp.rs:345-347, 377, 393, 440)。
  - サブ MIP は `submip_base(..., self.params.seed)` で同じ種を受け取る (heuristics.rs:2619)。サブ MIP の中の乱数もこの種で決まる。
  - LCGBANK の LCG 探索の種 (`self.rng ^ 定数`、solver.rs:13046, 13127)。
  - ランダム丸めは既定 (試行 1 回、閾値 0.5) では乱数を使わない。ダイビングにも乱数は見当たらない (推測、heuristics.rs:639-1160 に `rand()` なし)。
- ノード選択・分枝の向き・潜りの判定・LP (単体法の部分価格付けの種は固定、simplex.rs:1006) は種を使わない。
  したがって種は、(1) 前処理・根 (FJ・Local-MIP・根の発見法・`PRESOLVE_SEED`) で道筋を変えて木の形を変える、(2) 木の中では
  ALNS-CP・サブ MIP・LCG の結果を変える、の 2 つの経路で効く (推測: 1T の木の差の大半は (1) と、暫定解の後の ALNS-CP から来る)。
- `ENOMOTO_MIP_TREE_HEUR_ALL` は従のスレッドの種の扱いだけ (1T では関係なし)。
