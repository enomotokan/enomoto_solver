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
