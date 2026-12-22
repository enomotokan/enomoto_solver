# 段 2 (HNG2 の範囲: 根の段・再スタート・解探し・サブ MIP・FJ・ALNS)

- 入力: `stage1_HNG2.md` の冒頭・A 節・C 節・D 節の B/C (根の段・再スタート・解探し) の対象 ○・? の値。前処理 (B 節) は入れていない。
- 束: 同じ判断を決める値をまとめて 16 束。束ごとに 含む値、(a) 当たる頻度、(b) 成果を測れるか、(c) 過去の記録、見立て (段 3 で値を半分・2 倍にして良い値が問題ごとに違うかを見る価値)。
- 規則は README 3 節。コードは変えていない。ビルド・計測はしていない。数えたのは既存のログだけ。
- 数えたログ (どれも `ENOMOTO_MIP_LOG=1`、1T):
  - **P58**: `analysis/noinc_20261222/logs_p58/p58_def_*_s1_ours.log.gz` (FKBv、ec7f03d69、300 秒・種 1、60 本 = 58 問 + binkar10_1・markshare_4_0)。以下「P58」。
  - **難**: `analysis/noinc_20261222/logs/*_ours_t1_s*` (600 秒、暫定解なしの 5 問 + subfjcmp の 3 問 × 種 1〜3)、`logs_ggo5/*ours*`・`logs_gzxc/*ours*` (根の解が弱い・サブ MIP の効く 15 問 × 種 1〜3)。以下「難」。
  - 4T は `logs/*_ours_t4_s1` (5 問) と `logs_p58/ns_def_t4_*` (neos-1456979 × 3) だけ。
- 数え方: `MIP:   sub-MIP: ... status X, nodes N` の行を、すぐ後の `MIP: root heuristic <名>:` か `ALNS-CP tid` の行に付けて分けた (外側のログだけ。入れ子のサブ MIP の中の行はログに出ない)。
  台本は scratchpad に置いた一回きりのもの (残していない)。数は数え直せるよう、行の形を本文に書いた。
- 段 1 の読みの直し 1 件: 1T の外側の根のサブ MIP は、`SUBMIP_HIGHS` の `t` で時間の上限が「残り × 1」になっても、`TICKS` の `u` (既定) の手間の期限
  `min(SUBMIP_TIME_FRAC × (時間上限 − 手間の経過), SUBMIP_TIME_MAX)` (heuristics.rs 2501-2507、並列でないサブ MIP だけ) で止まる。
  難の根のサブ MIP の TimeLimit 42 本は全部 `TICKS cpu 6.0` 前後 = `SUBMIP_TIME_MAX` 6 手間秒で止まっていた。段 1 の「外側の根で実際に止めるのはノード上限 500」は 1T では当たらない
  (4T の並列のサブ MIP は `t` の残り時間のまま。1T と 4T で効く上限が違う)。

## 数えた結果の要約 (束の (a) の元)

| 何を | P58 (60 本) | 難 | 行の形 |
|---|---|---|---|
| 外側の根のサブ MIP の止まり方 | 225 本: Infeasible 94・NodeLimit 101・Optimal 28・TimeLimit 2 | TimeLimit 0 ノード 53・TimeLimit >0 ノード 23・NOSOL_CAP 250 ちょうど 34・500 ちょうど 2 | `sub-MIP: ... status, nodes` |
| うち NodeLimit の中身 (ノード数で分けた) | 50〜249 (成果連動の打ち切りの帯) 74・250 ちょうど (NOSOL_CAP) 10・500 ちょうど 2・<50 11 | 上の行 | 同上 |
| 根のサブ MIP の TimeLimit の手間 | 2 本 (6.0 手間秒) | 42 本すべて 6.0 手間秒 (`SUBMIP_TIME_MAX`) | `TICKS cpu` |
| 木の ALNS-CP のサブ MIP | 4151 回、改善 72 (1.7%)。TimeLimit 916 (22%、うち 0 ノード 716 = 17%)・NodeLimit 1171 (<50 ノード 897 = 停滞 12 の帯、500 ちょうど 26)・Optimal 1247・Infeasible 817 | TimeLimit 0 ノード 1599・>0 553、500 ちょうど 242 | `ALNS-CP tid ... status improved` |
| ALNS-CP の TimeLimit の割合 (問題ごと) | gen-ip054 3% (1223 回)、assign1-5-8 14%、bppc4-08 51%、neos-1456979 48%、neos17・swath1 100% | — | 同上 |
| ROOTCAP の全体の上限に届いた | 0 / 60 (根の LP が軽く重み w ≤ 0.25、上限は残りの 0.3〜600 倍) | 15 / 約 70 (bab2 2/3・irish 2/3・dano3_5 3/3・doon 3/3・satellites2-40 2/3。どれも w ≥ 0.49) | `ROOTCAP h: ... weight` と `after root heuristics` の秒 |
| 根の発見法の結果 (P58) | 出した: root reduced cost 19・RENS 14・LP face 8・RINS 8・interior rounding 5・randomized rounding 4。ほか 0 | — | `root heuristic X: found/none/skipped` |
| サブ MIP にするかの門に近い値 (P58) | RINS の固定率 35 回: 0.25〜0.5 (門 0.5 の下) 8・0.5〜1.0 23。根の被約費用 36 回: 0.15〜0.3 (門 0.3 の下) 5・0.3〜0.6 29。LP face 44 回: 0.15〜0.3 5・0.3〜0.6 9 | — | `RINS (HiGHS fill): fixing rate`・`root reduced cost: ... fixing rate, free columns`・`LP face: k of n` |
| 暫定解なしの根の RENS | 0 | 29 回 (目標 0.8)、解 3 | `no-incumbent RENS ... found` |
| 内点からの丸め | 43 回で解 5 (1 点目 3・2 点目 1・6 点目 1)、skipped 21 (再スタート前に解なし) | 解 8 / 約 70、門で見送り 6 (`root LP > budget`) | `interior rounding: k rounded points tried, found` |
| ダイビング・FP (暫定解のないときだけ) | 0 (呼ばれない) | 17 本で 3 種のダイビングのうち 2〜3 本が `dive ran out of budget`、解 0。FP 第 3 段は 10 秒の枠に 6.5 秒 | `RHBUDGET:`・`dive ran out of budget`・`FP stage 3 LS` |
| 根の再スタートの判定 (`restart check`) | 86 回: 新たな固定 0 が 31、閾値の 0.5〜2 倍 7、2 倍以上 41、0.5 倍未満 7。再スタート 19 回 (0 回 38 本・1 回 13・2 回 4・3 回 1) | — | `restart check: newly fixed n ... threshold t` |
| ROOTRESTART2 のシグモイド | 270 回: 0.4〜0.6 が 19、≥0.6 で再スタート 10 | — | `ROOTRESTART2 ...: sigmoid s -> restart` |
| 木の中の再スタートの判定 | `TRSTAT: due` 273 回: ガード K で止め 237・R で止め 22・通す 14。新たな固定 0 が 236 | — | `TRSTAT: due ... newly a/b (r) ... guard` |
| ROOT_OBJ_PROBE の門 (ギャップ 0.05) | 61 回: ギャップ <0.025 14・0.025〜0.05 10・0.05〜0.1 10・≥0.1 27 | — | `root objective probing: skipped (gap g` |
| OBJPROBE (根のカットのループの中) | p: 192 ラウンドで固定の出たもの 6。r: 531 ラウンドで解 26 (5%) | — | `OBJPROBE p: round`・`OBJPROBE r: round` |
| PRECHAIN L の窓 (1T) | 56 本とも 5 秒の上限に届かない (最初の前処理の LCG の回で終わる)。解 53 | 難 17 本で解なし 8、どれも 1.6〜3.8 秒で上限の前 | `PRECHAIN L: ... (cap 5.00s): solution/no` |
| LMBOOST (4T) | — | 8 本とも not used (neos-1456979 は根が 2〜3.5 秒で MIN_SECS 10 の前、germanrr は最後の改善 14.16 / 27.20 秒で RECENT 0.5 の境目) | `LMBOOST: not used (...)` |

---

### 1. 根の発見法の枠 (ROOTCAP_*)

- 含む値: `ENOMOTO_T_MIP_ROOTCAP_EACH` 1.0・`_EACH_TL` 0.02・`_EACH_MIN` 1.0・`_REM` 0.15・`_REM_NOINC` 0.25・`_TOT_TL` 0.05・`_TOT` 2.0・`_LATE` 1.0 (src/mip/solver.rs 19632-19649)。
- (a) P58 では 0 / 60 (根の LP が軽く、重み w = a/(a+b) で割るので上限は残りの数百倍)。難では全体の上限に届いたのが約 70 本中 15 本、
  1 本の上限に届いたのは dano3_5 の int shifting (47 秒 / 1 本 24 秒、上限の後に始めた late か) と RENS (20〜23 秒)、doon の RENS (31〜50 秒)、satellites2-40 の locks・RENS。
  届くのは w ≥ 0.49 の根の LP が重い問題だけ (bab2・irish・dano3_5・doon・satellites2-40)。既存のログで数えられる (`ROOTCAP h` の行と各 `root heuristic` の秒)。
- (b) 測れる。根の発見法は 1 本ごとに `found/none` と秒 (手間の時計にも直せる) が出て、帰属ははっきりしている。成果 (最初の解・改善) はその場で出る。
  ただし枠に当たる問題では成果がほぼ 0 (bab2・irish・doon は 600 秒で解なし)、成果の出ない腕の取り分を下げる形は「成果 0 の間の扱い」を決めないと止まりになる (stage2c の共通点 4)。
- (c) `analysis/biglp_20261121/README.md` 7.4〜7.7 節: 案 7 (`ROOTCAP=k`) で sorrell3 の根のヒューリスティクス 229 → 66 秒。`h` の床 (時間上限の 2%・5%) が 10teams の LP face のサブ MIP を 1.2 秒で切り、
  最適 924 を逃した → 重い問題だけにかける `k`、重み w の SMOOTH に直して既定。値の根拠は 5 問の診断。
  `analysis/submip_cap_20261106.md` 5 節: 根のサブ MIP を根の時間の倍までにする `SUBCAP` の `j`・`t` は thor50dday・trento1 で効き、10teams・neos-873061 で害 → 既定にしない
  (「良い解を見つけている間は延ばす」を足す案のまま)。`analysis/noinc_20261222/README.md` 5.1 節: bab2 の根の発見法 113 秒はどれも解なし。
- 見立て: **中**。良い値が問題で違う形はある (10teams は広い枠、sorrell3・bab2 は狭い枠) が、それは既に重み w で根の LP の重さに連動している。
  P58 では当たらないので、段 3 は難の 5 問 (bab2・irish・dano3_5・doon・satellites2-40) を入れないと何も見えない。1T・4T の別の記録はない (4T は並列のサブ MIP が枠の外で回る)。

### 2. サブ MIP 1 本の上限 (時間・ノード・解なし・停滞)

- 含む値: `SUBMIP_TIME_FRAC` 0.07・`SUBMIP_TIME_MAX` 6.0 (solver.rs 9701-9702、heuristics.rs 2126・2507)、`SUBMIP_HIGHS_TIME_FRAC` 1.0、
  ノード上限 `solve_submip:500` (heuristics.rs 4072・4181・4647、heur_scip.rs 101・324) と `SUBMIP_NODES_MULT{,_ROOT,_TREE,_DEEP}` 1.0、
  `SUBMIP_NOSOL_CAP` 250 (solver.rs 21916)、`SUBMIP_STALL` 12 (22190)、`SUBMIP_OUTCOME_MIN_NODES` 50 (22177)、
  `RENS_MORE_NODES_GAP` 0.005・`RENS_MORE_NODES_MULT`・`_SUB_MULT` 4.0 (20242-20244)。
- (a) 既存のログで数えられる (上の要約)。
  - 時間: 1T の外側の根では `TICKS` の `u` の期限 6 手間秒が実際の止め。P58 では 2 本だけ、難では 42 本 (根の RENS 25・被約費用 18 など、多くは 0 ノード)。
  - ノード 500: 外側の根で P58 2 本・難 2 本と少ない。NOSOL_CAP 250: P58 10 本・難 34 本 (根の RENS 16・被約費用 9・RINS 5・LP face 4)。
  - 成果連動の打ち切り (50〜249 ノードの帯): P58 の根で 74 本と一番多い。停滞 12 は ALNS-CP の側 (<50 ノード 897 本)。
  - 止まった理由は状態がどれも `NodeLimit` で区別できない。ノード数の帯で分けた (250・500 ちょうどは上限、50 以上は成果連動、50 未満は停滞)。
    正確に数えるには既存の診断 `ENOMOTO_MIP_DEBUG_SUBMIP_STOP=1` (`sub-MIP stop (outcome/stall/...)` の行、solver.rs 32694) を使う。時間で止まった数は TICKS の行で足りる。
- (b) 測れる。1 本ごとに 解を出したか・手間 (TICKS) が出て、どの発見法の 1 本かも分かる。成果は遅れない (サブ MIP が返った時に暫定解が変わる)。
  弱いところ: 解を出さない 1 本の価値 (下界・固定) は外に返らない。上限を延ばした回の成果は「延ばした分で出たか」として同じ 1 本に帰属できる (`RENS (more nodes)` の形)。
- (c)
  - `analysis/submip_nodes_20261101.md` 1 節: ノード上限を一律に 0.2・0.1 倍にしても損の 3 問は戻らず (揺れの中)。NOSOL 250 の試作で h80x6320d が誤った最適値を返す道が開いた (前処理の不具合)。
  - `analysis/submip_nosol_stop_20261101.md`: 解なしのサブ MIP が時間の 43% (`submip_where_20261101.md`)。止める試作 → NOSOL_CAP 250 が今の既定 (注の「既定 0」と食い違い)。
  - `analysis/rens_more_real_20261101.md` 0 節: RENS のやり直しは本当に 500 に届いたときだけにすると空回りだけ消える (def のやり直し 17 本・89.7 秒で解 0)。
  - `analysis/smallprob_overhead_20261028.md`・history: 成果連動の打ち切り SUBMIP_OUTCOME_STOP は成功 (neos8 16.2 → 6.6 秒)。最小 50 は決め打ちとして残る (stage2c)。
  - `analysis/submip_cap_20261106.md`: 根のサブ MIP の時間を根の時間の倍に縛る `SUBCAP` は得と害が分かれて既定にしない。
  - `analysis/submipbank_20261207`: サブ MIP の門と秒の上限 (RENS 1 回 6 秒を含む) を Φ ÷ 手間の貯えで配る形は失敗 (腕の中の大きさの違いを帰属できない、sgm 1.037)。
  - `analysis/heur1t_20261123/README.md` 1 節: 10teams の 924 は 4T では LP face のサブ MIP の 463 ノードで出る (1T では別の道)。
  - 1T と 4T: `TICKS` の `u` の注 (heuristics.rs 2509-2512) に dano3_5 の記録。1T は 6 手間秒でサブ MIP の根の LP も終わらず 0 ノード、4T は同じ RENS が別スレッドで 50〜89 ノードで最適 577.44。
- 見立て: **高** (時間の 6 手間秒と NOSOL_CAP 250 を主に)。当たる頻度が難で高く、P58 で低い。良い値が問題で違う直接の記録 (dano3_5 は 6 秒では足りない、
  10teams・h80x6320d は 250〜500 ノードの奥で解) と、成果を 1 本ずつ帰属できる点がそろう。**1T と 4T で効く上限が違う (印)**: 4T の並列のサブ MIP は残り時間で回るので、
  段 3 は 1T で測り、4T は別に確かめる。ノード 500 と停滞 12 は当たる頻度が低いか (500)、成果連動と重なる (12) ので外してよい。

### 3. 入れ子の RENS の枠 (サブ MIP の中の RENS)

- 含む値: `SUBMIP_RENS_NODES_MULT` 0.1 (500 × 0.1 = 50)・`SUBMIP_RENS_TIME_FRAC` 0.15・`SUBMIP_RENS_TIME_MAX` 3.0・`SUBMIP_RENS_TRIES` 4・`SUBMIP_RENS_RATE` 0.6
  (heuristics.rs 3249-3253)、`rens_hs:0.5・0.1` (3280-3282)、`RENS_MAX_DEPTH` 2・`SUBMIP_RENS_DEPTH` 2・`RENS_LPBC_MAX_DEPTH` 1、`SUBMIP_RENS_OLD_FRAC` 0.3。
- (a) 既存のログでは数えられない (入れ子の中の行は外側のログに出ない)。**数える印が要る**: 既存の診断 `ENOMOTO_MIP_SUBMIP_VERBOSE=1` (`SMT ...` の行、入れ子の深さと番号つき、
  heuristics.rs 63-120) で、深さ 2 の RENS の 状態・ノード数・秒 を数えられる。足すなら、入れ子の RENS の 1 回ごとに「止まった理由 (ノード 50・時間 3 秒・親の期限)・解の有無」の 1 行。
- (b) 測れる。入れ子の RENS の 1 回の結果 (解を親に返したか) はすぐ出て帰属できる。ただし親のサブ MIP の手間を分け合うので、広げた分の損は親の木の側に出る (遅れて別の所に出る)。
- (c)
  - `analysis/noinc_20261222/README.md` 4.3〜4.4・5.2 節 (この調べ): cmflsp50 の入れ子の RENS (115 列) は 64 ノード目に解で、50 の上限に 14 ノード足りない。
    ノードと時間の**両方**が要る (nw_noN だけ解なし、nw_noF・nw_noM は解あり。nestmin = ノードだけ 1/5、nestwide 5/5)。
    値は 30n20b8 で決めた (枠が広いと深さ 1 の 1 回が 2.6〜4.4 秒で外側の 20 秒を使い切った) が、計測の記録はない。
  - 同 5.2.3 節: サブ MIP の根のカットを残りの手間で止め、入れ子の RENS は HiGHS の上限 (200 + 親のノード数/20、葉 500) で親の残りの手間の中で回す案。利用者の承認で **FKBv が実装中**。
  - 同 5.2.4 節: **1T と 4T で揺れる (印)**。P58 1T nestwide 47 → 47 解・比 1.024、4T nestmin 51 → 49 解・比 1.042 (neos-911970・gen-ip054)。
  - `analysis/rens_depth3_20261101.md`: 深さ 3 の RENS は 135 本中 134 本が解なし → 深さの上限 2。
- 見立て: **高 (ただし FKBv の形が入ってから)**。良い値が問題で違う記録がある (cmflsp50 は広い枠、30n20b8 は狭い枠で決めた) が、FKBv の形は決め打ちの枠そのものを
  親の残りの手間に置き換えるので、段 3 で今の値を半分・2 倍にするより、FKBv の形の後に残る値 (HiGHS の 200・葉 500 と TRIES 4) を測る方がよい。1T・4T の両方で測る。

### 4. 暫定解なしの根の RENS

- 含む値: `NOINC_RENS_RATE` 0.8・`NOINC_RENS_TRIES` 1・`NOINC_RENS_NODES_MULT` 1.0・`NOINC_SUBMIP_FRAC` 0.4・`NOINC_SUBMIP_MAX` 20.0 (heuristics.rs 3222-3233)。
- (a) 既存のログで数えられる (`no-incumbent RENS (sub-MIP depth 0) try k: target, fixing rate, found`)。P58 では 0 回 (どの問題も根の前に解がある)。
  難で 29 回 (目標 0.8)、解 3。止まり方は 250 ノード (NOSOL_CAP) か 6 手間秒 (2 束目の上限が先に効き、NOINC_SUBMIP_FRAC・MAX は外側の最初の根では効かない)。
- (b) 測れる (1 回ごとに解の有無)。ただし成果が疎い (29 回で 3)。固定率を学ぶ形は、解が出ないと学ぶものがない。
- (c) `analysis/csched008_20261212` 4〜6 節: 木の中の暫定解なしの RENS の固定率を実行不能・下界で二分する TREERENS は、1 度も解を出さず学べずに閉じた (信号が疎)。
  `analysis/noinc_20261222/README.md` 4.1 節: germanrr sub2 (根の RENS 80%) は HiGHS も 3012 ノードで解なし = 固定の選び方そのもので解がない。
  コードの注: 30n20b8 で 0.8 → 0.4 → 0.2 のやり直しが進まず TRIES 1 (記録の path なし)。
- 見立て: **低**。当たる問題が暫定解なしの数問に限られ、P58 の代表では呼ばれない。成果が疎く、過去に同じ所を動的にして学べずに閉じた記録がある。

### 5. サブ MIP にするかの門 (固定率の閾値)

- 含む値: `ENOMOTO_MIP_S4_RINSRATE` 0.5 (heuristics.rs 4169)、`rins_highs:0.1` (4163)、`RINS_FILL_MIN` 0.2・0.5 (4034-4035、再スタート後の根だけ)、
  `RRC_RATE` 0.5・`RRC_MIN_RATE` 0.3 (4600・4627)、`root_reduced_cost_inner:1/10` (4591)、`ENOMOTO_MIP_P2RRC` 0.9 (4634)、`LPFACE_RATE` 0.3 (heur_scip.rs 566)、
  `locks_heur:0.65・0.3` (heur_scip.rs 330・369)、`scip_heur_ok:0.01` (solver.rs 20162)、`ENOMOTO_MIP_S3GAP` 0.002 (solver.rs 474)。
- (a) 既存のログで数えられる (P58、上の要約)。値を半分・2 倍にしたときに判断が変わる数:
  - RINS (門 0.5): 35 回のうち 0.25〜0.5 の 8 回が半分で入る。2 倍 (1.0) では 23 回すべてが外れる。
  - 根の被約費用 (門 0.3): 36 回のうち 0.15〜0.3 の 5 回が半分で入り、2 倍 (0.6) で 29 回が外れる。P2RRC (0.9) は自由な列の割合 ≥ 0.9 が 2 回、0.45〜0.9 が 21 回。
  - LP face (門 0.3): 44 回のうち 0.15〜0.3 の 5 回が半分で入り、2 倍で 9 回が外れる (うち 2 回は解を出した回)。
  - S3GAP は `SNGAP: relative gap` の見送り 4 回 (RENS・RINS) で、半分・2 倍で変わる数は数える印が要る (見送りの行にギャップは出ているので、ギャップの分布を出す 1 行で足りる)。
- (b) 測れる。門を通したサブ MIP 1 本の 解・手間 がすぐ出て帰属できる。門で落とした側の「通していたら」は見えない (反事実) ので、段 3 の比べか、
  通した回の固定率ごとの成果 ÷ 手間 (固定率の帯ごとの当たり率) で見る。P58 の門の近くの回数は 5〜23 と小さい。
- (c)
  - `analysis/highs_slow_20261106/S4.md`・`s4c_default_20261106.md`: 外側の根の RINS の門 0.5 (cod105 の例) で既定。
  - `analysis/par4slow_20261119/README.md` の案 P2RRC: 分布の空きに置いた値 (0.9)。
  - `analysis/10teams_20261020.md`: 10teams の 924 を根で出せるのは被約費用と LP face のサブ MIP だけで、どちらも固定率 0.3 の門が要る (門が問題ごとの当たり外れに直結する例)。
  - `analysis/submipbank_20261207`: 門 (RINS 0.5 など) を成果 ÷ 手間の貯えで置き換える形は失敗 (腕の中の大小を帰属できない)。
  - `analysis/vsscip_slow_20261118/small3/README.md`・`analysis/rootgap_20261121/README.md` 26 行: S3GAP 0.002 で既定化 (exp-1-500-5-5)。
    `analysis/stageeff_20261207/README.md` 40 行: physiciansched6-2 4T 種 2 で Local-MIP の解が先に出て S3GAP が RENS を飛ばし、×1.82 (門の当たり外れが 4T の道筋の揺れで変わる例)。
- 見立て: **高**。観測された固定率が門のすぐ近くに集まっていて、半分・2 倍で判断がよく変わる。1 本ごとの成果も見える。
  ただし門を外した側の損 (無駄なサブ MIP の手間) と得 (10teams の解) が問題で分かれる形なので、段 3 で「良い値が問題で違う」かを見る価値が高い。1T・4T の別の記録はない
  (4T では被約費用・LP face のサブ MIP が並列なので、門の損は 4T で小さく見える見込み。両方で測る)。

### 6. 内点からの丸め

- 含む値: `IPM_TIME_FRAC` 0.05 (heur_ipm.rs 94)、`IPM_HEUR_LPGATE_MULT` 1.0 (117)、`interior_rounding:α` 1.0・0.8・0.6・0.4・0.2 (305)。
- (a) 既存のログで数えられる (`interior rounding: k rounded points tried, found`、`skipped (root LP > budget)`)。P58: 43 回で解 5 (1 点目 3・2 点目 1・6 点目 1)、再スタート前の見送り 21。
  難: 約 70 回で解 8、門 (根の LP > 予算) で見送り 6 (irish・bab2)。予算 (0.05 × 時間上限) に当たって止まった数は、内点法の秒と丸めの点の数を出す行が要る (今の行は点の数だけ)。
- (b) 測れる (1 回ごとに解の有無・手間)。ただし α の決め打ちと始点が問題の形を決めていて、値を動かしても点の取り方は変わらない。
- (c) `analysis/noinc_20261222/README.md` 5 節 (この調べ): HiGHS の linesearchRounding との写し違い 3 つ (始点がカットの後の根の LP 解、α の決め打ち 5 つ、locks の向きがない)。
  irish では HiGHS は 6 点目 (α = 0.30) で解、当方は 0.2 と 0.4 の 2 点でしか見ていない。crnd2 (IPM_TIME_FRAC 0.2) でも点を 5 つまで回して解なし = 予算ではなく点の取り方。
  案は α を丸めの変わり目ごとに進め、点の数は根の発見法の枠の内の手間の期限で止める (決め打ちを消す)。
  `analysis/centralrnd_20261212/README.md` 6 節: B の組 (CENTRALRND=gl ほか) は irish 4T 5.89e6 → 4.05e6 だが保留 (利用者、2026-12-13)。
- 見立て: **低** (値を半分・2 倍にする段 3 には向かない)。直すべきは写し違い (始点・α・向き) で、決め打ちの α は linesearchRounding の写しで消える。値の動的化より写しの直しが先。

### 7. FP の中の値

- 含む値: `feasibility_pump:1000+5×root_iters` (heuristics.rs 1173)、`:100` 回 (1186)、`:0.4+0.2r` (1200)、`:10・2` (1216-1218)、`:0.9・1e-3` (1294-1302)、
  `fp_stage3_cap:0.1・10` (1371)、`RHBUDGET_PUMP_Q` 0.01 (solver.rs 20100)。
- (a) 外側の根の FP は暫定解のないときだけ呼ばれ、P58 では 0 回。難の 17 本で 17 回、解 0。第 3 段 (FJ2・Local-MIP) は 10 秒の枠に 6.5 秒。
  FP の反復の上限・回の上限 100 に当たったかは行がない。**数える印が要る**: FP の終わりに「回の数・反復・止まった理由 (反復の予算 / 回の上限 / 循環のやり直し尽き / 解)」の 1 行。
- (b) 解を出したかは測れるが、成果が疎い (17 回で 0)。止まった理由ごとの成果 ÷ 手間は、成果が 0 だと比べられない。
- (c) `analysis/heuradapt_20261124/README.md`・`heurfp_20261128`: FP・ダイビングの予算を特徴のシグモイドで動かす HEUR_ADAPT は見送り (MIPLIB 240 問 1T 1.006・4T 1.009、解けた 84 → 83・113 → 110)。
  `analysis/fpstage3ls_20261125`・`fpst3_20261129`: 第 3 段を FJ2・Local-MIP で解く形 (既定 `m`・`a`)。値 0.1・10 は SCIP の stage 3 の写し。
- 見立て: **低**。呼ばれる問題が暫定解なしの数問で、成果が疎い。同じ所の動的化 (HEUR_ADAPT) は見送りの記録がある。

### 8. ダイビングの枠 (RHBUDGET) と後戻り

- 含む値: `RHBUDGET_DIVE_Q` 0.05・`RHBUDGET_OFS` 1000 (heur_scip.rs 257)、`RHBUDGET_PUMP_Q` 0.01 (solver.rs 20100、7 束目と共有)、`DIVE_BACKTRACKS` 10 (heuristics.rs 652)、`run:/20+10000` (木の丸めの予算、solver.rs 23929)。
- (a) 既存のログで数えられる (`RHBUDGET: <種> cap n iterations`・`dive ran out of budget at depth`)。P58 では 0 (暫定解のないときだけ)。
  難の 17 本: 3 種のダイビングのうち予算切れ 2〜3 本がほぼ毎回 (51 本中 44 本)、解 0。予算に当たる頻度はほぼ 100% で、当たっても成果がない。
  4T の cmflsp50 種 1 は根のダイビングで 107 秒に解 (並列のサブ MIP を待つ間の `PAR4ROLE s` の道、`logs/cmflsp50-24-8-8_ours_t4_s1`)。
- (b) 1 回ごとに解の有無・反復は出る。成果が疎い。SCIP の `getDivesetIterLimit` は成功の数で予算を伸ばす形 (成果連動) で、成功 0 なら今と同じ。
- (c) `analysis/divebudget_20261127/README.md`: 木の中のダイビングの上限を SCIP の式 (種類ごと、成功で伸びる) にした `db`・`ub` は木の中のダイビングの反復が 30〜40 倍、既定にしていない。
  `analysis/rensdive_20261122/README.md`: RENS の近傍のダイブは解をよく出すが後の RENS・木が上回る (SGM 1.016) ので閉じた。`analysis/heuradapt_20261124` (上と同じ見送り)。
- 見立て: **低**。当たる頻度は高いが、当たる問題 (暫定解なし) で成果が 0 のままで、予算を倍にした回の成果が見える見込みが薄い。4T では並列の待ちの間に回るので形が違う (1T と 4T で道が違う)。

### 9. 根の再スタートの閾値

- 含む値: `RESTART_FIRST_FAC` 0.01 (solver.rs 7636・39535・39593・40395)、`RSTCRIT_NNZ` 0.05 (39642、注は試作だが既定 `n` で効く)、`MAX_RESTARTS` 4 (8581)、
  `ERWAIT_BGWAIT` 2.0 秒 (20425)、`GR_AUTO_MIN_FRAC` 0.01 (mod.rs 398、FVQq と共有)。ROOTRESTART2 (`mew`、GcYE が直し中) の中の判定は既に損益分岐。
- (a) 既存のログで数えられる。`restart check` 86 回のうち、閾値 (整数列 × 0.01) の 0.5〜2 倍に入るのは 7 回 (半分・2 倍で判断が変わりうる)。新たな固定 0 が 31 回、2 倍以上が 41 回。
  ROOTRESTART2 のシグモイドは 270 回中 0.4〜0.6 が 19 回。RSTCRIT_NNZ (非零の割合) は `restart check` の行に出ていない。**数える印が要る**: 既存の診断 `ENOMOTO_MIP_RSTCRIT_DIAG=1`
  (`analysis/rstcrit_20261111.md` で使った) か、`restart check` の行に「新たな固定の非零 ÷ 自由な列の非零」を足す。MAX_RESTARTS 4 に届いたのは P58 で 0 (最大 3 回)。
- (b) 測りにくい。再スタートの成果 (縮んだ問題での木の速さ・下界) は後の木全体に遅れて出て、どの再スタートの手柄かを分けにくい。
  前もって測れるのは縮みの量 (固定の数・非零) と再スタートの手間で、それは ROOTRESTART2 が既に損益分岐に使っている。
- (c) `analysis/restart_thr_20261031.md` 6 節: FIRST_FAC 0 → 0.01 で 58 問の判定が変わるのは 5 問 (3 問が速い)。0.005 と 0.01 の差は blp-ar98 の 1 回だけ。4T・60 秒。
  `analysis/rstcrit_20261111.md`: `n05` (NNZ 0.05) は 58 × 3 の 4T で SGM −1.9% [−4.5%, +0.4%]、`f25` (FIRST_FAC 0.025) は +1.3% で neos5 が 3 種とも遅い。
  `analysis/prelcgeff_20261209`・history 2026-12-12・20: ROOTRESTART2 `me` で閾値を「次の段の手間 × 縮む割合」対「再スタートの手間」の損益分岐に置き換えて成功 (ticks にしてから既定、P58 1T 解けた 85 → 87・4T −4.8%)。
  stage2c: TREEEFF `g` の「前回の得」は次の得を予測しない (ρ −0.05)。
- 見立て: **中**。閾値の近くに入る回は 7 / 86 と少なく、FIRST_FAC は ROOTRESTART2 の損益分岐が先に決める場面が多い。過去の記録では 0.005〜0.025 の差は数問で、
  向きは揃っている (neos5 は上げると遅い、roll3000・p0201 は下げると遅い) = 問題で良い値が違う形はある。成果の帰属が弱いので、動的化するなら ROOTRESTART2 の損益分岐に寄せる方がよい。
  過去の計測は 4T 60 秒だけで、1T の記録はない。

### 10. 木の中の再スタートの閾値

- 含む値: `TREE_RESTART_FIRST` 1000・`TREE_RESTART_EVERY` 100 (solver.rs 45230・45239)、`tree_restart_due:0.05/r・20`・`10+0.0005n・1.5^k` (45276・45286、HiGHS の写し)、
  `TREE_RESTART_MIN_LEFT` 0.1・`TREE_RESTART_MAX_NODES` 2000 (21528)、ガード `TREEEFF_FIX_FRAC` 0.05・`TREE_RESTART_MIN_FIX` 1・`GUARD_KFRAC` 0.1・`GUARD_KCUTS` 50・`GUARD_RDQ` 1e-3・
  `GUARD_CROWS` 0.1・`GUARD_COST` 1.0・`GUARD_ROOT` 1.0・`TREEEFF_CRATIO` 0.3 (45338-45505)。
- (a) 既存のログで数えられる (`TRSTAT: due ... newly a/b (r) ... guard pass/stop K/R`)。P58 で 273 回の判定に届き、ガード K で止め 237・R で止め 22・通す 14。
  新たな固定 0 の回が 236 回で、ガード K は値によらず止める。FIX_FRAC 0.05 を半分・2 倍にして判断が変わりうるのは 0〜0.1 の帯の 13 回ほど。
  `tree_restart_due` の 0.05/r・20 の近さは行に出ていない (q・est は出ている。est ÷ (20 r × ノード数) を出せば数えられる)。
- (b) 測りにくい (9 束目と同じ。再スタートの成果は後の木全体に遅れて出る)。
- (c) `analysis/tree_restart_20261104.md`・`tree_restart_guard_20261106.md` (ガード `k`・`c` を量の表から決めた)、`analysis/treeeff_20261111.md`・`treef_20261209` (`R` の費用・CRATIO)、
  `analysis/tree_close1_20261104.md` (MIN_FIX)。TREEEFF `g` は既定に残ったが「前回の得」は次を予測しない (stage2c)。swath3 で固定 802 本の再スタートを止める害。
- 見立て: **低**。判定の 9 割は固定 0 で値によらず止まり、値の近くに入る回が少ない。成果の帰属が弱く、`g` の物差しが当たらなかった記録がある。

### 11. 目的の上限つきプロービング (OBJPROBE・ROOT_OBJ_PROBE)

- 含む値: `ROOT_OBJ_PROBE_TIME_FRAC` 0.2・`_GIVEUP` 200・`_MAX_GAP` 0.05・`_MIN_CANDS` 500・`_PASSES` 3 (solver.rs 36681-36685)、`ROBUST_OBJP_FRAC` 0.25 (37149)、
  OBJPROBE (`rpc`) の `_RR_ROUNDS` 10・`_RR_TIME_FRAC` 0.02・`_RR_GAP` 0.02・`_RR_WORK` 200・`_RR_TRIES` 2・`_EVERY` 1・`_TIME_FRAC` 0.1・`_GAP` 0.1・`_P_STREAK` 3・
  `_CALL_SECS` 5.0・`_GIVEUP` 400・`_MAX_COLS` 1000 (36780-36854)、`root_obj_probe:300.0` (時間上限なしの基準)。
- (a) 既存のログで数えられる。ROOT_OBJ_PROBE の門 (ギャップ 0.05): 61 回のうち 0.025〜0.05 が 10 回 (半分で外れる)、0.05〜0.1 が 10 回 (2 倍で入る) = 3 回に 1 回は値で判断が変わる。
  OBJPROBE p は 192 ラウンドで固定の出たのが 6 (P_STREAK 3 の止めは効いているが、ラウンドの多くは空振り)。r は 531 ラウンドで解 26。
  時間の上限 (TIME_FRAC・CALL_SECS) に当たったかは行の `total` の秒で数えられる (P58 では数ミリ〜数十ミリ秒で、当たっていない見込み)。
- (b) 測れる。1 回のプロービングの成果 (固定の数・証明・下界) はその場で出て、手間も出る。STAGEEFF (`r`) と同じ物差し (W = ギャップ × 未固定の割合 の減り ÷ 手間) がそのまま使える。
- (c) `analysis/objprobe_20261113.md` 結論: `rpc` を既定に (hypothyroid-k1 128〜330 → 20〜27 秒、58 × 3 で −1.2%)。P_STREAK 3 は kasai の例で足した「固定の出ないラウンドが続けば止める」形 (簡単な成果連動)。
  `analysis/robust_20261114.md`: ROBUST `p` で外側の根の見切りを候補数 × 0.25 まで延ばす。`analysis/hypothyroid_20261023.md` 3.2 節: PASSES 3 (固定が出たのに証明に届かなければもう一回り) は 56 問で大きな悪化なし。
  成功例 STAGEEFF・ROOTLPP_EARLY (stage2c) が同じ種類の段 (根の後の LP プロービング) を成果 ÷ 手間で止めている。
- 見立て: **高** (門の MAX_GAP・OBJPROBE_GAP と GIVEUP を主に)。門の近くに入る回が多く、成果の物差しが成功例 (STAGEEFF) と同じで、新しい閾値を足さずに置き換えられる見込み。
  ただし p の空振りの多さは「回す価値が低い問題が多い」とも読めるので、段 3 で門を広げた側の手間の損が問題で違うかを見る。1T・4T の別の記録はない (根の段なので 4T でも同じ道の見込み)。

### 12. ALNS-CP と木の大近傍探索

- 含む値: `LNS_TIME_MIN` 0.02・`LNS_TIME_FRAC` 0.08 (solver.rs 23936)、`LNS_FREQ` 50 (24004)、`LNS_CALL_MIN` 0.3 (24085・24107・41859、heuristics.rs 4374)、
  `run:2.0` (1 回の上限 = 2 × 予算の残り、24085)、`LNS_CALL_MULT` 2.0 (秒の道)、`HEUR_ROLE_FRAC` 0.25 (1T では alns_budget_frac の上端)、
  `alns_cp:0.5` (d の初め)・`:10` (UCB の試しの段)・`:100・0.9/0.1` (利得の平均)。予算の割合 b (alns_budget_frac) と d は既に動的。
- (a) 既存のログで数えられる (P58、上の要約)。1 回の上限 (LNS_CALL_MIN と 2 × 予算) で止まる TimeLimit が 22%、うち 0 ノード (サブ MIP の根も終わらない) が 17%。
  割合は問題で大きく違う (gen-ip054 3%、bppc4-08 51%、neos-1456979 48%、neos17・swath1 100%)。難では 0 ノードの TimeLimit が 1599 回。改善は 4151 回で 72 (1.7%)。
- (b) 測れる。1 回ごとに 改善の有無・手間 (dtick) が出て、近傍の腕と d に帰属できる (今の UCB・d がそれを使っている)。
  弱いところ: d は「解き切れない = 近傍が大きすぎる」とみなすので、1 回の上限そのものが小さいときも近傍を縮め続ける (上限の小ささと近傍の大きさを分けられない)。
- (c)
  - `analysis/alns_20261126/README.md` 0・10 節: ALNS-CP (`1b`) を既定 (P 4T 0.989・1T 0.989)。LNS_CALL_MIN 0.3 秒は 10 月半ばからの値の流用 (139 行)。b は窓と Φ に直して収まった。
  - `analysis/treeinc_20261222/README.md` 9.3〜9.4・11.3〜11.4 節: nexp・fast0507 では ALNS-CP のサブ MIP の大半が 0 ノードのまま 0.3 手間秒で止まり、d が下がって rins が整数列の 1〜3% しか外さない。
    腕 ax (`LNS_CALL_MIN=10`) は fast0507 種 1 で最適まで解く (h0 は TL 177) が、nexp は 3 種とも 15〜55 悪い (呼び出しが 1/20)。**良い値が問題で逆向きの直接の記録**。
  - `analysis/csched008_20261212` 4〜6 節: 「サブ MIP がノード上限に届かずに手間で止まるたびに要る手間を倍にする」形を TREERENS で作ったが、成果が疎く閉じた。
  - `analysis/alnsarm_20261213`・`alnsarm_recheck_20261219`: 腕を足すと UCB の試しの段 (10 回) で探りの手間が増え、腕なし `0` に戻した。
  - `analysis/submipbank_20261207`: ALNS-CP の 0.3 秒を含む秒の上限を貯えで配る形は失敗。
- 見立て: **高** (LNS_CALL_MIN・run 2.0 を主に)。当たる頻度が高く (22%、0 ノードが 17%)、問題で割合が大きく違い、半分・2 倍に近い腕で問題ごとに逆向きの記録がある。
  成果も 1 回ごとに帰属できる。動的にするなら「0 ノードで止まった回が続けば 1 回の上限を倍に、ノード上限・停滞で止まったら d を下げる」と、上限と近傍を分けて学ぶ形が考えられる (新しい定数を足さない形は段 3 の後で詰める)。
  1T と 4T: 導入時は両方 0.989 で揃っているが、4T の役のスレッドは `HEUR_ROLE_CALL_MAX` 5 秒の別の上限で回るので、段 3 は 1T を主にし 4T は別に確かめる。LNS_FREQ 50 と d の初め・UCB の値は低い。

### 13. FJ・Local-MIP・PRECHAIN の配分

- 含む値: `FJ_MIX_SLICE` 0.2・`FJ_MIX_LEAD` 0.75 (heuristics.rs 4999-5000、prechain.rs 554-557)、`FJ_TIME_FRAC` 0.05・`PRE1T_FJ_MAX` 5.0 (prechain.rs 1272、1T)、
  `PRECHAIN_REFRESH` 0.8 (2018)・`PRECHAIN_ROOT_KEEP` 1 (2070)、`fj2_search_from:1024・256` (fj.rs 729-730)、`FJ_LP_REPAIR_MAX_VIOL` 50、
  Local-MIP の `SAMPLE_ROWS` 3・`SAMPLE_COLS` 64・`SP` 0.0003・`RESTART` 300000・`CHAIN_DEPTH` 32・`LMIP_SWAP_*` 2・16・4・`CHAIN_EFFORT_TICKS` 4、
  `ROBUST_FJ_FRAC` 0.15・`_SECS` 6.0・`_FEAS_FRAC` 0.5・`_FEAS_SECS` 30.0・`robust_fj_retry:0.1`、`FJ_FEAS_FRAC` 0.5、`FJ_POOR_GAP` 0.5。
- (a) 既存のログで数えられる分: 1T の PRECHAIN L の窓 (5 秒・時間上限 × 0.05) は P58 56 本・難 17 本とも上限に届かない (最初の前処理の LCG の回で終わる) = 当たる頻度 0。
  PRECHAIN_REFRESH (縮んだ問題への乗り換え) は 4T 8 本で 1 回。FJ2 の手間の上限 (非零 × 1024・256)・Local-MIP の RESTART に当たったかは行がない。
  **数える印が要る**: FJ2 の終わりの理由 (手間の上限 / 改善なし 256 / 解) と Local-MIP の再出発の回数を出す 1 行。robust FJ は `root heuristic robust FJ` の行と秒で数えられる (難で毎回、解 0)。
- (b) 解の有無・改善は 1 切れごとに出て、FJLCG `c` (既定) が既に Thompson で配っている。手間の時計 (`TICKFILL` の換算) で数える道と壁時計の道が混ざる (LOCALMIP_TIME_FRAC は 14 束目)。
- (c) `analysis/fjlcgmix_20261212`・`lcgprimal_20261211` 16 節: LCGMIX の `l` (FJ と Local-MIP の配分を Beta の Thompson) は成功、既定は暫定解の後だけの `c` (stage2c)。
  FJ_MIX_LEAD 0.75 はその前の決め打ちで、`c` が入る前の道 (解がない間) に残る。`analysis/prechainy_20261209/README.md` 2 節: REFRESH 0.8 を「縮み × 秒 ≥ 用意の秒」に置き換える `Y` は
  1T +1.9%・4T −2.3% (3 種で −1.2%) で揺れの中、既定にしない。`analysis/noinc_20261222/README.md` 4.2 節: SUBFJ (サブ MIP の中の FJ + Local-MIP) は手間を食う
  (600 秒の 55〜74%、受け入れ 4 回) → 1 つの貯えから一切れを配る Thompson の案。`analysis/robust_20261114.md` (ROBUST_FJ_*)、`analysis/hang_20261117/README.md` 10・14 節 (FEAS_SECS)。
- 見立て: **低**。今の窓は上限に届かず、配分は既に成果連動 (FJLCG `c`)。Local-MIP の中の値は論文の写しで、問題ごとに良い値を見る前に数える印が要る。
  SUBFJ の一切れの配り方は新しい試作の話で、値の段 3 ではない。

### 14. 4T の解探しの役 (ヒューリスティクス役・LMBOOST・Local-MIP の窓・解発見スレッド)

- 含む値: `HEUR_ROLE_FRAC` 0.25・`_MIN_THREADS` 4・`_LPX_EVERY` 8・`_PATIENCE` 20・`_CALL_MAX` 5.0・`_COOLDOWN` 5.0・`heur_role_mine:0.25`、
  `HEUR_MU_LAMBDA` 0.8・`_HYST` 0.5・`_PRIMAL` 0.002・`_KAPPA` 1.0・`_STAGNANT` 4.0・`_MIN_OBS` 3・`_ROLE_MIN_OBS` 10、`HEUR_TRIG_ALPHA` 0.3・`_NOLIMIT_MULT` 10・`_WARM_FRAC` 0.05・`_NODES` 100・
  `heur_trigger_eval:0.5・1.0`、`TREE_HEUR_DIV_INC`・`_NOINC` 2、`LMBOOST_RECENT` 0.5・`_MIN_SECS` 10・`_GAP` 0.1・`_THREADS`・`_FRAC` 0.25・`_STALL` 0.5、
  `LOCALMIP_TIME_FRAC` 0.1 と `.min(10.0)` (solver.rs 17774・42318)、`FIND_THREAD_FRAC` 0.3・`_MAX` 20。どれも 4T だけ (2 スレッド以上)。
- (a) 既存の 4T ログは 8 本だけ。LMBOOST は 8 本とも not used (neos-1456979 は根が 2〜3.5 秒で MIN_SECS 10 の前、germanrr は最後の改善 14.16 / 27.20 秒 = RECENT 0.52 で境目)。
  役の入り切り・MU の判定は 1 行の要約 (`N of N tree threads take the heuristic role`) だけで、判定ごとの行がない。**数える印が要る**: 役の判定ごとに「主解の寄与・証明の寄与・閾値・入る/出る」の 1 行
  (既定の MU の仕組みの中の値を出すだけ)。LOCALMIP_TIME_FRAC (最大 10 秒) に届いたかは `early Local-MIP thread ... s` の行で一部数えられる。
- (b) MU の仕組みは既に成果連動 (LNS の価値の指数平均と木の速さの比べ)。成果は 4T の道筋の揺れに埋もれやすい。LMBOOST・LOCALMIP_TIME_FRAC・COOLDOWN・heur_role_mine は壁時計で数える。
- (c) `analysis/bppc408_20261023.md`: `HEUR_MU_ROLE_OBS` (ROLE_MIN_OBS 10) を足した。`heur_role_count` の注の 40 問 4T 60 秒 (path なし)。
  `analysis/lmasync_20261117/README.md`: LMBOOST の間に主を待たせない試作は種で向きが逆 (noswot 0.87/0.19/2.19 など)。
  `analysis/heuradapt_20261124` (4T 1.009 で見送り)。stage2c: 4T では道筋の揺れが大きく、小さな効き (D2B・CLAUSELEN の 4T・SUBMIPBANK の 4T) は揺れに埋もれる。
  利用者の方針 (2026-12-22): 1T と 4T で揺れる設定は既定にしない。
- 見立て: **低**。4T だけで効き、壁時計で数える値が多く、MU は既に成果連動。数える印もないので、段 3 の前に印で当たる頻度を見てから決める。

### 15. サブ MIP の木の潜り

- 含む値 (FVQq から回ってきたもの、サブ MIP の木でだけ効く): `PLUNGE_QUOT` 0.25・`SIBLING_QUOT` 0.25・`PLUNGE_NODES_DIV` 10・`PLUNGE_NODES_MAX` 1000・`BB_EVERY` 10・
  `BB_EVERY_INC` 4・`PROOF_BB_EVERY` 1・`PLUNGE_DEPTH_MAX` 200 (solver.rs 21911-21975・27016-27042・25072 付近)。`SUBMIP_STALL` 12 は 2 束目に入れた。
- (a) サブ MIP の中の行は外側のログに出ず、数えられない。**数える印が要る**: サブ MIP の終わりの行 (`sub-MIP: ... status`) に「潜りの数・潜りの上限 (PLUNGE_NODES・DEPTH) で止めた数・下界最小を取った数」を足す。
  サブ MIP の多くは 50 ノード未満 (ALNS-CP の 897 本は停滞 12 の帯) で、潜りの上限 (100〜1000 ノード) に届く本は少ない見込み。
- (b) 測りにくい。サブ MIP の中の潜り方の成果は「そのサブ MIP が解を出したか」にまとめてしか見えず、潜りの判断 1 つに帰属できない。
- (c) `analysis/plunge_20261222` (潜りの n・Φ、失敗: 必ず調べる最良下界のノードの値打ちが数えられない)、`analysis/treeclose_20261114.md` 9.12〜9.35 (NODESEL_BANDIT、報酬の雑音で失敗)。
  `analysis/noinc_20261222/README.md` 3 節: 主の木の潜りを 100 ノードで止める写し違い (型 B、csched007)。サブ MIP の木は別。
- 見立て: **低**。数えられず、帰属できず、同じ種類の動的化が 2 度失敗している。

### 16. 根の軽い解探しの手数 (SUBFIX・丸め・局所探索)

- 含む値: `RENS_RATE` 0.6・`SUBFIX_RATE0` 0.6 (既に動的)、`subfix_dive_with:0.1`、`SUBFIX_ITERS_MULT` 20 (+1 万)・`SUBFIX_TRIES` 5・`SUBFIX_RETRY_MIN` 0.2、
  `SHIFTPROP_BACKTRACKS` 20、`RR_TRIES` (根 3・木 1)、`LS_TIME_FRAC` 0.05 (最大 5 秒)・`local_search_heur:200×非零`、`TWOOPT_CANDS` 256、`work_cap:20×非零+1e6`、
  `GAP1_PROBE_TIME_FRAC` 0.1・`_ITERMULT` 2.0・`_ROUNDS` 20 (ROOTLPP、STAGEEFF `r` で既に成果で止まる)。
- (a) SUBFIX は `SUBFIX summary` の行で数えられる (P58: ダイブ 40・サブ MIP 45・受け入れ 13・やり直し 5・0.1 未満 0)。TRIES 5・RETRY_MIN 0.2 に当たった数はやり直しの 5 回に含まれる程度。
  shift-and-propagate・局所探索は暫定解のないときだけで、難で毎回解 0。丸め (RR_TRIES 3) は根で 65 回中解 4。
- (b) 1 回ごとに解の有無は出る。手数の上限で止まったかの行はない (shift-and-propagate・局所探索)。
- (c) 値の多くは SCIP (src/mip/heur_scip.rs の注) と HiGHS (固定率の determineTargetFixingRate) の写し。固定率は既に成功・実行不能の平均で動く。ほかに動的化の記録は見つけていない。
- 見立て: **低**。手数の上限に当たる頻度が低いか、当たる問題で成果が 0。固定率は既に動的。

---

## 段 3 の候補 (高)

| 順 | 束 | 主な値 | 理由 |
|---|---|---|---|
| 1 | 12. ALNS-CP の 1 回の上限 | `LNS_CALL_MIN` 0.3・`run:2.0` | P58 で 4151 回のうち 22% が 1 回の上限で止まり、17% は 0 ノード。割合は問題で 3〜100% と違う。腕 ax (上限を広げる) が fast0507 で良く nexp で悪い = **良い値が問題で逆向きの直接の記録** (treeinc_20261222 11.3 節)。成果は 1 回ごとに帰属でき、手間は ticks。上限と近傍 (d) を分けて学べていないのが弱み |
| 2 | 2. サブ MIP 1 本の上限 (1T の 6 手間秒と NOSOL_CAP 250) | `SUBMIP_TIME_MAX` 6.0・`SUBMIP_TIME_FRAC` 0.07・`SUBMIP_NOSOL_CAP` 250 | 難の根のサブ MIP の TimeLimit 42 本がすべて 6 手間秒、NOSOL_CAP 250 が 34 本。P58 では 2 本・10 本と少ない (問題の型で当たり方が違う)。dano3_5 は 6 秒では 0 ノード (4T では 50〜89 ノードで最適)、10teams は 463 ノードの奥で解。成果は 1 本ごとに帰属できる。**1T と 4T で効く上限が違う (印)** ので 1T で測る |
| 3 | 5. サブ MIP にするかの門 | `S4_RINSRATE` 0.5・`RRC_MIN_RATE` 0.3・`LPFACE_RATE` 0.3 (と `P2RRC` 0.9) | 観測された固定率が門のすぐ近くに集まり、半分・2 倍で判断が変わる回が多い (RINS 8/35・23/35、被約費用 5/36・29/36、LP face 5/44・9/44)。門が問題の当たり外れに直結する記録 (10teams)。通した回の成果はすぐ見える。4T では並列なので損が小さく見える見込み (両方で測る) |
| 4 | 11. 目的の上限つきプロービングの門と見切り | `ROOT_OBJ_PROBE_MAX_GAP` 0.05・`OBJPROBE_GAP` 0.1・`_GIVEUP` 200・400 | ROOT_OBJ_PROBE の門で 61 回中 20 回が半分・2 倍で判断が変わる。成果 (固定・下界) がその場で出て、成功例 STAGEEFF・ROOTLPP_EARLY と同じ物差し (W の減り ÷ 手間) で置き換えられる見込み。OBJPROBE p は 192 ラウンドで固定 6 と空振りが多く、どの問題で回す価値があるかが分かれそう |
| 5 | 3. 入れ子の RENS の枠 (FKBv の形の後) | `SUBMIP_RENS_NODES_MULT` 0.1・`_TIME_FRAC` 0.15・`_TIME_MAX` 3.0・`_TRIES` 4 | cmflsp50 はノードと時間の両方を広げると 1/5 → 5/5、30n20b8 は狭い枠で決めた = 問題で良い値が違う。ただし FKBv が「親の残りの手間で止める」形を実装中で、今の値の半分・2 倍を測るより、その形の後に残る値 (HiGHS の 200・葉 500・TRIES) を測る方がよい。**1T と 4T で揺れる記録あり (印)**: nestwide 1T 比 1.024、nestmin 4T 51 → 49 解。数えるには `ENOMOTO_MIP_SUBMIP_VERBOSE=1` が要る |

- 中: 1 束目 ROOTCAP (P58 で当たらず、難の重い根の 5 問を入れないと見えない)、9 束目 根の再スタート (閾値の近くが 7 / 86、成果の帰属が弱い。動かすなら ROOTRESTART2 の損益分岐に寄せる)。
- 段 3 の問題の選び方の注意: P58 の代表 15 問だけでは 2・3・1 束目がほとんど当たらない (P58 で根のサブ MIP が 6 手間秒に当たったのは 2 本)。
  1・2 束目は P58 から ALNS-CP の TimeLimit の多い問題 (bppc4-08・neos-1456979・blp-ar98・cvs16r128-89・neos17・swath1) と少ない問題 (gen-ip054・assign1-5-8) を、
  2・3 束目は難から dano3_5・doon・cmflsp50・satellites2-40・germanrr と 10teams・30n20b8 を混ぜる。
- 段 3 の前に足す数えるだけの印 (既定は切、道筋を変えない): サブ MIP の止まった理由 (既存の `ENOMOTO_MIP_DEBUG_SUBMIP_STOP`)、入れ子の RENS (既存の `ENOMOTO_MIP_SUBMIP_VERBOSE`)、
  RSTCRIT の非零の割合 (既存の `ENOMOTO_MIP_RSTCRIT_DIAG`)、FP・FJ2 の止まった理由、4T の役の判定ごとの行、S3GAP の見送りのギャップ。
  FVQq の `stage2.md` 計画 0 の `ENOMOTO_MIP_DYNCOUNT=1` (仮の名) にまとめられる。
