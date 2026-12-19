# SUBLCG の推論だけの形 (文字 `p`) の比べ (既定 / SUBLCG=1 / SUBLCG=xp、12/13〜)

利用者の案 (HEAD5 経由、12/13): SUBLCG の前段を、推論だけの軽い形にする。これが元々の意図で、今の形 (slc) の探索・修理・手間の枠は
伝える段階で足したもの (意図からはずれていた)。
- ねらい: LCG で先に伝播しておけば、固定と範囲の締めが出て、サブ MIP の LP が小さく・少なくなる (混合整数の問題で LP を解く手間を減らす)。
  主な成果は締めで、矛盾で近傍を捨てるのは副産物。主な物差しは、前段あり・なしのサブ MIP の中の LP の回数・反復・秒。
- うまく行けば、変数を固定してサブ MIP を解くヒューリスティクスのすべてに挟む (下の一覧)。
- その後の付け足し: 近傍が全整数のときだけ LCG の探索も許す文字 (修理は入れない)。

## 形 (src/mip/sublcg.rs の文字 `p`)

- 仮定 (サブ MIP の固定・締めのうち、外側の大域の境界より締めた整数列の境界) を LCG の探索役の定義域に置き、伝播の固定点で止める
  ([`Engine::set_assume_only`]、RUINLM の印 `g` と同じ口)。決定 (探索) も core による修理もしない。
- 伝播に使うもの: 行・論理の制約と、木の衝突のプールの節。
  - 節は、前回の取り込みから増えた分を毎回足す (`LitConflictPool::since_with`、木の LCG が学んだ節も含む。`LCGSHARE` の `c` と同じ守り)。
  - 大域の境界が変わっていれば、探索役の始めを今の根の定義域に置き直す (`LCGSHARE` の `b` と同じ形)。
- 矛盾したら、その近傍を捨てる (サブ MIP を解かない)。core が空なら、打ち切り値より良い解がどこにもないので木を閉じる (`root_dead`)。
- 矛盾しなければ、伝播で締まった境界と、探索役の節のうち締めた境界でまだ満たされていない 0-1 列だけの節を行にしたものを持たせて、
  サブ MIP に渡す (前の手順 4 と同じ形)。
- 手間の枠は使わない (伝播の固定点で止まる。安全網はサブ MIP の時間の上限)。
- 数え (腕 RINS・RENS・ALNS ごと、`SUBLCG summary` の行): calls、dropped (矛盾で捨てた)、empty (木を閉じた)、tightened (締めた列)、
  rows (足した行)、imported (取り込んだ節)、ms (前段の秒)、passed・sub-found (渡したサブ MIP が解を出した)。
- 文字 `x`: 名前によらず、共通の入口 `solve_submip_problem` を通る元の目的のサブ MIP (cutoff なし、列の並びが元と同じ、外側の求解) の全部に前段を付ける。
  `r`・`n`・`a` は名前 (heur_label) に RINS・RENS・ALNS が入るものだけ。比べの slp は `xp`。
- 診断 `ENOMOTO_MIP_SUBLCG_CHECK=1`: 捨てた近傍もサブ MIP で解き、打ち切り値より良い解が出たら `SUBLCG_BAD` を出す。

## 数え (振る舞いは変えない)

- `ENOMOTO_MIP_SUBMIP_STAT=1` (前段を付けた回・ログを出す回も): 外側の求解の終わりに、ヒューリスティクス (heur_label) ごとに `SUBMIP stat <名前>: ...` の行を出す。
  - calls・par (別スレッドで解き始めた回、中の数えは取れない)・found (解を受け入れた回)。
  - nodes・lps (LP の回数)・lpit (LP の反復)・lp-ms (LP の秒)・ms (サブ MIP の壁時計)。このスレッドで解いたサブ MIP の中の分で、入れ子のサブ MIP を含む。
    LP の回数と秒は `MipLp::solve`・`solve_primal` の呼び出しをスレッドごとに数えたもの (src/mip/lp_api.rs の `lp_tally`)。
  - 前段: front (回した回数)・front-ms・dropped (矛盾で捨てた)・fixed (新しく固定した列)・ranged (固定はしないが範囲を締めた列)・rows (足した行)。
- 診断 `ENOMOTO_MIP_SUBLCG_DIAG` (文字を並べる):
  - `b`: 締めた列を、同じ仮定を木の定義域 (行・含意、木のプールの節なし) で伝播しても出るもの (also-rows、サブ MIP の前処理の伝播でも出る分の目安) と、
    LCG (木のプールの節) からしか出ないもの (lcg-only) に分ける。
  - `w`: 前段で締めた近傍を、締めた方を解いた後に、締めずに締める前の打ち切り値でもう一度解き、ノード・LP の回数・反復・秒・解の値を並べる
    (w-with-*・w-without-*、w-better-with・w-better-without)。道筋が変わるので、時間の比べの計測では使わない (別に回す)。

## 固定してサブ MIP を解くヒューリスティクスの一覧 (12/13、コードを読んで洗い出したもの)

前段を置いた共通の入口は src/mip/heuristics.rs の `solve_submip_problem`。入口を通るサブ MIP は、どれも列の並びが元の問題と同じだった。

### 入口を通るもの

| ヒューリスティクス | heur_label | 元の目的 (cutoff なし) | 根/木 | `r`・`n`・`a` で拾うか |
|---|---|---|---|---|
| RENS (既定・capped・RENS_PROP・early・LP before cuts・big gap・RACEVTX) | "RENS …" | ○ | 根 | ○ (n) |
| 暫定解なしの RENS (ダイブ式) | 根は "RENS"、木は "tree RENS (no incumbent)"・"tree robust"、木の腕 0 の rens_dive は "" | ○ | 根・木 | "" は漏れる |
| SUBFIX ダイブ (RENS・RINS) | 呼び手の名前、並列のとき "SUBFIX RENS"、やり直し "RENS (SUBFIX retry)" | ○ | 根・木 | ○ |
| RINS (既定・PROP・capped・fill・HiGHS 式・SUBA_RATE)、RINS_PAR | "RINS"、"RINS (parallel, deferred to the tree)"、"tree RINS" | ○ | 根・木 | ○ (r) |
| ALNS-CP (既定の ALNS、各腕) | "tree ALNS-CP …"・"root ALNS-CP …" | ○ | 木・根のカットの合間 | ○ (a) |
| 根の被約費用 | "root reduced cost" | ○ | 根 | 漏れる |
| LP face (既定) | "LP face" | ○ | 根 | 漏れる |
| LP face (`ENOMOTO_MIP_LPFACE`、目的値の行つき) | "LP face" | × (cutoff あり) | 根 | 対象外 |
| locks・clique・vbounds | "locks"・"locks (GAP4 retry)"・"clique"・"vbounds (loose/tight)" | ○ | 根 | 漏れる |
| VB01 (根の LP の前) | "" | ○ | 根 | 漏れる |
| 旧 ALNS の腕 (`ENOMOTO_MIP_ALNS` を切ったとき): crossover・DINS・mutation・local branching・SUBB pool | "tree crossover"・"tree DINS"・"tree mutation"・"tree local branching"・"tree pool …" | ○ | 木 | 漏れる |
| proximity | "tree proximity"・"tree robust proximity" | × (目的を距離に変える) | 木 | 対象外 |
| 目的値の二分探索 (`ENOMOTO_MIP_OBJ_BISECT`) | "" | × | 木 | 対象外 |
| 根のカットの合間の RENS (PRIMAL c)・BG_CUTS_REHEUR の RENS・RINS | "" | ○ | 根 | 漏れる |
| 木の LNS の turn 0〜2 (`NO_ALNS`・`ONLY_RINS` のとき) | "" | ○ (proximity は ×) | 木 | 漏れる |
| GAPALLOC の大近傍探索 (腕 3・7) | 中の ALNS-CP の名前 | ○ | 木 | 腕 7 は `submip_front` を立てる |

- 「漏れる」ものも、文字 `x` なら拾う (名前によらない)。名前で分けた数えの腕は OTHER。
- 並列に別スレッドで解くサブ MIP (`spawn_submip`) にも、出す前に主スレッドで前段が掛かる。中の LP の数えは取れない (par に数える)。
- サブ MIP の中で入れ子に回るヒューリスティクスには前段を付けない。

### 入口を通らないもの

- 入口の中から呼ぶもの (前段は済んでいる): 並列のサブ MIP の本体 `spawn_submip`、`spawn_resumable_submip`、一時停止した RENS の続き (`rens_resume`、近傍は 1 回目と同じ)。
- 入口の外で解くもの:
  - FP stage 3 (heuristics.rs、目的を距離に変える。既定では通らない)。目的を変えるので前段の対象外。
  - min relaxation・repair (heur_scip.rs の `solve_slack_relaxed`): 違反量の列を足す (列の並びと目的が違う)。まとめにくい。
  - nodepre (`nodepre_try`、solver.rs): 木のノードの境界で厳密に解き直す (ヒューリスティクスではない)。入れるなら、捨てた近傍を「ノードを閉じた」と扱えるかの確かめが要る。
  - BLOCKLNS (blocklns.rs): 自由な列だけに詰めた問題、4T では Solver の外のスレッド。まとめにくい。
  - ROWFOLD (rowfold.rs): 畳んだ問題、根の LP の前・別スレッド。まとめにくい。
  - LP face の解き直し (並列のとき、スレッドの中): もとが cutoff つきで対象外。
  - 前処理の段の locks (`clqprb_shadow_locks`、mod.rs)・VB01 (`vbounds01_on_problem`): Solver の外、前処理した問題の空間。入口は使えない。
- 近傍を作らない求解 (成分分解の各成分、再スタート後の子、portfolio など) は対象外。

## 正しさの確かめ

`SUBLCG=xp SUBLCG_CHECK=1 bash analysis/sublcg_20261211/fuzz.sh` (捨てた近傍もサブ MIP で解き、良い解があれば `SUBLCG_BAD` を出す)。この台 (4 コア)、highspy 1.16.1。

| 組 | 1T | 4T |
|---|---|---|
| sublcg (1000) | bad 0 | bad 0 |
| tiny (400) | bad 0 (refbad 1、既知) | bad 0 (refbad 1、既知) |
| highs (300) | bad 0 | bad 0 |
| objint (1000) | bad 0 | bad 0 |
| slack (1000) | 食い違い 0 | 食い違い 0 |
| domcol (2000) | bad 0 | bad 0 |
| eqlit (300) | bad 0 | bad 0 |
| fc・bigbound・bigm・sym2 (各 300) | bad 0 | bad 0 |
| symrestart (200) | bad 0 | bad 0 |

どの組も `SUBLCG_BAD` は 0 行 (捨てた近傍に打ち切り値より良い解は見つからなかった)。check_default は全部一致。

途中で 4T の sublcg の種 77 が止まった (SUBLCG=1 でも同じ。既定では出ない)。解き直しの内の求解が FJ のスレッドを join で待ち、
FJ のスレッドは外の区間で空き 0 のまま `hold_point` で休み続けていた。FJ のスレッドに止めの合図 (`HOLD_STOP`) を渡して直した
(PRECHAIN・LCG のスレッドと同じ形)。直した後の 4T は上の表 (sublcg_t4 は 755 秒で 1000 問)。

## 比べ

- 組:
  - def: 今の既定。
  - slc: `ENOMOTO_MIP_SUBLCG=1` (探索と修理つきの今の形)。
  - slp: `ENOMOTO_MIP_SUBLCG=rnap` (推論だけの形)。
- 集合: 解探しの 56 問 (4T、600 秒) と P58 (1T・4T、60 秒)、種 1・2。
- 分担表 `shards.json` は `plan.py` が作り、`run.py K` で回す。同じ (問題, スレッド数, 種) の 3 つの組は、同じ分担の中で同じ台が続けて解く。
  - 分担 0〜17 が種 1 (ps 0〜13、p58 14〜17)、18〜35 が種 2。
- 集計: `python analysis/sublcg4_20261213/agg.py` と `python analysis/primalset_20261211/summ.py analysis/sublcg4_20261213/res_s*.jsonl --base def_t4`。
- turia (neos-4413714-turia) で学んだ節を持ち続けてメモリが増えた件も、最大 RSS で見る (agg.py の「最大 RSS」)。

## 前段あり・なしの並べ解き (診断 `w`・`v`、この台 4 コア、1T)

`ENOMOTO_MIP_SUBLCG=xp ENOMOTO_MIP_SUBLCG_DIAG=bw` で、前段で締めた近傍 (前段で解が出た回を除く) を締めずにも解いて並べた
(P58 の 58 問 60 秒と解探しの組の 56 問 120 秒、種 1)。素の数字では、前段ありのほうが LP の回数が多く (ALNS の rins は 46129 対 23215)、
良い解を見つけた回も多かった (85 対 17)。ところが解く順を逆にする `v` (締めずに解く方を先に) で P58 を回し直すと、そっくり逆になった
(rins は前段なし 44440 対 前段あり 23254、良い解は 107 対 12)。先に解いた方が近傍の良い解を見つけて暫定解を更新し、後の方には
探すものが残らない (早く閉じる) ためで、`w` の素の数字は解く順の偏りで読めない。

先に解いた側どうし (`w` の前段あり 対 `v` の前段なし、どちらも P58) で並べると、1 回あたりの LP の回数はほぼ同じ:

| ヒューリスティクス | 組 (w / v) | LP の回数 (前段あり先 / 前段なし先) | LP の反復 | 1 回あたりの LP |
|---|---|---|---|---|
| tree ALNS-CP rins | 340 / 326 | 46129 / 44440 | 384851 / 332967 | 136 / 136 |
| tree ALNS-CP random | 231 / 239 | 23409 / 23099 | 174740 / 172974 | 101 / 97 |
| tree ALNS-CP graph | 160 / 156 | 18567 / 16270 | 126531 / 107907 | 116 / 104 |
| RENS | 49 / 52 | 17421 / 20548 | 187662 / 199573 | 356 / 395 |
| RINS | 30 / 29 | 9053 / 9191 | 70538 / 72599 | 302 / 317 |
| root reduced cost | 23 / 22 | 9855 / 9216 | 129280 / 127751 | 428 / 419 |
| LP face | 17 / 17 | 4530 / 4432 | 51022 / 45630 | 266 / 261 |
| locks | 9 / 8 | 566 / 568 | 6107 / 6047 | 63 / 71 |

(2 つの回は道筋が違うので近傍も同じではない。目安。) 推論だけの前段で、サブ MIP の中の LP の手間はほとんど減らない:
RENS・RINS で 1 割ほど減り、ALNS では変わらないか少し増える。前段で近傍を捨てたのは P58 で locks の 26 回中 17 回、ALNS graph の 170 回中 10 回など
(捨てた分はサブ MIP を解かないので、その分の LP はまるごと減る)。締めた列 (固定・範囲) の多くは行の伝播でも出るもの
(ALNS rins: 締め 40117 のうち LCG の節からしか出ないもの 2314)。比べの本筋は 4 台の def・slc・slp (下) で、腕ごとの SUBMIP stat を並べる。

## 結果 (36 分担・1032 行、ビルド 027ff4bc8、FMjE・GcYE・Jwvr・Gw2y、種 1・2)

止まった (killed)・落ちた行は 0。memory_limit は 3 行 (neos-5114902-kasavu の種 2 の def・slc、neos-848589 の種 1 の def)。どれも slp ではない。

### 解探しの組 (56 問 × 種 2、4T、600 秒、`summ.py --base def_t4`)

| 腕 | 解あり | 最初の解 SGM | PI 平均 | 勝ち/負け (対 def) | 最終の主ギャップ平均 |
|---|---|---|---|---|---|
| def | 92 | 17.8 秒 | 0.4504 | — | 0.3877 |
| slc (SUBLCG=1) | 92 | 18.2 秒 | 0.4600 | 43/47 | 0.3787 |
| slp (SUBLCG=xp) | 91 | 18.0 秒 | 0.4505 | 39/50 | 0.3971 |

slp は PI が def と同じ (0.4505 対 0.4504)、最終の主ギャップは少し悪い。

### P58 (58 問 × 種 2、60 秒、時間比 = 腕/def の幾何平均と 95% 区間)

| | slc/def | slp/def | 解けた数 def / slc / slp | 目的値の食い違い |
|---|---|---|---|---|
| 1T | 1.039 [0.992, 1.087] | 1.036 [0.977, 1.098] | 86 / 85 / 85 | 0 |
| 4T | 1.012 [0.968, 1.059] | 0.980 [0.939, 1.023] | 96 / 96 / 96 | 0 |

どちらの腕も def と区別できない。

### ヒューリスティクスごとのサブ MIP (def 対 slp、全行の合計。反復/回 は 1 回あたりの LP の反復)

| 組 | ヒューリスティクス | def: 回・解・反復/回・LP 秒 | slp: 回・解・反復/回・LP 秒 | slp の前段の秒 |
|---|---|---|---|---|
| p58 | tree ALNS-CP rins | 2119・108・1078・72 | 2181・102・872・57 | 22 |
| p58 | tree ALNS-CP random | 1731・42・676・46 | 1781・35・691・47 | 6 |
| p58 | tree ALNS-CP graph | 1456・23・682・39 | 1579・26・645・38 | 5 |
| p58 | RENS | 229・58・3304・95 | 242・64・3056・83 | 10 |
| p58 | RINS | 130・24・3163・23 | 135・29・3385・23 | 4 |
| p58 | root reduced cost | 92・27・2576・24 | 92・26・2667・24 | 4 |
| p58 | locks | 112・0・308・1 | 112・0・209・1 | 2 |
| p58 | clique | 48・0・183・0 | 49・0・16・0 | 1 |
| ps | tree ALNS-CP rins | 1831・95・1622・307 | 1274・51・1267・205 | 478 |
| ps | tree ALNS-CP random | 1740・107・1946・454 | 1218・86・2302・500 | 202 |
| ps | tree ALNS-CP graph | 1674・68・1937・464 | 1134・43・2428・608 | 177 |
| ps | RENS | 157・1・3375・252 | 148・3・2576・192 | 341 |
| ps | RINS | 62・12・10372・167 | 58・13・9986・122 | 33 |
| ps | locks | 91・0・2351・0 | 90・0・1234・0 | 90 |
| ps | clique | 65・0・1109・0 | 64・0・456・0 | 77 |

- LP の手間 (1 回あたりの反復) は、RENS・ALNS rins・locks・clique で 1〜5 割減り、ALNS random・graph (ps) では 2 割ほど増える。
  P58 の RINS・被約費用は同じ。どれも道筋の違う 2 つの回の和なので目安。
- 解探しの組では前段の秒が大きい (ALNS rins 478 秒、RENS 341 秒、LP face 152 秒)。減った LP の秒 (RENS 60 秒、rins 102 秒) より前段の方が高くつき、
  ALNS の回数は 3 割減った (前段の時間で木の中の大近傍探索の枠を使う)。
- 4T の根の並列のサブ MIP (`par 1`) の LP の回数・ノードは別のスレッドで数えに入らない (反復・秒は入る)。ps の大きな問題のサブ MIP は根を出ないことが多い (ノード 0)。
- 最大 RSS の比は slp/def で 1.02 (ps)・1.03 (p58)。

### まとめ

推論だけの前段は、締めの大半がサブ MIP の前処理でも出る分 (LCG の節からしか出ないものは ALNS で 5〜10%) で、サブ MIP の中の LP の手間は
一部のヒューリスティクスで 1〜3 割減るにとどまる。大きな問題では前段そのものの秒がそれを上回り、PI・時間とも def と区別できない。
近傍を捨てる分 (locks・clique で 3〜6 割) だけは確かに効くが、もともと手間の小さいヒューリスティクスなので全体には響かない。

## 打ち切り (2026-12-18)

効かなかったので、HEAD5 の依頼でコードを消した (docs/improvement_history.md の 2026-12-18 の項)。消す前の最後の版は bd4566ac9。
この節より上の台本 (plan.py・run.py・agg.py) は bd4566ac9 の版でしか回らない。
