# cuOpt の MIP のヒューリスティクスを読む (2026-12-02、親 HEAD5 の依頼、利用者の承認あり)

NVIDIA cuOpt (Apache 2.0) の MIP の解を見つける部分を、コードだけ読んで当方の部品と比べた。GPU が無いので計測はしていない。
CPU でも効きそうな工夫を「同等 / 弱い / 無い」で表にし、取り入れる案を、新しい閾値を置かずスレッド数によらない形で書く。

- 読んだ版: github.com/NVIDIA/cuopt の先端 eec5a6b166c6 (2026-12-01)、`cpp/src/mip_heuristics/` (約 3.5 万行)。
  以下、cuOpt のパスはこの下からの相対パス、当方のパスは `src/mip/` からの相対パス。
- 背景: CP-SAT 第 1 段 (analysis/cpsat_20261202) では、整数だけの問題を 4 スレッドで解くと、暫定解の見つけ方で CP-SAT が上だった。
  いいとこどりの設計 (analysis/hybrid_20261202) で「弱い」とした FJ・LNS・作業者の多様さを、cuOpt の作りから補う。
- 読み方: 3 つに分けて読んだ (FJ / FP・局所探索・丸め・PDLP の初期解 / 解の集団・交叉・LNS・作業者の組)。
  当方側の行番号は 2026-12-02 の先端のもの。

## 1. cuOpt の全体の流れ (要約)

- 前処理 (papilo) の最中に、CPU の FJ を何本か回す (`feasibility_jump/early_cpufj.cu`)。本数はスレッド数で決まる。
- 根の LP は PDLP・バリア・双対単体法を同時に走らせ、先に出た解を使う。PDLP は min(15 秒, 全体の 10%) で打ち切り、
  その時点の近似解を「LP 解」として丸め・FP・線分探索に使う (`diversity/diversity_manager.cu:554-712`)。
- GPU の局所探索 (`local_search/local_search.cu:980-1032`): LP 解の伝播つき丸め → 整数を固定した LP → FJ、0 からの FJ、段階 FP。
  解が出るたびに目的の打ち切り行 c x ≤ best − max(0.1%|best|, ε) を足して FP を続ける。3 回改善が無いと交叉に移る。
- 解の集団 (32 個) の交叉 (bound prop・FP・線分・sub-MIP の 4 法、UCB で選ぶ) と、CPU の FJ で直す LNS (ruin & repair、スレッドが 7 本以上のとき 1 本)。
- B&B とは暫定解を双方向にやり取りする。木から来た解は、集団の全員と全部の交叉法で組ませる。
- 決定性: 既定は決定的でない (時刻次第の解の受け渡し)。決定的なモードでは GPU のヒューリスティクスを全部止める。
  作業者の数・FJ の lane の数はスレッド数で決まる。**cuOpt の組み方そのものは当方の方針 (スレッド数によらない) に合わない。**

## 2. 対比の表

| 部品 | cuOpt | 当方 | 判定 |
|---|---|---|---|
| FJ の重みの更新 | 局所最適で違反行 +1、確率 0.0003 で平滑化 (`feasibility_jump/feasibility_jump_kernels.cu:59-143`)。CPU 版は DDFW の寄付 (違反行に足した分を近くの満たされた行から引く、`feasibility_jump/cpu/search/score.hpp:180-209`)・停滞で増分を上げる・SAPS の lane もある | FJ2 は +1 だけ (`fj.rs:197-240`)。Local-MIP は平滑化 0.0003 と目的の行 (`localmip.rs:1149-1165`) | 基本は同等。寄付は無い |
| FJ の手の選び方 | CPU 版は Local-MIP 系: 違反行から抜き取った tight move、lift、0-1 の 2-opt、breakthrough、満たされた行の MTM。スコアは 2 段 (base ±w・±0.5w と、bonus = breakthrough・robust bonus) (`feasibility_jump/cpu/search/moves.hpp:329-505`、`score.hpp:35-90`) | Local-MIP (`localmip.rs:208-228`、`:860-1000`)。0.5w の 2 段スコア・MTM・全列の breakthrough は試作 (`LMIP3` の s・t、`LMIP2` の b)。robust bonus は無い | 骨格は同等。robust bonus は無い |
| FJ の再出発・崩し | 違反の最良点 (チェックポイント) を持ち、停滞したら**重みを残したまま**そこへ戻す (`feasibility_jump/cpu/search/escape.cpp:207-275`)。kick、改善が無いときの崩し | Local-MIP は 30 万手で重みを 1 に戻して再出発 (`localmip.rs:837-857`)。FJ2 は再出発なし | 重みを残して戻す仕組みは無い |
| FJ の lane の多様さ | 16 lane に役 (LP からの出発、構造からの出発、平滑化・タブー・抜き取りの数の違い) (`feasibility_jump/cpu/portfolio.cpp:95-320`)。lane の数はスレッド数で決まる | 根で `fj_lmip_mix` (`heuristics.rs:4264-4358`)、`lpbox` (LP の点から)。木の間は回さない | 弱い |
| 0-1 専用の FJ | 係数が int8/16 に収まる 0-1 問題で整数のスコアを常に最新に保ち、SIMD で全変数の argmax (`feasibility_jump/fj_cpu_binary.cu:736-760`) | FJ2 は f64 の差分更新で 25 本抜き取り (`fj.rs:243-258`) | 弱い |
| SAT (CDCL) | 目的の無い 0-1 問題で PB を CNF にし、BVE の後 CDCL (`feasibility_jump/sat/cdcl_sat.cpp`) | 無い | 無い |
| FJ の差分のデータ構造 | 非零ごとに tight move の (delta, score) を行の版番号つきで記録し、行が変わらなければ計算し直さない (`moves.hpp:385-400`) | Local-MIP は候補ごとに列を走査し直す (`localmip.rs:208`) | 無い |
| 連続列の磨き | FJ が実行可能になった直後と崩しの時に、整数を固定した LP (`feasibility_jump/cpu/loop.cpp:283-288,375-380`) | FJ2 の `lp_repair` は `FJ_P3` のときだけ (`fj.rs:611`)。`contlp` は試作 | 弱い |
| Feasibility Pump | 伝播つきの丸め、内側の一般整数にも補助列を置く正確な L1 距離、ノルムで割って目的を混ぜる。循環すると FJ (最大 3 秒) → 10% を乱数で置き直す → 重みを 1/10 にして再出発。0-1 段と一般整数段の段階 FP (`local_search/feasibility_pump/feasibility_pump.cu`、`local_search.cu:678-758`) | FP 2.0 型 (`heuristics.rs:1101-1259`)。循環は 10 列の反転、2 回でだめなら終わり。暫定解が無いときだけ (`solver.rs:14622`) | 弱い (循環からの脱出・段階化・解の後の継続が無い) |
| 線分探索 | 2 点 (今の解と LP 解、または交叉の親) を結ぶ線分上の点を丸め、そこから FJ (`local_search/line_segment_search/line_segment_search.cu`) | `heur_ipm.rs:275` が LP 解と内点を結ぶ線上を丸める。暫定解と LP 解の線分は無い | 弱い |
| 伝播つき丸めの順と修復 | 「暗に食う余裕」Σ(a_ij / slack_i)² の大きい順にまとめて固定、2 候補の同時の伝播、矛盾したら WalkSAT 型の bounds repair (`local_search/rounding/constraint_prop.cu:117-288,1199-1260`、`bounds_repair.cu:384-460`) | `propagate_rounding` (`heuristics.rs:207-330`): 1 列ずつ、矛盾したら残りは丸めるだけ | 弱い |
| 根の近似 LP 解の早い利用 | PDLP の途中の解で丸め・FP・線分を先に始める | PDLP は `localmip/contlp.rs` の試作と λ の表 (`solver.rs:19193`) だけ | 無い |
| 解の集団 | 32 個。実行不能な解も重み付きで入れる。似た解 (一致する整数列の数で測る) を追い出して多様さを保つ (`diversity/population.cu:486-533`)。似たかの閾値は段の表 | `sol_pool` 10 個、実行可能解だけ、重複は完全一致だけ、スレッドごと (`heur_scip.rs:11-27`) | 弱い |
| 交叉 | 2 親の一致する整数列を固定し、bound prop・FP・線分・sub-MIP で解く。交叉法は UCB で選ぶ (`diversity/recombiners/`、`diversity/multi_armed_bandit.cu`) | Crossover (`heur_scip.rs:52-90`) は旧 6 本腕の ALNS (`ALNS=0`) だけ。既定の ALNS-CP の近傍は rins・random・graph の 3 本 (`alns_cp.rs:76`) | 既定では無い |
| LNS | CPU の FJ で直す ruin & repair。暫定解と自分の最良の食い違う列を先に崩す (`lns/cpufj.cuh:145-217`)。大きさは定数の式 | ALNS-CP: 難しさ d の適応と UCB は CP-SAT と同じで閾値なし (`alns_cp.rs:47-138`)。部分問題は必ず sub-MIP | 選び方は当方が上。FJ で直す安い LNS は無い |
| 作業者の組 | B&B はスレッド数 − 1 − LNS の数、LNS は 7 本以上で 1 本、構造ヒューリスティクスは 3 本以上 (`solver.cu:367-386,514`) | `heur_role_count` = スレッド数 × 0.25 (4 本以上、`solver.rs:5213-5218`) | どちらもスレッド数に依存。cuOpt の組み方は取り入れない |
| B&B とのやり取り | 双方向。木から来た解を集団の全員と交叉 (`diversity_manager.cu:786-845`) | 最良の解を共有 (`solver.rs:9659-9690`) | 共有は同等。来た解を交叉の種にするのは無い |

## 3. 取り入れる案と優先順位

どの案も、cuOpt の数値の閾値 (0.0003 以外の確率、2 秒・3 秒の予算、5 列・5 点・36・50・200 / 40、1.1 / 0.99、報酬 8、
スレッド数の段) は持ち込まない。予算は既存の手間 (tick・nnz 比例) で決め、適応は既存の `Adaptive` (成功・失敗) に任せる。

| 順 | 案 | 狙い | 見込み | 手間 | 足場 |
|---|---|---|---|---|---|
| 1 | **ALNS-CP に「交叉」の近傍を足す**。暫定解とプールの 1 解で値の違う整数列を先に外し、足りない分を乱数で埋める (数は今の ⌈d × 動ける列⌉)。rins の近傍の LP 解をプールの解に替えるだけ。d と UCB は今のまま | 整数だけの問題で改善が止まる型 (comp07-2idx・splice1k1・brazil3 など、cpsat 第 1 段) | 中〜高 | 小 | `alns_cp.rs:155-163`、`heur_scip.rs` の `sol_pool` |
| 2 | **直前の改善で変わった列を近傍の種にする**。前の暫定解と新しい暫定解の違う列を先に外す (cuOpt の guidance pool) | 同上。改善が続く向きを追う | 中 | 小 | `alns_cp.rs` の近傍の作り |
| 3 | **Local-MIP の再出発の時に、重みを残したまま違反の最良点へ戻す**のと、今の全部やり直しを交互に行う (再出発の間隔は今の 30 万手) | 実行可能解を見つけにくい純整数の問題 (bnatt400・ex9・ex10・turama など) | 中 | 小 | `localmip.rs:837-857` |
| 4 | **Local-MIP のスコアに robust bonus** (余裕が許容誤差を超えるかで ±w) を第 2 段の同点崩しとして入れる | 同上 | 中 | 小 | `localmip.rs:208-228` |
| 5 | **DDFW の寄付**: 違反行の +1 を、共有する列でつながる満たされた行 (重み > 1) 1 本から引く。下限は初期値 1 | 同上 | 中 | 小 | `localmip.rs:1149-1165` |
| 6 | **FP の循環で終わらず、最後の丸め点から FJ2 を回し、だめなら今の 10 列反転で再出発**。FJ の予算は今の nnz 比例 | 暫定解が無い問題の最初の解 | 中 | 小 | `heuristics.rs:1150-1167`、`fj.rs:340` |
| 7 | **暫定解と LP 解を結ぶ線分上の点を丸め、失敗した点から目的の打ち切りつきの FJ**。α の格子は `heur_ipm` のものを使う | 改善 (mixed も) | 中 | 小 | `heur_ipm.rs:275` |
| 8 | **FJ で直す安い LNS**: ALNS-CP の解き方に sub-MIP の代わりに `fj_search` を選べるようにし、成功・失敗で `Adaptive` を動かす。木の間も回る | hybrid の「LS が木の間に回らない」 | 中 | 中 | `heuristics.rs:1691`、`alns_cp.rs` |
| 9 | **伝播つき丸めの順を「暗に食う余裕」の大きい順にする** (min/max 活動度から、閾値なし) | 丸めの成功率 | 中 | 小 | `domain.rs:77`、`heuristics.rs:207` |
| 10 | プールを crowding 型にする (新しい解はハミング距離の最も近い解より良ければそれと入れ替え、でなければ最悪と入れ替え) | 交叉 (案 1) の親の多様さ | 中 | 小 | `heur_scip.rs:11-27` |
| 11 | Local-MIP の非零ごとのスコアの記録 (行の版番号つき)。結果は変えず速くする | LS の手数 | 中 | 中 | `localmip.rs:208` |
| 12 | FJ が実行可能になった直後に整数を固定した LP で連続列を磨くのを既定にする | mixed の解の質 | 中 | 小 | `fj.rs:611`、`localmip/contlp.rs` |
| 13 | 根の単体法が長引く大きな LP で、PDLP を別に回し、その近似解から FJ・丸めを先に始める (本数は固定、反復数で止める) | 大きな問題の最初の解 | 中 (大きな LP だけ) | 中 | `src/interior_point/pdlp.rs` |
| 14 | 矛盾したら固定した区間をずらす WalkSAT 型の修復 (bounds repair) | 丸めの成功率 | 中 | 中〜大 | `heuristics.rs:207-330` |
| 15 | 0-1 だけの問題向けの整数スコアの FJ、目的の無い 0-1 問題の CDCL | 実行可能性だけの 0-1 問題 | 中 (問題を選ぶ) | 大 | — |

- 1・2・10 は組 (交叉の近傍とその親のプール)。3・4・5 は Local-MIP の中の小さな直しの組。どちらの組も、P で既定と比べられる大きさで作れる。
- 決定性: 案 1・2・8 は ALNS-CP の中で回るので、今の ALNS-CP と同じ性質 (1 スレッドでは決定的、4 スレッドでは共有の状態の
  読み書きの順で揺れる) になる。新たにスレッド数で何かを決める所は作らない。
- cuOpt の FJ の 16 lane の役 (構造からの出発など) は、問題ごとに決め込まれた定数が多く、新しい閾値を置かない形では移せない。
  移すなら「仮想の lane の数を固定の K にし、手間の単位で順に回す」形になる (hybrid の 4.3 と同じ考え)。

## 4. ついでに見つけたこと

- `localmip.rs:704` の `ENOMOTO_MIP_LMIP_SWAP` は `env_def!(.., "1")` で**既定で有効**。cand1113 (analysis/cand1113_20261112) の
  候補の組で既定に入ったもの。ところが `localmip/swap.rs:1` と `localmip.rs:700` のコメントは「試作、既定では使わない」のままで、
  食い違っている (コメントが古い。動きは変えていない)。
- cuOpt の `diversity/population.cu:743-834` (似た解の閾値を調整する関数) と `local_search/lagrangian.cuh` は、どこからも呼ばれていない。
  → コメントを今の既定に合わせて直した (「既定で使う。`=0`・`off` で使わない」。動きは変えていない)。

## 5. 試作: 交叉の組 (案 1・2・10) と制約で選ぶ近傍 (2026-12-02、既定オフ)

### 5.1 作ったもの

ALNS-CP (`alns_cp.rs`) の UCB の腕を 3 本から 7 本 (`rins, random, graph, xo, guide, rnd_cst, graph_cst`) に広げた。
新しい腕は既定では選ばれず、腕の数が 3 本の既定の動き・`check_default` の結果は変わらない (全部一致、cargo test 433 通る)。

| 環境変数 | 文字 | 中身 |
|---|---|---|
| `ENOMOTO_MIP_ALNS_XO` | `c` | 腕 `xo` (案 1): プールから暫定解と整数部分の違う解を 1 つ選び、値の違う整数列を先に (混ぜて) 解放し、足りない分は残りの列から |
| | `g` | 腕 `guide` (案 10 の簡単な形): 相手を 1 つ前の暫定解にする (`alns_prev_inc`、暫定解の更新の直前に残す。再出発で捨てる) |
| | `p` | プールの crowding (案 2): 新しい解は、整数部分のハミング距離が最も近い解より良ければそれと入れ替え、そうでなければ今までどおり最悪と入れ替え |
| `ENOMOTO_MIP_ALNS_CST` | `r` | 腕 `rnd_cst` (CP-SAT の rnd_cst): 解放できる整数列を含む行を混ぜて順に取り、その行の列を解放 |
| | `g` | 腕 `graph_cst` (CP-SAT の graph_cst): 無作為の行から行と列を交互にたどる幅優先 (段ごとに混ぜる) |

解放する列の数は既存の腕と同じ難しさ d で決める。新しい閾値は置いていない。スレッド数にもよらない。
台本は `xo/run.py`、結果は `xo/res.jsonl` (1 回目) と `xo/res2.jsonl` (2 回目)。どちらも 60 秒・種 1・1T と 4T。
1 回目は合流前の版で def と cgp (`XO=cgp`)、2 回目は合流後の版 ec40bff3b に 4 題と `rg` (`CST=rg`) を足した。

### 5.2 結果

ALNS-CP が呼ばれた問題 (目的値。1 回目, 2 回目。最小化):

| 問題 | T | def | cgp | rg |
|---|---|---|---|---|
| brazil3 | 1 | 264, 267 | 267, 264 | 264 |
| brazil3 | 4 | 234, 256 | 237, 237 | 292 |
| neos-2657525-crna | 1 | 8.281, 8.281 | 8.281, 8.281 | 8.281 |
| neos-2657525-crna | 4 | 8.281, 8.067 | 8.067, **5.680** | 8.067 |
| rococoC10-001000 | 1 | 11570, 11570 | 11568, 11619 | 11630 |
| rococoC10-001000 | 4 | 11545, 11585 | 11599, 11603 | **11465** |
| comp07-2idx | 4 | 50, 70 | 74, 72 | 74 |

- どの設定も、既定の 2 回の幅 (同じ設定を 2 回回した違い) より外へ出ていない。目立つ 2 つの値 (crna 4T の cgp 5.680、rococo 4T の rg 11465) は、
  それぞれ 1 回きりの値。
  - crna の値は `guide` の腕の改善 1 回から。
  - rococo の値は既存の腕の改善からで、新しい腕の手柄ではない。
- 新しい腕は UCB に選ばれてはいる (2 回目の 4T で、`xo` は 9〜17 回、`guide` は 0〜18 回、`rnd_cst` は 4〜11 回、`graph_cst` は 0〜5 回)。
  - 改善を出したのは `xo` が rococo 1T で 1 回、`guide` が crna 4T で 1 回だけ。
  - `rnd_cst` と `graph_cst` の改善は 0 回。
- 1T でも、ALNS-CP が 0 回の問題で目的値が揺れることがある。例: turama 1T は cgp で解が無く、def は −34.7。mzzv11 1T も 1 回目で揺れた。
  - 時間で切る所 (根の切除平面・発見法の時間割り) の揺れによる。
  - `p` (crowding) はプールを読む他の発見法にも効くので、ALNS-CP が 0 回でも差が出うる。
- **改善で負けた問題の多くでは、60 秒の間に ALNS-CP が一度も呼ばれていない。**
  - 対象の問題: splice1k1、rail01、mzzv11、neos-3555904-turama、supportcase6、highschool1-aigio、nursesched-medium-hint03、comp07-2idx 1T (ex9 は早く最適)。
  - 原因: 根 (切除平面・再出発) で時間を使い切り、木に入らない (節点 0〜2)。
  - 近傍の選び方以前に、LNS の始まる時刻が CP-SAT との差になっている。CP-SAT は最初の解が出た直後から LNS を回す。

### 5.3 判断と次の候補

- 交叉の組・制約で選ぶ近傍は、今の小さな比べでは既定の揺れの中で、P に回す根拠はまだ無い。既定オフのまま残す。
- 先に効きそうなのは「最初の暫定解が出たら、根の処理の途中でも ALNS-CP (または同じ sub-MIP の LNS) を回す」こと。
  - 根の切除平面の回の合間に入れる形と、4T なら 1 本を LNS 専用に回す形が考えられる。
  - 後者はスレッド数で役を決めることになるので、前者を先に試すのがよい。
  - 新しい腕はこの土台ができてから比べ直す。
