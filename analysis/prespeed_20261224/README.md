# 前処理の重い段の無駄をなくす (2026-12-24、MEMLP = FWcm、HEAD5 の依頼)

縮約の結果を変えずに、前処理の重い所を速くする。回数を打ち切る決め打ちは足さない。moruya (INFEAS の analysis/infeas_20261224 から引き継ぎ) と、240 問 (rel240f と同じ) の重い問題。

- `census.py`: 前処理だけを回し (根の前で止める、1T・種 1・上限 600 秒)、段ごと・縮約の手順ごとの秒と、縮約の結果・ログの指紋を取る。`rank.py`: 重い問題の表。
- `stk.py`: perf の呼び出しの鎖の集計。

## 1. 二項等式の代入 (doubleton) と桁落ちの記録

neos-5157194-moruya の前処理 (根の前まで) 132.8 秒のうち 45.0 秒が doubleton だった。代入の列が入った行を書き換えるたびに、桁落ちした行の誤差の記録
(`rowerr::note`、`ENOMOTO_T_ROWERR`、2026-12-24 に既定) を、その行に入る代入の数だけ呼び、毎回、元の行と結果の行の全体から指紋と尺度を計り直していた
(行の長さ × 代入の数)。`ENOMOTO_T_ROWERR=0` なら doubleton は 0.6 秒。

直し: 行の全体を読む量は、ピボット行によらないので 1 行に 1 回だけ計る (`rowerr::Rewrite`)。元の行の誤差は、表に書いたら次の代入で引き直す。

| moruya (1T、直す前と後を 2 本並べて回した 1 回) | 前 | 後 |
|---|---|---|
| doubleton | 45.0 秒 | 2.0 秒 |
| 前処理全体 | 132.8 秒 | 89.5 秒 |
| 縮約の結果 (7 回分) とログの指紋 | 基準 | 同じ |

確かめ: 早く解ける 31 問の道筋の違い 0 (`res_path_p{0,2}.jsonl`)、check_default 一致、照合 (`ENOMOTO_LP_MEMLP_CHECK=1`: 使い回した値と計り直した値) 付きの fuzz 一式
(LP・MIP、1T・4T) は既知の種 76・121 のほか bad 0。単体テスト `rewrite_matches_recomputing_for_every_pivot` (代入ごとに計り直す式と、返り値も表も同じ)。

ほかの呼び手 (集約 `aggregator`・自由列の代入 `freevar`) は、1 行の書き換え 1 回につき 1 回だけ呼ぶ。書き換えも行の全体を読むので、手間の桁は変わらない (コードを読んで確かめた。余分な秒はまだ計っていない)。

## 2. 240 問の前処理の内訳

rel240f の記録には前処理の段ごとの秒がないので、1 節の直しを入れた版で前処理だけを回し直した (`res_p1.jsonl`、3 本並列なので秒は目安)。前処理が 20 秒以上か全体
(rel240f の 1T) の 1 割以上 (1 秒以上) の問題は 55 問で、前処理の秒の和は 1502 秒 (表の出た 231 問の和は 2173 秒)。問題ごとの表は `rank.py res_p1.jsonl`。

| 段 (55 問の秒の和、入れ子は重なる) | 秒 |
|---|---|
| probe (プロービングと列挙) | 535 |
| reduce (縮約) | 104 |
| sym (対称性) | 101 |
| fj_early | 80 |
| clqext (クリーク行の拡張) | 58 |
| qprobe | 33 |
| coef_merge | 31 |

どの段にも入らない時間が多い (3 節で埋める)。

## 3. 段の印の外の時間 (perf)

前処理が 20 秒以上の 30 問 (1713.9 秒) を perf (cpu-clock、フレームポインタ付き) で採り、`part.py` で親の関数の直下の呼び先に重なりなく分けた。

| `solve_problem_inner` の直下 | 秒 | | `presolve_mip_depth` の直下 | 秒 |
|---|---|---|---|---|
| presolve_mip | 1089.7 | | probe (プロービングと列挙) | 576.7 |
| add_symmetry_rows | 102.2 | | prelcg::round | 274.9 |
| 根の前の FJ | 97.3 | | run_extended (縮約) | 104.8 |
| extend_clique_rows | 73.9 | | presolve_vbclq_e (VB01) | 75.6 |
| solver::solve (roi5alpha 43) | 46.4 | | pre_staged の閉包 | 33.3 |
| sympre | 39.4 | | dominated_binary_fixings | 20.9 |
| mcf::extract | 23.0 | | merge_parallel_rows | 16.1 |
| 自前 (ROWDOM、ほぼ temuka) | 21.7 | | vblift::lift | 14.3 |

印の外の大きい所は prelcg::round と VB01、FJ、mcf、ROWDOM。関数の自前の秒では伝播 (`propagate_impl` 338.5・`update_activity_mark` 269.7) が最大で、
呼び手は LCG 268.1、列挙 `enumerate_rows` 215.3、pre_staged 22.7、conflict_pool 14.0、VB01 の固定 13.6、orbpp_reprobe 13.3。
伝播の本体は MEMTREE の受け持ち、呼び手の側はこちら。ほかに `ticks::total_quiet` 27.5 秒、衝突解析 `analyze_multi_bumps` 32.9 秒 (衝突ごとに O(2n) の配列)。

## 4. 無駄 3 か所

- **列の探りの塊ごとの O(n)** (`lcg::Engine::probe_sweep`): 列を 256 本ずつの塊で呼ぶたびに、印の配列・x_j=1 側の境界の配列を作り直し、終わりに根の境界を丸ごと写していた。
  配列を使い回し、根の境界は変わった列だけ直す (`ProbeScratch`)。supportcase19 の probe が 36.2 → 3.7 秒。
- **LCG の伝播の止めの判定** (`ticks::PropGate`): 予算の見張りが伝播の 1 手ごとに手間の合計を読んでいた。伝播の数えの増えが予算の残りの半分に届くまで読まない。止まる場所は同じ
  (debug_assert と `ENOMOTO_LP_MEMLP_CHECK=1` の照合つき)。
- **行の支配** (`rowdominance::find_dominated_sides`): 全列が l <= 0 <= u の行の組は、途中の和が右辺を越えたらもう戻らないので、そこで打ち切る。temuka の ROWDOM が 10.5 → 1.05 秒。

確かめ (b3 = 直す前の先端 99d63a7539、p3 = 直した後):

- 早く解ける 31 問の道筋の違い 0 (`res_path_{b3,p3}.jsonl`)、check_default 一致、照合付きの fuzz 一式は既知の種 76・121 のほか bad 0。
- 重い 30 問 (`res_h_{b3,p3}.jsonl`): その 1 回ずつでは縮約の指紋が全部同じ。ログは waihi と roi5alpha10n8 だけ違った。VB01 のサブ MIP が秒の上限 (時間の上限の 5%) で切れる所の揺れで、
  b3 どうしを 4 回回しても違う (waihi は縮約の指紋も 2 通り以上に分かれる。p3 では b3 の 5 回に出なかった指紋が 4 回中 2 回出た)。VB01 を外す (`ENOMOTO_MIP_VBCLQ=0`) と、
  2 問とも b3・p3 の 2 回ずつ、ログも指紋も全部同じ。
- 命令数 (`ir_b3_p3.txt`、前処理だけ、cachegrind): 6 問とも減り、0.958〜0.999 倍 (savsched1 0.958、cuanza 0.959、rail01 0.969、ex9 0.982、square41 0.998、piperout-27 0.999)。

| 前処理の秒 (1 本ずつ交互 5 回の中央値、`sec_b3_p3.txt`・`sec2_b3_p3.txt`) | 前 | 後 | 比 |
|---|---|---|---|
| supportcase19 | 82.3 | 47.3 | 0.57 |
| neos-2075418-temuka | 72.3 | 54.4 | 0.75 |
| neos-3402454-bohle | 129.2 | 120.0 | 0.93 |
| neos-5114902-kasavu | 92.0 | 92.7 | 1.01 |
| ns1760995 | 230.9 | 239.4 | 1.04 |
| neos-5104907-jarama | 62.7 | 66.2 | 1.06 |

下の 3 問は、重い 30 問を 3 並列で回したときに遅く見えたので計り直したもの。差は走りごとの揺れ (同じ版で 60 秒が 72 秒になる) の内で、この 3 問の命令数は計っていない。
