# CP-SAT は前処理・プロービング・inprocessing の中で SAT の探索をどう使うか (読むだけの調べ、2026-12-07)

受け持ち: session_01HrNYnFd1iwz3Vd6h7No3wd (HEAD5 経由の利用者の依頼)。コードは変えていない。外へは何も送っていない (公開の GitHub から読んだだけ)。
読んだ版: google/or-tools の先端 8dc64bb (2026-12-04)、`ortools/sat` だけを sparse clone (scratchpad、コミットしない)。行番号はこの版。
- 【確】は読んで確かめた事実、【推】は推測。値の要所 (5.0 の直書き・既定値・対称性の伝播の条件・inprocessing の割合) は 2 度目に読んで確かめた。

## 1. 前処理のどの段で SAT の探索・プロービングを回すか

- 【確】前処理の本体 `CpModelPresolver::Presolve()` は最大 `max_presolve_iterations`=3 回 (cp_model_presolve.cc:8517、変化がなければ抜ける 8740)。1 回の順:
  `PresolveToFixPoint` → 展開 → 重複の列・行の検出 → 対称性 (`DetectAndExploitSymmetriesInPresolve`) → `PresolvePureSatPart()` (`cp_model_use_sat_presolve`=true)
  → `cp_model_probing_level`>0 (既定 2) なら `Probe()` と `PresolveToFixPoint()`、0 なら `TransformIntoMaxCliques()` だけ (8569-8634)
  → `FindBigAtMostOneAndLinearOverlap`・`ProcessSetPPC` など (8653-8702)。
- 【確】`Probe()` (798): 今のモデルを別の `Model` に読み込み (`LoadModelForProbing`、presolve_context.cc:3109)、
  `Prober::ProbeBooleanVariables(probing_deterministic_time_limit=5.0)` (1006、proto:491)。
  - 各 0-1 を b=1・b=0 の決定に置いて伝播 (`EnqueueDecisionAndBackjumpOnConflict`、probing.cc:275-290)。衝突は解析して戻る (深さ 1 の矛盾から単位節) が、深い CDCL の探索はしない。
  - 打ち切りは決定的時間 (dtime) の予算で、変数 1 つごとに確かめる (probing.cc:543-557)。
- 【確】前処理の中で本物の CDCL の探索を回すのは `LookForTrivialSatSolution` (probing.cc:1044) だけ。
  - `max_number_of_conflicts=1` の求解を、決定の規則を乱数で変えて最大 1000 回 (1067-1110)。予算 5.0 dtime は**コードに直書き** (cp_model_presolve.cc:1513・1864)。
  - **純 SAT のモデルのときだけ** (`PresolvePureSatPart` の条件、1505-1507: 無視した変数・制約がない)。MIP 型のモデルでは回らない。
  - 同じく純 SAT のときだけ `Inprocessing::PresolveLoop` (1536、予算 `presolve_probing_deterministic_time_limit`=60、proto:492) と
    `ProbeAndFindEquivalentLiteral` (1543)。PresolveLoop の中: congruence closure・`DetectEquivalencesAndStamp`・stamping・包含・(既定 false の SAT sweeping)・BCE・BVE・
    `FailedLiteralProbing::DoOneRound` (sat_inprocessing.cc:88-194) を固定点か予算まで。
  - 純 SAT でないモデルは、旧来の `SatPresolver` (BVE など) を 1 回だけ (1630-1634)。
- 【確】探索中の inprocessing (`InprocessingRound`、sat_inprocessing.cc:227) は再スタートで呼ばれる (integer_search.cc:2104)。
  - 時間の割合: 「inprocessing の累計 > `inprocessing_dtime_ratio`=0.2 × 最初の再スタートからの経過」なら飛ばす (248-255)。決め打ちの割合 2 割。
  - プロービングの予算は min(`inprocessing_probing_dtime`=3.0, 経過 dtime / 10)、2 値節を取り出す (264-274)。節の短縮 (vivify) は `inprocessing_minimization_dtime`=3.0。
- 【確】読み込みの時にもう一度: `cp_model_probing_level`>1 なら `ProbeBooleanVariables(5.0)` (直書き) と推移簡約 (cp_model_solver_helpers.cc:1431-1446)。
- まとめ: 打ち切りはどれも**決定的時間の予算** (再現できる) だが、**値は決め打ち** (5.0・60・3.0・割合 0.2・1000 回)。成果を見て延ばす・止める規則はない。

## 2. 学んだ節・失敗リテラル・同値をどう前処理へ返すか

- 【確】`Probe()` の返し方:
  - 固定: 局所の trail の値を `context_->SetLiteralToTrue` (1040-1051)。
  - 同値: 局所の含意グラフの強連結成分 (`DetectEquivalences`、clause.cc:2240) の代表を `StoreBooleanEqualityRelation` で返す (1078-1094)。
    affine relation (x=y は係数 1、x=¬y は係数 −1・定数 1) として登録 (presolve_context.cc:1617・1620) し、代入で消す。
  - プロービングで分かった 2 値の含意は局所のグラフに足すだけで、**モデルへは書き戻さない** (probing.cc:395。813-815 に「推移簡約と新しい 2 値節の利用は TODO」)。
  - 間接に効く道: `merge_at_most_one_work_limit`=1e8 のとき、モデルの at_most_one と 2 項の bool_and を外し、局所のグラフの `MergeAtMostOnes` で併合して入れ直す (1116-1203)。
    A∪B がクリークのときだけ併合 (clause.h:719-733)。プロービングで足した含意もクリークの併合の材料になる。
  - 2 変数の線形の上界 (`RootLevelLinear2Bounds`) を `known_linear2` へ (1009-1030)。
- 【確】純 SAT の部分: `ExtractClauses` は 2 値節 (学んだものも) と消せない節だけを取り出す (sat_solver.h:411-435)。長い学習節は戻さない。
  同値は変数を消して、後処理用の節として mapping model へ (1794)。残りの節は bool_or・bool_and に、amo はグラフから at_most_one に戻す (1582-1609)。
- 【推】MIP 型のモデルでは、CDCL 由来の学習はほぼ返らない。返るのは `Probe()` の固定・同値・クリークの併合・整数の定義域。

## 3. 整数のプロービング

- 【確】前処理に「整数そのものを決定に置く」プロービングはない。0-1 の b を両側で伝播し、整数の境界の両側の最小を根の境界に、
  両側の定義域の和から外れる区間を穴として削る (probing.cc:453-492)。`Probe()` が `IntersectDomainWith` で前処理に返す (1062-1075)。
- 【確】整数の境界を決定に置くのは `ContinuousProber::ProbeIntegerVariables` (continuous_prober.cc:229) と、仮定つきの短い探索で境界を削る `ShaveLiteral` (565)。
  どちらも探索の働き手 (probing・shaving) の機能 (`use_probing_search`、既定 false) で、前処理ではない。

## 4. 対称性と前処理・プロービングの順、軌道で推論を広げるか

- 【確】検出: `FindCpModelSymmetries` (cp_model_symmetries.cc:870)、グラフの自己同型、予算 `symmetry_detection_deterministic_time_limit`=3.0 (:902)。
  `symmetry_level`<3 なら大きいモデル (変数と制約が 1e6 超、グラフが 1e6 超) で打ち切る (:877-891)。
  - 前処理の各回で検出し直す (最大 3 回)。前処理の後に `DetectPresolvedModelSymmetry` (cp_model_solver.cc:3517、`symmetry_level`>1) で生成元を探索に渡す。
- 【確】順: 対称性はプロービングより前 (cp_model_presolve.cc:8600-8630)。
- 【確】前処理での使い方 (`DetectAndExploitSymmetriesInPresolve`、:1181):
  - `OrbitAndPropagation` (:1058): 最大の軌道の 1 変数を真にして伝播し、同じ軌道で偽になった変数を固定。「代表が偽なら軌道の残りも偽」の bool_and を足す。
  - at_most_one / exactly_one と軌道の交わりで、軌道ごとに 1 つを残して偽に固定 (:1270-1343)。
  - orbitope の取り出し (`BasicOrbitopeExtraction`、symmetry_util.cc:33) と、行と AMO から同値・固定・階段の固定 (:1534-1770)。
  - 辞書式の順序の制約は `symmetry_level`>=4 のときだけ (「害の方が大きい」とコメント、:1776)。
  - **プロービングの結論を軌道全体に写す処理はない** (:1070-1075 の TODO「軌道ごとに 1 変数だけ probe して結論を複製できる」)。
- 【確】探索中: `SymmetryPropagator` (symmetry.cc:73、Devriendt らの形) で、置換で写した含意を伝播する。読み込みの条件は
  `symmetry_level`>1 かつ core でない かつ全解の列挙でない かつ **`linearization_level`==0** (cp_model_solver_helpers.cc:1224-1227)。
  **LP を持つ働き手 (既定の 1 スレッドを含む) では動かない**。LP 側は `max_lp_sym` で軌道を LP の上で 1 変数に畳む (cp_model_search.cc:540・962)。

## 5. LP 緩和との関係

- 【確】`LinearProgrammingConstraint::Propagate` (linear_programming_constraint.cc:2903): 増分の単体法。根の反復上限 `root_lp_iterations`=2000、根のカットは `max_cut_rounds_at_level_zero`=1。
- 【確】`use_exact_lp_reason`=true (既定) では、双対値で行を組み合わせ、目的の上界 (今の最良解からの打ち切り値) と合わせた整数の線形制約を作って伝播する
  (`PropagateExactLpReason` :3720 → `PropagateLpConstraint` :3672)。目的の下界の引き上げと被約費用の固定が同じ 1 本の行の伝播で起き、その行が衝突の理由になる。
  双対非有界は双対の ray で衝突を説明。根の LP の下界は共有の答えの管理へ (:1629-1635)。
- 【確】`linearization_level`: 0 は LP なし、1 (既定) は線形制約と完全な符号化、2 は 0-1 の制約も。
- 【確】LP の解の使い道: LP の値のまわりで値を選ぶ (`SplitAroundLpValue`、integer_search.cc:132)、被約費用の平均で分岐 (reduced_costs の働き手)、
  pseudo_costs、RINS/RENS、feasibility pump。
- 【確】前処理では LP を使わない (cp_model_presolve.cc に LP・単体法の呼び出しがない。プロービングも制約の伝播だけ)。

## 6. 並列の働き手と共有

- 【確】`num_workers`=0 は物理コア数。full の働き手の候補順 (cp_model_search.cc:958-983): default_lp → fixed → core → no_lp → max_lp (対称性があれば max_lp_sym)
  → quick_restart_no_lp → reduced_costs → shaving_no_lp → pseudo_costs → lb_tree_search → probing_no_lp → objective_lb_search → …。
  数は目的ありで 1→1、≤4→n−1、≤8→n−2、≤16→n−(n/4+1)、それ以上 n/2+4 (:1131-1150)。shared_tree は目的ありで (n−24)/2、4 未満なら使わない (:1095-1113)。
  残りで ls・ls_lin (feasibility jump 系)・first-solution・LNS 群 (cp_model_solver.cc:2184-2600)。役の数は**スレッド数の決め打ちの表**で、成果では配らない。
- 【確】共有:
  - 2 値節は学ぶたびにすぐ共有 (cp_model_solver_helpers.cc:929-945)。
  - glue 節 (`share_glue_clauses`=true): 長さ 3〜32、LBD がしきい値 (2〜5 で可変) 以下、`share_glue_clauses_dtime`=3.0 ごとに 4KiB の束。束が半分以下ならしきい値を上げ、溢れたら下げる (synchronization.cc:1366-1372)。
  - レベル 0 の境界 (`share_level_zero_bounds`=true)、`share_linear2_bounds` は既定 false。
- 【確】前処理は 1 スレッド (cp_model_presolve.cc:795 に並列化の TODO)。前処理と並べて解く働き手は既定では立てない
  (`cp_model_direct_solve`=true のときだけ、前処理なしで解く 1 本を並べる)。feasibility jump も前処理の後。
- 【推】full の働き手は時間のおよそ 2 割を inprocessing に使う (割合 0.2 の決め打ち)。LNS では inprocessing は切 (cp_model_search.cc:631)。

## 7. こちらの融合 (PRELCG・PRECHAIN L・LCGTHREAD) への見立て

### 7.1 取り入れられそうな工夫

1. **同値の検出をグラフの強連結成分で**: CP-SAT はプロービングで足した 2 値の含意を局所のグラフに入れ、強連結成分で x=y・x=¬y をまとめて出す。
   PRELCG の 1.3 節は「組の対 (a,b) と (¬a,¬b)」で 1 組ずつ見ている。長さ 2 の節・プロービングの含意・クリークの行の含意を 1 つのグラフに入れて
   強連結成分を取れば、間接の同値 (x→y→z→x) も拾える。推移簡約も同じグラフで安い。
2. **クリークの併合の材料にプロービングの含意を使う**: `MergeAtMostOnes` (A∪B がクリークのときだけ併合) と同じく、LCG が学んだ長さ 2 の節を
   `conflict_edges` に足した後、既存のクリークの行を広げる。こちらはすでに conflict_edges に入れているので、「行の拡張」に効いているかを数える価値がある。
3. **両側の定義域の和で穴を削る**: b=0・b=1 の両側で伝播した整数の範囲の和の外を削る (下界・上界だけでなく中の穴)。PRELCG の「両側に共通の境界」の一般化。
   ただし MIP の列の定義域は区間なので、効くのは端だけ (穴は表せない)。
4. **1 衝突ずつの乱数の再スタートで「すぐ見つかる解」を探す** (`LookForTrivialSatSolution`): 制約のきつい純 0-1 の問題で、FJ が見つけられないときの
   安い解探し。PRELCG の解探しの手の初期の形として、衝突 1 回で再スタートし決定の規則を変える軽い手を足す案。CP-SAT は純 SAT だけだが、こちらは連続列を葉の LP に任せられる。
5. **LP の双対値で 1 本の行を作って伝播し、その行を理由にする** (`PropagateExactLpReason`): 目的の下界・被約費用の固定・衝突の説明を 1 本の行で兼ねる。
   backlog の (B)「LCG が LP を伝播器として持つ」と、lpprobe の Farkas・双対の証明を節にする段 (3) の作り方そのもの。節ではなく線形の行として持つと、
   LCG の伝播器にそのまま載る (LCG はもう行を伝播できる)。
6. **共有する節の長さの上限を、束の溢れで動かす** (glue 節の LBD のしきい値を束の埋まり具合で上げ下げ): 決め打ちの値を置かずに渡す量を調整する形。
   LCGTHREAD・LCGSHARE で木と LCG の間で渡す節の量の規則に使える。
7. **2 値節は学んだらすぐ共有、長い節は束で**: 渡す時機を節の長さで分ける。

### 7.2 こちらにあって CP-SAT にない所 (論文にする場合の新しさの見立て、推測)

1. **前処理の中で、MIP 型の問題に CDCL/LCG の探索を回し、前処理と教え合う**: CP-SAT の前処理の CDCL は純 SAT のモデルだけ
   (`LookForTrivialSatSolution`・PresolveLoop)。MIP 型では深さ 1 のプロービングと伝播だけで、学んだ長い節も返さない。
   PRELCG は、一般の MIP (連続列・一般整数あり) で前処理の回の区切りごとに LCG を回し、固定・同値・クリークを前処理に返し、前処理の縮約を LCG に返す。ここが一番の新しさ。
2. **打ち切り値つきの LCG で前処理の中で最適性を示す** (PRECHAIN L の chromaticindex512-7: FJ の解 4 を打ち切り値に、前処理の中で閉じて 178.5 → 1.3 秒)。
   CP-SAT は前処理と並べて FJ を回さず (FJ は前処理の後)、前処理の中で目的の刈りをしない。
3. **手間の配分を成果報酬で決める** (成果 / 手間の比で手に配る、成果が 0 なら止める): CP-SAT の予算は全部決め打ちの値 (5.0・60・3.0・0.2) で、働き手の数もスレッド数の表。
   「しきい値を置かず、成果の比で前処理・LCG・LP に時間を配る」は CP-SAT との違いとして書ける。ただし、効くことを示すには決め打ちの予算との比べが要る。
4. **LP の基底・lpprobe を LCG の深さ 1 の手と一体にする** (最終形の目標): CP-SAT は前処理で LP を使わない。プロービングと LP による固定を 1 つの探索の手にする形は CP-SAT にない。
5. **対称性とプロービングの組み合わせ**: CP-SAT は「軌道ごとに 1 変数だけ probe して結論を写す」を TODO のまま。こちらで作れば新しさになりうる
   (ただし、こちらの LCGSYM の写しは木でほとんど使われなかった、backlog 2026-12-05 の記録。前処理の段の効き目は別に確かめる必要がある)。
6. **対称性の伝播を LP と両立させる**: CP-SAT の `SymmetryPropagator` は LP を持たない働き手だけ。こちらが LP つきの探索で対称性の推論を使えるなら違いになる。

### 7.3 注意 (CP-SAT の方が進んでいる所)

- CP-SAT は前処理の CDCL を純 SAT に絞り、MIP 型では深さ 1 のプロービングに留めている。理由の記述は見つからないが、
  【推】前処理の中の探索は費用に見合わないことが多い、という判断とみられる。PRELCG の mzzv42z の +18〜20 秒 (prelcg_fj_20261206) と同じ傾向。
  成果報酬の止め方で損を抑えられるかが鍵。
- inprocessing (再スタートごとの包含・BVE・節の短縮・失敗リテラル) は CP-SAT では探索の働き手の標準。こちらの LCG に節の短縮・包含がなければ、取り入れる候補。
- 決定的時間 (dtime) で全部を打ち切るので、スレッド数・機械によらず再現できる。こちらの ticks と同じ考え。
