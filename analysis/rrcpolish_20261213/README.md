# RRCPOLISH: 根の被約費用のサブ MIP の解を FJLCG で磨く (2026-12-13、HEAD5 経由の利用者の依頼)

試作 `ENOMOTO_MIP_FJLCG` の文字 `r` (既定は切)。コードは `src/mip/heuristics.rs` の `Solver::rrc_polish` (呼ぶのは `root_reduced_cost_inner` の
サブ MIP の直後)。FJLCG の呼び方は EwwjY (wt_e) に確かめた。

## 0. きっかけ

- 根の終わりで HiGHS は L (サブ MIP、根の被約費用の近傍) だけが解を持っていた問題がある: cmflsp50-24-8-8・germanrr・icir97_tension・
  milo-v12-6-r2-40-1・momentum1・lotsize・dano3_5・istanbul-no-cutoff (問題の組 `rrc8`)。
- 根の被約費用のサブ MIP は FcsJ の試作 `ENOMOTO_MIP_RRCMORE` (成果のある間ノードの上限を延ばす) で長く回せる。その出した解を、FJLCG の部品
  (解探し向きの LCG `fjlcg::PLcg` と Local-MIP) で短く磨く組み合わせを試す。

## 1. 形 (`r`)

- 根の被約費用のサブ MIP (`solve_submip`) が解を出したら (外側の求解だけ)、その暫定解を始点に次の 1 巡を回す。
  1. 解探し向きの LCG (`PLcg`) を 1 回 (再スタート 1 回)。phase を暫定解に置く (暫定解の周り)。範囲は根の大域の境界 (サブ MIP の近傍の
     外にも出られる)。閉じたら (打ち切りより良い解がない) 以後 LCG は回さない。
  2. Local-MIP をこの巡の最良の解から (`set_start`)、`run_work` で回す。
  - 良い解は `try_incumbent` で主の暫定解に入れる。
- 巡で暫定解が良くなる間だけ続け、良くならなかった巡で止める (回数の上限は置かない。時間の上限 `time_up` は見る)。
- 1 巡の手間の予算は LCG・Local-MIP とも `ENOMOTO_T_MIP_FJLCG_R_SECS` (既定 0.5) × 1e9 の手間 (ticks)。壁時計で切らないので 1T の道筋は
  決まる (LCG は壁時計でも予算の 10 倍で止める安全網がある)。
- FJ は回さない: `fj2_search_from` は壁時計で止まる (`ENOMOTO_MIP_TICKS` の `j` のときだけ手間) ので、1T の決定性のため Local-MIP だけにした。
  `proprepair::repair` (LCG の伝播 → FJ・Local-MIP) は主の LCG の口が要るので、この段では使わない (EwwjY の答え: 直に呼んでよい)。
- 記録 (`ENOMOTO_MIP_LOG`): `MIP:   FJLCG r (root reduced cost polish): 巡 rounds, LCG improved 回, Local-MIP improved 回, LCG closed 真偽,
  始めの値 -> 終わりの値 (秒)`。

## 2. 計測 (`run.py`)

- 腕: `def` (既定)・`m` (RRCMORE だけ)・`mr` (RRCMORE + `r`、組み合わせ)・`r` (磨きだけ)。末尾 `_t1`・`_t4` でスレッド数。
- 問題の組: `rrc8` (上の 8 問)・`p58`。
- 例: `OPENBLAS_NUM_THREADS=1 PYTHONPATH=<ビルド> python analysis/rrcpolish_20261213/run.py rrc8_t1 def_t1,m_t1,mr_t1 1 rrc8 600`
- 結果の `result.lcgp` に、ログの `FJLCG r`・`RRCMORE`・`root reduced cost` を含む行 (最後の 8 行) を残す。

## 3. 動作確認 (1T)

- mas74 (20 秒): サブ MIP の解 12545.08 から 1 巡 (0.18 秒)、LCG・Local-MIP とも良くできず止まった。
- lotsize・germanrr・istanbul-no-cutoff (120 秒): この版では根の被約費用のサブ MIP が解かれない (lotsize は固定率 0.28 < 0.3 で飛ばす)
  か、120 秒では根の終わりに届かず、磨きは動かなかった。結果は既定と同じ。

## 4. 確かめ (fuzz)

- `fuzz.sh r` (ENOMOTO_MIP_FJLCG=r・ENOMOTO_MIP_RRCMORE=1、1T・4T、f9c6e4635): tiny・highs・objint 2 本・slack・domcol・eqlit・fc・bigbound・
  bigm・対称 2 本・rcbig・symrestart の全部で誤答 0 (tiny の REFBAD 1 は比べ先の HiGHS の誤り 134 番で、既定でも出る)。cargo test 530 本が通った。
- fuzz の問題は小さく、根の被約費用のサブ MIP まで届くものは少ない。磨きの道の確かめは主に計測の答え合わせ (最適値の食い違いの有無) による。

## 5. 広げた形 `p` (polish all、HEAD5 経由の利用者の指示、2026-12-13)

- 出どころを問わず新しい暫定解 (根のヒューリスティクス・RENS・RINS・ALNS・木の葉・PRECHAIN・LCG など) を、同じ磨きの巡
  (`Solver::fjlcg_polish_rounds`、`r` と共通: LCG 1 回 → Local-MIP、巡で良くなる間だけ続ける) で磨く。`r` はそのまま残す。
- 置き場: `try_incumbent` で暫定解を入れたとき `polish_due` を立て、根のヒューリスティクスの間 (`heur!` の頭) と木のループの頭で磨く
  (`Solver::fjlcg_polish_due`)。外側の求解の主のスレッド (`pool_tid` 0) だけ。磨きの中で出た解には印を立て直さない (巡で続けたので)。
- 手間の予算: 1 巡 `ENOMOTO_T_MIP_FJLCG_P_SECS` (既定 0.2) × 2^k 秒ぶんの手間 (ticks)。成果 ÷ 手間で伸び縮み: 1 回の磨きで暫定解が
  良くなれば k を 1 上げ (予算 2 倍)、良くならなければ 1 下げる (半分)。k は −6〜6 (予算の幅。回数の上限は置かない)。解が頻繁に更新される
  問題で磨きが実らなければ、1 回は 1/64 (約 3 ミリ秒ぶん) まで縮む。
- 4T の二重の避け方: 根 (ノード 0) の間は FJ・Local-MIP のスレッド (PRECHAIN の worker) が主の暫定解から再開しているので、LCG だけ回し、
  Local-MIP は回さない。木に入ったら (FJ・Local-MIP のスレッドは根のカットのループの終わりで止まる) 両方回す。
- 出発点 (利用者の補足): その時点の最良の暫定解だけ (印は暫定解を更新したときだけ立つので、今の最良より悪いヒューリスティクスの解は
  出発点にならない)。磨きの途中 (各巡の初め・LCG の後・Local-MIP の後) に、多スレッドならほかの出どころの解 (FJ・Local-MIP のスレッドの
  受け渡し箱・共有の最良の解) を受け取り (`Solver::polish_take_outside`、1T では何もしない)、もっと良い暫定解が来ていれば今の巡をやめて
  新しい最良から始め直す。磨き終えた解の印 (値のビットの FNV-1a、`fjlcg::sol_hash`) を覚え、同じ解は磨き直さない。
- LCG の探索役 (`PLcg`) は求解の中で使い回す (学んだ節を持ち越す)。閉じたら以後 LCG は回さない。
- 記録 (`ENOMOTO_MIP_LOG`): `MIP: FJLCG p (polish): node ノード, budget 2^k x base, 巡 rounds, LCG improved 回, Local-MIP on/off improved 回,
  始め -> 終わり (秒); total calls 回 improved 回 ticks 手間 gain 成果の和`。
- 1T の決定性: mas74 1T 60 秒を 2 回回し、暫定解の列 (値・ノード・出どころ) と磨きの行が一致した (時間切れの位置だけ違う)。
- 腕 (`run.py`): `p` (FJLCG=p)・`mp` (RRCMORE + p)。
- fuzz (`fuzz.sh p`、ENOMOTO_MIP_FJLCG=p・ENOMOTO_MIP_RRCMORE=1、1T・4T、9b723e424): 4 節と同じ 14 種の全部で誤答 0 (tiny の REFBAD 1 は
  比べ先の HiGHS の誤り)。cargo test 532 本が通った。
- 計測: Hmfg (4ea33f7d4) に rrc8 (def・m・mr・p・mp、1T・4T)・gapb 1T・P58 1T/4T・lcgproof 1T/4T (def・mp) を頼んだ。

## 6. 分担と腕の口 (a69e0f5c8、EwwjY と相談)

- EwwjY の `c` (PRECHAIN の FJ・Local-MIP のスレッドで暫定解を磨く) との分担: `c` は前処理と根の PRECHAIN、`p` は連鎖が走っていない間。
  `p` は多スレッドで `prechain::running()` の間は磨かず印を残し、連鎖が止まった後の受け取る点でその時の最良から磨く (5 節の「4T の根では
  LCG だけ」をこれに替えた。Hmfg の計測 (4ea33f7d4) の `p`・`mp` の 4T は前の形)。1T の FJ 窓・Y の一切れは連鎖を作らない
  (`running()` は偽) ので、1T の根では `p` が磨く。
- GAPALLOC の腕の口 (HEAD5 経由の利用者の方針: 磨きを ALNS の近傍などと並べて成果 ÷ 手間で選ぶ): `fjlcg_polish_rounds` に `max_rounds`
  (0 = 良くなる間続ける、1 = 1 巡) を足し、`Solver::polish_needed` (今の暫定解が磨き終えた印と違うか) を足した。成果は呼ぶ前後の暫定解の
  `rel_imp`、手間は `crate::ticks::total()` の差で測る (選ぶ側)。
- 動作確認: mas74 30 秒の 1T・4T (p) で磨きが動き、crash なし。

## 7. 磨く・続けるを成果で選ぶ形 `t` (HEAD5 経由の利用者の指示、2026-12-13)

(d)〜(g) の結果 (P58 1T で mp/def 1.147、易しい問題で磨きの固定費) を受けて、`p` は今の形では既定にしない。代わりに、新しい暫定解が出る
たびに「磨く (`p` の巡)」か「磨かずに続ける (既定の `c` のまま)」かを Thompson 抽出で選ぶ形を試作した (`ENOMOTO_MIP_FJLCG` の文字 `t`、
`fjlcg::PolishSel`。GAPALLOC (gapalloc.rs) には触らず、FJLCG の中で閉じる)。

- 磨く腕: 1 回 = 1 回の磨き。成果は磨きの巡で自分 (LCG・Local-MIP) が見つけた改善の `rel_imp` の和 (多スレッドで途中に受け取った他の
  出どころの改善は含めない。`Solver::polish_own`)、手間はその磨きの ticks。
- 続ける腕: 1 回 = 前の選び (または磨き) の終わりから次の選びまでの間。成果はその間の暫定解の改善、手間はその間の ticks。
- 選び: 腕ごとに率を λ ~ Gamma(成果の和 + ḡ, ticks の和 + t̄) から引き、大きい方。ḡ・t̄ は両腕を合わせた 1 回あたりの成果・ticks の平均
  (観測 1 回ぶんの事前。まだ選んでいない腕は全体の平均の率で見込む)。続ける腕の観測がない最初の選びは続ける。決め打ちの値は置かない。
- 初めの形 (`l` と同じ Beta(成果 + 1, 回数 − 成果 + 1) ÷ 1 回の手間) は、成果が小さく 1 回の手間が腕で大きく違う (磨き 1e8〜1e9 ticks、
  続ける間 1e9〜1e10) ので、成果 0 の磨きを選び続けた (milo・mas74 で 4〜6 回続けて改善 0)。率の Gamma にして止まった。
- 統計は Solver ごと (再スタートで作り直す Solver では初めから)。
- 動作確認 (120 秒): drayage-25-23 1T 1.0 秒 (def 0.9、`cp` 11.8)、mas74・milo 1T・4T で磨きは 1〜4 回で止まる。crash なし。
- 計測の腕 (`run.py`): FJLCG の既定が `c` になったので、`mpc` = RRCMORE + `cp` (既定の `c` を残した mp)、`mtc` = RRCMORE + `ct`。

### 7.1 `t` の比べ (b4fa69701、種 1・600 秒、def・mpc・mtc)

p58_t1 はこの台 (Ek66)、p58_t4 は GtTw、lcgproof_t4 は GMaZ で回した (同じ (問題, 種) の腕は同じ台)。4 台とも、計測の python が
行の commit の作業木を読んでいることを `enomoto_solver.__file__`・`pip show` で確かめた。落ち 0・最適値の食い違い 0・600 秒前の時間切れ 0。

| 組 | 解けた def / mpc / mtc | 時間の比 (両方 optimal、1 秒で下を切った幾何平均) mpc/def・mtc/def |
|---|---|---|
| p58_t1 (`res_t_p58_t1.jsonl`) | 49 / 50 / 50 (gen-ip054 が mpc・mtc で解ける) | 1.144・1.007 (n=49) |
| p58_t4 (`res_t_p58_t4.jsonl`) | 54 / 54 / 53 (supportcase26 が mtc で時間切れ、解は最適値と同じ) | 1.158・1.009 (n=53〜54) |
| lcgproof_t4 (`res_t_lcgproof_t4.jsonl`) | 15 / 15 / 15 | 0.869・0.935 (n=13) |

`t` で `p` の損 (P58 で 1.15 倍) はほぼ消えたが、効く問題 (lcgproof 4T) の得も半分ほどになった。

調べ (HEAD5 の 2 点):
- drayage-25-23 の 4T (def 0.7 / mpc 9.9 / mtc 3.0 秒): mtc は一度も磨いていない (polish 0/0)。4T の def は早い再スタートが起きれば
  0.7 秒、起きなければ 3 秒台 (4ea33f7d4 の def_t4 は 3.2 秒) で、根の被約費用の解と最初の暫定解の着く順 (スレッドの進み) で決まる。
  `t` が足すのは選びの計算だけで、4T で固定費が残る道は見当たらない。
- 10teams・mas76: mtc は一度も磨いておらず、mpc の磨きも成果 0。差は 4T の揺れ (p58_t4 では 10teams 3.4/3.6/3.4、mas76 13.9/17.3/19.7 秒と順が逆)。
- 本筋: `p` の得の大半は各 solver の最初の磨き (calls 1) から出る (p58_t1 では改善した磨き 9 回のうち 8 回、相対改善の和 1.036 対 0.013。
  p58_t4 は 10 回 0.51 対 10 回 0.47)。`t` は続ける腕の観測がないうちは磨かないので、この最初の磨きを必ず飛ばす (再スタートで統計が
  消えるので再スタートの後も同じ)。Beta の張り付き (最初の 0 で引かれなくなる形) ではない: mtc で磨きを引いた行は 3・20・10 行。
  mtc の選んだ磨きは改善がほぼない (p58_t4 で 28 回中 3 回、ほかは 0 回)。

## 8. 始め方 `u` と引き継ぎ `v` (HEAD5 経由の利用者の指示、2026-12-13)

- `u`: 観測のない腕を先に 1 回ずつ試す (多腕の標準の始め方)。最初の暫定解では磨き、続ける腕は磨きの後の間で観測が付き、その後は `t` と
  同じ Thompson。決め打ちの値はない。
- `v`: `u` に加えて、選びの統計を再スタートで消さず後の solver に引き継ぐ (`PolishSel::for_solver`・`carry`、T1PRIMAL の持ち越しと同じ
  形。続ける腕の途中の間は捨てる。サブ MIP・木の worker のスレッドは触らない)。
- (a) 根の LP 下界との相対ギャップを続ける腕の見込みに使う形は、あとで比べる候補として残す。
- 腕: `muc_*` (FJLCG=`cu`)・`mvc_*` (`cv`)。build be0203445。試しの回 (120 秒) で、u は最初の暫定解を磨き、再スタートの後も
  最初の解を磨き直す (統計が消える)、v は統計を持ち越すことを確かめた。drayage-25-23 の 1T は u・v とも 12〜14 秒 (mpc と同じ:
  最初の磨きで早い再スタートの道が変わる)。

### 8.1 `u`・`v` の比べ (be0203445、種 1・600 秒)

同じ台・同じ版の def と比べる。t の計測の def (b4fa69701) は PARHOLD を既定にした eb0cc58ee より前の版で、そのまま比べると
版と台の違いが混ざる (p58_t4 で muc/def が 1.053 に見えた) ので、p58 は def を be0203445 で取り直した。
落ち 0・最適値の食い違い 0・止まり (time_limit で目的値 = 下界、壁時計 ≫ 求解時間) 0。

| 組 (台) | 解けた def / muc / mvc | 時間の比 muc/def・mvc/def (両方 optimal、1 秒で下切り、幾何平均) |
|---|---|---|
| p58_t1 (Ek66、`res_uv_p58_t1.jsonl`) | 49 / 49 / 49 | 1.034・1.034 (n=49) |
| p58_t4 (GtTw、`res_uv_p58_t4.jsonl` の def・muc・mvc) | 52 / 54 / 53 | 0.964・0.970 (n=52) |
| lcgproof_t4 (FpGQ、`res_uv_lcgproof_t4.jsonl`、mpc・mtc も同じ台) | 14 / 14 / 14 | 0.948・1.154 (n=14。mpc 1.046・mtc 0.995) |

- p58_t1 で大きく動いたもの (def→muc 秒): mas74 583→347、neos-911970 110→44 (速い)、drayage-25-23 1.6→15.1 (最初の磨きで
  早い再スタートの道が変わる、mpc と同じ)、neos17 23→34、rout 14→20 (遅い)。p58_t4: neos-1456979 は def だけ時間切れ、
  ran14x18-disj-8 は muc だけ解ける。lcgproof_t4 の muc の得は mas76 (21.9→7.5)・10teams (6.0→3.8) で、4T の揺れの大きい問題。
- `u` は `p` の重さ (P58 で 1.14〜1.16 倍) をほぼ消し、def とほぼ並ぶ。得ははっきりしない。`v` は u より悪い (lcgproof_t4 の
  ns1208400 19→37 秒、mik 2.8→6.1 秒など。引き継いだ統計で再スタートの後の最初の磨きが抜け、`t` の弱みが戻る)。
- 判断: `u` は試作のまま (既定は `c` のまま)、`v` は捨てる。
- 台の速さ: 再起動の後の Ek66 の台は、def_t1 が前の台の 1.43 倍 (49 問。ノード数の同じ 23 問で 1.50 倍、PARHOLD の版の違いも少し入る)。
  台をまたいだ比べは使えない。

## 9. LCG の腕を推論だけにする形 `i`・`j` と LP の手間の数え (HEAD5 経由の利用者の指示、2026-12-13)

ねらい: 混合整数の問題で、FJLCG の LCG の腕 (葉で LP を解く探索) を推論だけにし、LP を解く手間を減らす。全整数の問題では探索を残す。

- `i`: 連続列のある問題 (`p.is_int` に偽がある) で LCG の腕を推論だけにする。全整数なら今までどおり探索。固定の数などの閾値は使わない。
  `j`: 全整数でも推論だけ (参考、計測は回さない)。
- 推論の 1 回 (`fjlcg::PLcg::infer`): スレッドの最良の解の周りの近傍を壊し (`lcgprimal::Ruin::step` の P→LM・P→FJ の 2 つの形だけ、
  `mode_mask`)、壊していない整数列を最良の解に固める仮定で伝播だけを回す (`proprepair::repair`、FK7C の SUBLCG の推論と同じ口:
  `set_assume_only` → `solve_under` → `untaint` → 戻す → `take_under_bounds`)。矛盾すれば核を近傍の捨て (打ち切り値の下で正しい節) として
  探索役の節に足し、矛盾しなければ締まった範囲で Local-MIP か FJ で直す。締めた境界は近傍の中だけで正しいので、大域の境界には渡さない。
  最良の解のない間は推論の腕を引かない。
- LP の手間の数え `ENOMOTO_MIP_LPACCT=1` (`simplex::mip_lp`): `TwoStageLp::solve` の外側の呼び出しごとに、回数・反復・秒をスレッドごとと
  全体で数え、終わりに `MIP: LPACCT main thread: … ; all threads: …` と PRECHAIN スレッドごとの行を出す。
- 腕: `dla_*` (既定 + LPACCT)・`mic_*` (FJLCG=`ci` + LPACCT)。i・j は 470b7a740 を Hmfg が cherry-pick して試験 (5c1a886b7、cargo test 538 passed)。

### 9.1 比べ (種 1・600 秒、dla と mic は同じ台・同じ版)

| 組 (台・版) | 解けた dla / mic | 時間の比 mic/dla (全体) | 推論の腕が動いた問題: 数・時間の比・全スレッドの LP 秒 dla→mic |
|---|---|---|---|
| p58_t1 (FpGQ e26c797cb、`res_ij_p58_t1.jsonl`。後半は GtBL 7125995ff の `res_ij_p58_t1b.jsonl` もある) | 49 / 49 | 0.994 (n=49) | 0 問 |
| p58_t4 (GtTw 90dc08abe、`res_ij_p58_t4.jsonl`) | 53 / 53 | 0.931 (n=52) | 13 問・0.999 (n=10)・4431→3980 |
| lcgproof_t4 (Hmfg 5c1a886b7、`res_ij_lcgproof_t4.jsonl`) | 14 / 14 | 0.933 (n=12) | 5 問・1.051 (n=4)・1584→1594 |

- p58_t1 は FpGQ の 58 問 (同じ台) を主に使う (分担の変更が遅れて届き、FpGQ が全部回した)。GtBL の後半 29 問は台をまたいだ再現の確かめで、mic/dla 1.006 (n=26)。
- 判定に使う問題は PRECHAIN が受け取る前処理の後の問題で、前処理で連続列が全部消えた問題は全整数として探索を残す。
- 1T では FJLCG の PRECHAIN スレッドがなく、推論の腕は一度も動かない (`i` は 1T で何もしない。0.994 は揺れ)。
- 4T で推論の腕が動いたのは 13 問・5 問で、片の数も少ない (1〜324。net12 の 324 片は全部が矛盾: 試した近傍のどれにも最良の解より良い解がない)。
  p58_t4 の LP 秒の減り (4431→3980) は ran14x18-disj-8 (mic だけ 431 秒で解けて早く終わった、1641→1166) がほとんどで、それを除くと
  2790→2814 で減っていない。全体の 0.93 は推論の腕の動かない問題での揺れ (全整数で設定の同じ 10teams が 69.8 対 5.0 秒)。
- 混合整数の問題で LCG の腕が使う手間はもともと小さい (fjlcgmix l_t4 で全腕の 3 割弱、成果は 1 秒あたり 0.019) ので、推論だけにしても
  LP の手間は目に見えて減らない。判断: `i`・`j` は試作のまま (既定は変えない)。

### 8.2 u だけ (RRCMORE なし) と RRCMORE だけの比べ (34d5db214、種 1・2、60 秒、利用者の決定 (b))

8.1 節の muc・mvc は RRCMORE=1 を付けた腕だった (def は付けない) ので、u だけと RRCMORE だけを既定の `c` と同じ回の中で比べた
(腕は `c_*`・`cu_*`・`cm_*`、同じ (問題, 種) の 2 腕を続けて回す)。1T は Ek66、4T は GtTw。34d5db214 には LAZYPROBE の取り違え (044a5d274〜01133c0df) は入っていない。
落ち 0・最適値の食い違い 0・止まり 0。比は両方 optimal の問題で 1 秒で下を切った幾何平均、括弧は 95% 区間 (t)。

| 組 | 解けた c / 腕 | 種 1 | 種 2 | 全体 |
|---|---|---|---|---|
| cu/c 1T (`res_ub_p58_t1.jsonl`) | 79 / 77 | 1.160 [1.054, 1.277] | 1.184 [1.044, 1.343] | 1.172 [1.084, 1.267] |
| cu/c 4T (`res_ub_p58_t4.jsonl`) | 95 / 96 | 1.144 [1.034, 1.265] | 1.201 [1.073, 1.345] | 1.172 [1.087, 1.264] |
| cm/c 1T (`res_um_p58_t1.jsonl`) | 78 / 77 | 0.992 [0.970, 1.014] | 1.012 [0.986, 1.038] | 1.002 [0.985, 1.019] |

- u だけは 1T・4T ともはっきり遅い。drayage-25-23 (2.8 → 17〜24 秒) のほか、短く解ける問題の多く (fiber・beavma・dcmulti・blend2・qnet1・
  khb05250・binkar10_1) で 1.2〜1.5 倍。最初の暫定解を必ず 1 回磨く固定の手間で、600 秒の 8.1 節では薄まっていた。判断: u は既定にしない。
- RRCMORE だけは 1T で中立。「RRCMORE の得が u の損を埋めた」という見立ては 60 秒では当たらない。
- 1T の 4 問 (neos-911970・neos-960392・neos17・neos5) は push_checked の cargo test と重なった恐れがあり、取り直した (前後の差は揺れの範囲)。
- 同じ `c_t1` を別の回で回すと回どうしで 1.033 倍ずれる (sd 0.08)。腕の比べは同じ回の中の組だけで見る。
- `v` のコードは消した (d97f0862c)。利用者の判断で `u` のコードも消した (docs/improvement_history.md の 2026-12-14 の 2 つの項)。
  run.py の `muc_*`・`mvc_*`・`cu_*` の腕は記録として残すが、今の版では `u`・`v` の文字は無視される。
- RRCMORE の数え (2026-12-18、Ek66 の台、FJLCG=c、1T 300 秒・種 1・LOG、P58 と gapb の 90 問): RRCMORE の行が出たのは 2 問だけ。
  - neos-860300: 解の無いまま 250 節点で下界 2211 → 2313、500 節点で 2373 と上がって 3 回続けたが、解は見つからず。
    RRCMORE なしと同じ最適 3201 (根、節点 1) で、時間は c 24.5 秒・cm 27.4 秒。
  - neos-1456979: 250 節点で下界が上がらず止めた。c と同じ (目的値 193、下界 167)。
  - 残りの 88 問では RRCMORE は動かない (根の被約費用のサブ MIP に届かないか、区切りに当たらない)。
    gapb 4T 300 秒の「悪い」側 (jarama・trento1・brazil3・milo) も RRCMORE は動いておらず、4T の揺れ。
  - 判断 (利用者・HEAD5): 「成果 ÷ 手間」の直しは作らず、RRCMORE のコードを消した (docs/improvement_history.md の 2026-12-18 の項)。
    run.py の `cm_*` の腕は記録として残すが、今の版では `ENOMOTO_MIP_RRCMORE` は無視される。
