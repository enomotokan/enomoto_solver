# LCGPRIMAL: 暫定解がまだない間、LCG を解探しに回す (2026-12-11、親の依頼・利用者の承認)

印は `ENOMOTO_MIP_LCGPRIMAL` (既定は切)。文字ごとに腕を入れる。

## 0. ねらい

- rel240c の 4T・600 秒で解が 1 つも出ない 19 問の多くは、時間割・勤務表の型 (highschool1-aigio・physiciansched3-3・triptim1・
  gfd-schedulen180f7d50m30k18・nursesched-medium-hint03 など)。この型は LCG 型の解き手が得意で、MIP のヒューリスティクスが苦手。
- 暫定解がない間 (閾値でなく状態で切り替える)、LCG の専用スレッド (`LCGTHREAD`、4T) と 1T の取り分 (`LCGBANK`) を解探しの役に回す。
  最初の解が出たら今の証明の役に戻る。
- 腕 (親の依頼の順):
  1. `p`: 値の選び方を解探し向きにし (LP 解から始め、矛盾までの一番長い記録の値に戻す)、解探しの伸びを LCG の成果に数える。
  2. 仮定と矛盾の核: FJ・Local-MIP の割り当て (違反の少ないもの) のうち、違反のある行に関わらない列の値を LCG に仮定として与えて解き、
     矛盾したら核 (矛盾に関わった仮定の組) だけを外して解き直す。
  3. FJ・Local-MIP と LCG を交互に回す: 一部の値を仮定にして LCG の伝播で縮め、縮んだ問題を FJ・Local-MIP にもう一度解かせる。
     LCG の矛盾から学んだ節を持ち越す (FJ・Local-MIP にも重み付きの制約として足せるなら足す)。4T では前処理と並行にも置く。

## 1. 今の形 (コードで確かめた)

- 暫定解がない間は打ち切り値が +∞ なので、LCG が学ぶ節は打ち切り値に頼らない (目的の伝播を使わない) = 大域的に正しい (Global)。
- LCG の好む値 (phase) の初めは、暫定解がなければ根の LP の解 (`Solver::lcg_phase`)。決定は `round(phase)` を当て、後戻りで外した
  固定の値を覚える (phase saving)。再スタート (Luby × 100 衝突) でも phase は残す。
- 時間の取り分:
  - 1T (`LCGBANK` の既定 `pieqo`): 腕ごとの成果 / 秒で配る。LCG の成果は開いたノードの重みの減り (LCG の 1 回の前後と、木の窓で LCG の節が
    効いた分)。解を見つけたことは成果に数えない。
  - 4T (`LCGTHREAD` の既定 `efizow`): LCG と木の役を効率 (成果 / 秒) で入れ替える。LCG の成果は 0 番のスレッドのノードで LCG の節が効いた
    重みの減り。解は数えない。
- 解は `Host::on_solution` で木に渡し、木の側で元の問題に対して確かめてから暫定解にする (`try_incumbent`)。

## 2. 腕 1 (`p`)

- 探索役 ([`src/mip/lcg.rs`] の `Engine::set_primal`): 打ち切り値がない間、
  - 矛盾した時点の記録 (写しの始めからの境界の変更) がそれまでで一番長ければ、そのとき固定されていた整数列の値を覚える (CaDiCaL の
    target phase の形)。
  - 再スタートのたびに、整数列の phase を覚えた値に戻す。覚えた値の初めは、探索役の phase の初め (LP 解)。
  - 「矛盾なく決めきれた整数列の割合の最大」(覚えた時点の、固定された整数列の数 / 整数列の数) を `primal_frac` に持つ。解が出たら 1。
- 成果: 暫定解がない間の `primal_frac` の伸びを LCG の成果に足す (1T は `LCGBANK` の LCG の腕の窓の成果、4T は LCG の役の成果)。
  空間を除いた割合 (0〜1) の今の成果と同じ桁 (0〜1) で、閾値は置かない。暫定解が出たら伸びは数えず、値の選び方も今の形に戻る。
- 新しい閾値・回数は置かない (再スタートの間隔・活動度は今の LCG のまま)。

## 3. 腕 2 (`b`)・腕 3 (`c`) ([`src/mip/lcgprimal.rs`] の `Ar`)

- 1 回 (`Ar::step`):
  1. FJ2 を今の境界で回す (FJ2 に足した口 `FJ_KEEP_LEAST` で、解がなければ違反の行の数が最も少なかった点 x を残す。口を立てないときの FJ2 の道筋は変えない)。解が出ればそれを返す。
  2. x で違反している行 (相対 1e-6) の列を除き、整数列から仮定を作る。
     - 腕 2: 残りの全部を x の値に。
     - 腕 3 (RINS・RENS をまねる、利用者の指示): LP 解があれば x と LP 解が一致する列 (RINS 型) を先に、LP 解で整数の列 (RENS 型、値は LP 解) を後に。
       LP 解がなければ、境界を変えてから出た FJ の点の全部で値が一致する列 (crossover 型)。
     - `n` (HEAD5 の案、`b`・`c` と組む): 仮定を違反の行の近く (違反の行の列と行を共にする列) に絞る。
  3. 仮定を LCG に与える (`Engine::solve_under`)。手間の上限はこの回の FJ が使った手間。矛盾したら核 (矛盾に関わった仮定) の列の仮定を外して解き直す。
     核が空で打ち切り値に頼らなければ問題は実行不能 (閉じる)。腕 3 では LCG は仮定を全部置いて伝播したところで止める (`Engine::set_assume_only`、自由な決定はしない)。
  4. 腕 3: 仮定の下で伝播して締まった境界 (`Engine::take_under_bounds`) で FJ の境界を締め、次の FJ は x から始める (縮んだ問題を FJ にもう一度解かせる)。
     違反の行の数が前の回より減らなければ、境界を問題の始めに戻す。
- 置き場所: 4T は LCG の専用スレッド (`LCGTHREAD`) の区切り、1T は取り分 (`LCGBANK`) の LCG の回。暫定解がない間だけ。
  - 区切り (回) ごとに、今の探索と `Ar` の回のどちらを使うかを成果 ÷ 秒で選ぶ (`Pick`。LCGBANK の効率の比べと同じ形)。成果はどちらも解への近さの伸び (0〜1、解で 1):
    探索は矛盾なく決めきれた整数列の割合の最大 (`Engine::primal_frac`、`set_track_frac` で値の選び方を変えずに数える)、回は満たした行の割合の最大 (`Ar::best_frac`)。
    腕ごとの始めの測り (0 から最初の値へ) は伸びに数えない。成果 0 の腕は、もう一方の秒が最後に試したときの 2 倍に届いたら試し直す。
  - 最初の形 (回が区切りを全部取る) では、4T で既定なら出る解が出なくなった (7 節の試し 2)。
- 新しい閾値は置かない (許容 1e-6 は行の判定と LP 解の整数の判定)。
- 直し (push の前の確かめで見つけた): 4T でも LCG の専用スレッドが立たない小さな問題は 1T の `LCGBANK` の道に入る。そこで `Ar` の回のループが、
  1 回ごとの用意を手間に数えず、壁時計の安全網もなかった。そのため、手間をほとんど数えない回が抜けずに続いた (pc 4T の cargo test で
  `know_col_map_drops_merged_columns` が止まらない)。今の探索の続きのループと同じく、1 回ごとに用意 (列 + 非零) を手間に足し、呼び出し全体を
  手間の予算の 10 倍の秒で打ち切る形にした。直した後、pc 4T の cargo test は 516 本通った。

## 4. 出どころ「heur」の節 (HEAD5 経由の利用者の取り決め、LCGPRIMAL・SUBLCG・CLAUSELEN の共通の口)

- 形: `conflict_pool::HeurClauses { cl, lbd, u, who }`。`u` は正しさの札 (+∞ = Global、有限 = Below(u)、定数項を除く)。
  - 仮定の下で学んだ節 (`solve_under`) は、仮定を決定として置いた解析で仮定の否定を文字に含むので、それだけで Global (「仮定の否定 ∨ 学んだ節」の形)。
  - 打ち切り値の下で学んだ節は Below(打ち切り値)。腕 2・3 は暫定解がない間だけ回るので、打ち切り値に頼らない (Global)。
- 口: 木のスレッドから `Solver::give_heur_clauses(h)`、別のスレッドから `lcgthread::Shared::push_heur(h)` (0 番のスレッドが LCG の節の取り込みと同じ区切りで入れる)。
  Below(u) は今の刈りの上限が u 以下のときだけ使う (`knowscope::keep` と同じ決まり)。
- 印: 節のプールの `mark_heur` (LCG の印 `mark_lcg` とは別。LCG の配分の数え `lcg_stats` に入らない)。`heur_stats` = [矛盾に使われた回数, 締めに使われた回数, 入れた数]。
  求解の終わりの `MIP: HEURCLAUSE (tid ..)` の行。数えるためだけで道筋は変えない。
- LCGPRIMAL の腕 2・3 の節は、4T は `push_heur`、1T は `lcg_engine_run_under` の印を heur にして (`lcg_heur_mark`) 入れる。

## 5. 解の出どころの札 (診断)

- `new incumbent ... [tree (LCG thread)]` (LCG の専用スレッドの解)、`[tree (LCG)]` (1T の取り分の LCG の解)、`[tree (LCGPRIMAL)]` (1T の `Ar` の回の解)。
  診断専用の札 `INCSRC_TAG` を使い、動きに効く `heur_label` は変えない。

## 6. 計測 (`run.py`)

- `python analysis/lcgprimal_20261211/run.py 名前 腕,... 種,... 問題の組 [秒]`。腕は `def`・`p`・`b`・`c`・`pc`・`bn`・`cn` に `_t1`/`_t4`。問題の組は `primalset`・`shard0`〜`shard3` (`shards_primalset.json`、56 問を 4 つ)・`p58`・問題名の並び。
- 結果は `res_<名前>.jsonl` (primalset の summ.py と同じ形、`lcgp` に LCGPRIMAL の集計の行)。OPENBLAS_NUM_THREADS=1、ENOMOTO_MIP_TRACE_INC=1、ENOMOTO_MIP_LOG=1。

## 7. 試し (種 1、120 秒、解の出にくい 3 問)

| 問題 | def 1T | p 1T | def 4T | p 4T |
|---|---|---|---|---|
| highschool1-aigio | 解なし | 40393 (119.95 秒) | 35183 (32.1 秒) | 36823 (29.7 秒) |
| physiciansched3-3 | 解なし | 解なし | 3562315 (85.7 秒) | 3444117 (83.7 秒) |
| triptim1 | 解なし | 解なし | 解なし | 解なし (LCG は整数列の 69% まで矛盾なく決めた) |

- 試し 2 (腕 2・3 が暫定解のない間の区切りを全部取る形): 4T で highschool1-aigio・physiciansched3-3 とも解なし (既定は解あり)。回からの解は 0、核で外す回が多い (1 回の核が数百列)。
- 試し 3 (`Pick` で選ぶ形): 4T で highschool1-aigio は b 25.1 秒・c 43.4 秒、physiciansched3-3 は b 95.2 秒・c 解なし、triptim1 は両方解なし。回からの解は 0。1T はどれも解なし。

## 8. 腕 4 (`r`、RUINLM: 暫定解を壊して直す。HEAD5 の依頼・利用者の承認) ([`src/mip/lcgprimal.rs`] の `Ruin`)

Hexaly の ruin-and-recreate をまねる。暫定解がある間だけ動く。今の LCG の探索は置き換えず、LCG の取り分の中で今の探索と並べて成果 ÷ 秒で選ぶ
(`Pick`、腕 2・3 と同じ形: まだ試していない方を先に、成果 0 の方は待ちを倍々にして試し直す)。

- 置き場: 1T は `LCGBANK` の LCG の腕の 1 回 (`hybrid_lcg_run_tk`) を、今の探索と腕 4 の回のどちらに使うか。4T は LCG の専用スレッド
  (`LCGTHREAD`) の区切りを同じく選ぶ。腕 4 の成果は LCG の側の成果に足す (1T は `LCGBANK` の e_pl、4T は役の比べの p_lcg。腕 1 の伸びと同じ道)。
- 1 回の流れ:
  1. 壊す: 暫定解 x* の整数列の一部 D を自由にする。壊し方は 乱数 (動ける整数列から一様)・行の塊 (乱数の行から行と列を交互に幅優先)・
     目的への寄与 (|c_j| × (x*_j − 境界の良い側) に比例、目的が 0 なら使わない)。|D| = ⌈動ける整数列の数 / 2^k⌉、k = 1〜⌈log2 動ける整数列の数⌉。
  2. 直す (Local-MIP): D 以外の整数列を x* に固め、x* から目的の行を暫定解より刻み 1 つ良い値に締めて回す (`seed_outside`)。
  3. 直せなければ LCG: D 以外の整数列を x* の値に置く仮定で、打ち切り値 (暫定解) の下で解く。仮定を全部満たす解は暫定解より良い。
     矛盾すれば核 (仮定の部分集合) が「この近傍に良い解がない」の証明。核と学んだ節は出どころ「heur」(`who: "RUINLM"`、Below(U)) で木へ。
     核が空なら打ち切り値より良い解はない (閉じた)。
- 選び: 壊し方・壊す数 (k)・直し方 (Local-MIP の後に LCG (手間は半分ずつ)、Local-MIP だけ、LCG だけ) を、それぞれ成果 ÷ 手間の Thompson 抽出で
  (θ ~ Beta(成果の和 + 1, 回数 − 成果の和 + 1) ÷ 1 回の手間の平均。まだ引いていない腕を先に。閾値なし)。
- 成果 (腕 4 と今の探索で同じ物差し): 暫定解の改善の相対の量 |z − z'| / max(|z|, |z'|) (定数項を除く) + 新しく出した節の重み
  ((1/2)^長さ、同じ節は 1 度だけ)。Thompson の 1 回の成果は 1 まで。
- 記録 (`ENOMOTO_MIP_LOG`): `MIP: RUINLM (1T share, tid ..)` / `MIP: RUINLM (LCG thread)` の行に、回・Local-MIP の解・LCG の解・核・
  壊し方と直し方ごとの解/回・壊す数ごとの回と、`pick search … rounds …` (今の探索と腕 4 の秒、問題ごとの時間の割合)。1T の解は札 `RUINLM`
  (`run.py` の `result.incsrc`)。4T の解は LCG のスレッドの解として木に渡るので札は「LCG thread」、腕 4 の行の解の数で数える。
- 動作確認 (beasleyC3、60 秒、種 1): 1T は最適 754 (腕 4 は 1 回)、4T は最適 754 (腕 4 は 13 回、LCG の解 1、核 10。時間は探索 11.1 秒 対 腕 4 1.18 秒)。
- 誤答と直し (fuzz で見つけた、試作の形だけ): pcr の 1T の fuzz_objint で 5 件の誤答があった (種 827・907・5020・5854 ほか。最適より悪い値を最適と答えた)。
  - 切り分け: `ENOMOTO_MIP_LCGGIVE` の n (学んだ節を渡さない)・c (閉じたを渡さない) では直らない。腕 4 の核を渡さない形 (診断
    `ENOMOTO_MIP_RUINLM_DIAG=k`) で直る。
  - 原因: LCG の探索役は、LP で確かめられない葉の枝を、ノードの中だけで正しい節で諦める (tainted、探索役を作り直すまで続く)。
    仮定つきの解析の核はその節に頼りうるので、正しい節にならない。今の LCG の探索は、tainted なら閉じず、学んだ節を外に出さない。
    核の扱いには、この確かめがなかった。
  - 腕 2・3 (8d384971d で push 済み) にも同じ穴がある: 核が空で打ち切り値に頼らなければ「実行不能」として閉じる。fuzz では出ていない。
  - 直し: 仮定つきの LCG を呼ぶ 4 か所 (1T・4T × 腕 2・3・腕 4) で、探索役が tainted なら矛盾 (核) を予算切れとして扱う
    (`lcgprimal::untaint`)。直した後、誤答の 4 種はどれも正しい値になった。
- 診断: `ENOMOTO_MIP_LCGPRIMAL_DIAG` で、腕 4 の LCG の 1 回ごとの結果 (壊し方・数・直し方・仮定の数・核) を出す。
  `ENOMOTO_MIP_RUINLM_DIAG` に `k` を含めると、1T で核を木に渡さない (切り分け用)。
- 直した後の確かめ: fuzz の一式 (対称 2 本・rcbig・comboharm の 7 本 (fuzz_objint 2 本を含む)・cargo test) を、pcr・b・c・r のそれぞれ 1T・4T で
  回し、どれも誤答 0 (refbad 1 は HiGHS 側の誤り)、cargo test 521 本が通った。check_default は全部一致 (既定の道筋は基準と同じ)。

## 9. 腕 4 の足し: 研磨 (`o`、利用者の案) と、壊し方の塊の軸 A・B (`a`、Gzxc の案)。どちらも `r` と使う、既定は切

- `o` (研磨): 直した解 (Local-MIP か LCG の解) の整数列を固め、連続列の LP を元の目的で解く (`polish_in_problem`、HIGHSFIX の受け取りの研磨と
  同じ関数。研磨した解は、今の解と同じ口 (1T は `try_incumbent`、4T は LCG のスレッドの解として木の `try_incumbent`) を通るので、受け取りの確かめ
  (ORIGCHK など) も同じ)。連続列のない問題では回さない。
  - 研磨するかの選び: 研磨の腕 θ_p ~ Beta(研磨の改善の和 + 1, 研磨の回 − 改善の和 + 1) ÷ 研磨の 1 回の手間 (LP の手間を含む) と、回の全体の
    θ_r ~ Beta(回の成果の和 + 1, …) ÷ 回の 1 回の手間を比べ、θ_p ≥ θ_r なら研磨する (まだ研磨していなければ研磨する)。閾値なし。
  - 記録: `MIP: RUINLM` の行の `polish 回 (improved 良くなった回, rel gain 改善の相対の量の和, 秒)`。
- `a` (塊の軸): BLOCKLNS の `Blocks::detect` (0-1 の列で係数のそろった Σ = 1 の行 = 事象、packing・cardinality の行 = 資源) を問題ごとに 1 回作り、
  壊し方に 軸 A (事象の塊から同じ事象を共有する塊へ) と 軸 B (資源の行の連結成分) を足す (`Blocks::grow`)。軸が使えない (塊が 2 つ未満)
  問題では選ばない (今と同じ動き)。BLOCKLNS の段 A では、gfd-schedulen180f7d50m30k18・nursesched-medium-hint03 の解はすべて軸 A から出た
  (Gzxc、blocklns_20261211 の README 5 節)。
- 動作確認 (rao、60〜120 秒): beasleyC3 4T で研磨 1 回 (改善なし)、最適 754。academictimetablesmall では腕 4 の回が少なく (4T で 1 回)、軸は選ばれず。
  軸の口は単体のテスト (`blocklns::tests::grow_collects_whole_blocks`) で確かめた。
- 計測の印: `run.py` に `ro`・`ra`・`rao` (_t1/_t4)。

## 10. 腕 1〜3 の計測 (8d384971d、4T、種 1、600 秒、primalset の shard) の途中まで

- s0 (FMc3、ba9d4e7ac): 56 行、crash 0、最適値の食い違い・実行不能の取り違えなし。解けたのは neos-4413714-turia の def (472 秒)・b (431 秒) だけ。
  時間切れの暫定解 (最小化、def / p / c / b) の主なもの: highschool1-aigio 50464 / 46425 / 52473 / 51258、academictimetablesmall 265 / 17 / 249 / 669、
  irish-electricity 6153968 / 5519363 / 5585420 / 6690989、rail01 −28.34 / −12.72 / −23.65 / −19.31、splice1k1 −181 / −181 / −308 / −181。
  600 秒より前に time_limit で終わった回 (splice1k1 の 4 腕 325〜337 秒、turia の c 234 秒) は RSS 7〜9 GB で、メモリの上限の見込み (未確認)。
- s1 (GMNf、0ef9f49a0): 56 行すべて time_limit、crash 0。b が良い: physiciansched3-3・rail02・waihi・map16715-04。c が良い: markshare2・puriri・
  proteindesign121hz512p9。def が良い: ns1644855 (c・b は解なし)・roi5alpha10n8・kakapo (c は大きく劣る)。proteindesign121hz512p9 は 4 腕とも
  240〜390 秒で終わり RSS 約 7.0 GB (メモリの上限の見込み)。
- s2・s3 と腕 4 (r<k>: def2_t4・r_t4) は計測中。まとめは全部そろってから (summ.py の表)。

## 11. 計測の後の作り替えの設計 (HEAD5 経由の利用者の承認。作るのは腕 4 の計測の後)

### 組み込む場所
- 解を改善する部品 (ALNS・RINS/RENS・SUBLCG の軽い腕 (FK7C)・RUINLM (研磨を含む)) を 1 つの配分にまとめ、「暫定解の改善 ÷ 手間」の Thompson
  抽出で時間を回す。今の部品ごとの頻度 (ALNS は 50 ノードごと、RINS/RENS は 1 回ほど) は、この配分に置き換える。
- 4T: ヒューリスティクス役のスレッドの中に置く。普通の LCG のスレッドは証明と閉じの知らせに専念させる (腕 4 を LCG のスレッドから外す)。
- 1T: 木の中の大近傍探索の取り分の中に置く。
- 配分の口は EwwjY が持つ (`trait Improver { fn step(&mut self, ctx, budget) -> (改善, 節, 手間) }` のような形)。FK7C の SUBLCG の軽い腕は、
  この口に差せる形にする。

### 止める基準 (決め打ちのしきい値なし)
1. 全体の配分: 改善の部品の「主 gap の縮み ÷ 手間」と、木の「双対 gap の縮み ÷ 手間」を同じ gap の単位で比べて時間を分ける。新しい暫定解が
   来たら見込みを戻す (改善の部品の事後を事前に戻す)。
2. 1 回ごと: LCG が近傍に良い解がないと示したら (核) 打ち切り、節を残して壊す量を増やす。改善したら壊す量を戻す (CP-SAT の
   `AdaptiveParameterValue` と同じ向き。今の腕 4 の壊す数の Thompson はこれに置き換える)。
3. 完全に止めるのは gap が 0 のときだけ。
4. 成果の記録は古いものほど軽く数える (割り引き。割り引きの率は決め打ちにせず、新しい暫定解ごとに見込みを戻す形と合わせて決める)。

### 確かめと計測
- fuzz の一式 (fuzz_objint を含む)・check_default・cargo test、1T・4T。
- 計測は今の 4 台で、P58 と primalset の def と比べる。部品ごとの時間の割合・改善の数・出どころを記録する。
- 9 節の確かめ: rao の 1T・4T で fuzz の一式 (fuzz_objint を含む) が誤答 0、cargo test 522 本 (軸の口のテストを含む) が通った。check_default は全部一致。

### 11 節への注文 (FK7C・Fd1i、2026-12-12)
- FK7C: 近傍の決め方 (RINS・RENS・ALNS・壊す) と近傍の解き方 (LCG の伝播 → FJ・Local-MIP、LCG → 部分 MIP、LCG → Local-MIP) を分ける。
  step の ctx に固定 (列, 下限, 上限) の並びと暫定解を入れる。返す値に「近傍に良い解なし」の印 (tainted なら立てない) と出した解を足す。
  LCG の探索役 (根の定義域から作り、tainted なら作り直す) は配分の側で 1 つ持ち、腕どうしで持ち回す。
- Fd1i: 「固定 → LCG の伝播 → 締めた範囲で FJ か Local-MIP」の共通の部品 `src/mip/proprepair.rs` (`Ask`・`Prop`・`Out`、`propagate`・`repair`) を
  作る。核は untaint の規則どおり。これを「解き方」の 1 つとして差す。RUINLM の直し方にも「伝播 → LM」「伝播 → FJ」を足す。

## 12. 腕 4 の計測 (r<k>: def2_t4・r_t4、ba9d4e7ac、4T、種 1、600 秒) の途中まで
- r0 (FMc3、c4051a9da): crash 0、食い違い・取り違えなし。r だけが neos-4413714-turia を 452 秒で解いた (45.37、s0 と一致。def2 は 191 秒で
  time_limit、RSS 10.9 GB)。時間切れの暫定解は r が良い 5 問 (highschool1-aigio 46418 → 36823、rail01 −20.07 → −29.08、jarama 1099 → 1068、
  academictimetablesmall 296 → 239)、悪い 4 問 (toguru・s100・atlanta-ip・map10)、同じ 3 問。
- r1 (GMNf、d2ef01a94): 28 行すべて time_limit、crash 0。r が良い 4 問 (rail02 −77.8 → −94.7、puriri、roi5alpha10n8 −33.33 → −37.53、
  proteindesign122trx11p8)、悪い 7 問 (kakapo 4158 → 7047 が大きい。physiciansched3-3・markshare2・waihi・map16715-04・nattai・proteindesign121hz512p9)、同じ 1 問。
- ro_t4・rao_t4 (779620ba5) と r2・r3 は計測中。

## 13. 腕 4 の直し方に「伝播 → Local-MIP」「伝播 → FJ」を足す (印 `g`、HEAD5 の依頼・利用者の承認、既定は切) ([`src/mip/proprepair.rs`])

### 共通の部品 `proprepair` (FK7C・EwwjY と口を合わせた)
- 入力 `Ask { lo, up, fix, free, u, start }`。
  - `fix` は締める列と範囲 (列, 下限, 上限)。下限が大域の下限より上なら x ≥ 下限、上限が大域の上限より下なら x ≤ 上限を LCG の仮定にする。
    値に固定するなら下限 = 上限。範囲は大域の境界に収め、整数の列は内側に丸める。範囲が空なら LCG を呼ばずに Budget (FK7C の依頼)。
  - `free` は FJ・Local-MIP が動かす列。`fix` にも `free` にもない列は出発点 `start` の値に固める。
  - `u` は打ち切り値で、元の目的値 (定数項 `p.offset` を含む)。LCG の `Host::limit` と `HeurClauses.u` は定数項を除いた値なので、突き合わせる
    ときは呼ぶ側で `p.offset` を引く (EwwjY の依頼)。
- 流れ (`repair`):
  1. 伝播: 仮定を呼ぶ側の LCG の探索役に置き、`set_assume_only(true)` で伝播の固定点で止める。矛盾なら核 (`Prop::Core`、U の下で正しい節)。
     核が空なら `Prop::Closed`。探索役が tainted なら `untaint` で Budget にして核を使わない。矛盾しなければ締まった境界 (`take_under_bounds`、
     `Prop::Bounds`)。
  2. 直す: 締めた範囲で、目的を U より刻み 1 つ良くして、Local-MIP (`seed_outside`) か FJ (目的の行を足した問題、手間で止める) を回す。
     返す解は元の問題で実行可能かつ U より良いものだけ。
- 核が出ても口の中で列を外して繰り返すことはしない (FK7C の依頼。核の扱いは呼ぶ側)。`Out.ticks` は伝播と FJ・LM を合わせた呼び出し全体の手間。
- 新しい閾値・回数は置かない。全体の手間 `work` のうち、伝播で使った残り (少なくとも半分) を直しに回す。

### RUINLM への組み込み
- 直し方の腕を 3 → 5 にする: `LM+LCG`・`LM`・`LCG`・`P>LM`・`P>FJ`。印 `g` があるときだけ後ろの 2 つを選べる。選び方は今の腕と同じ「改善 ÷ 手間」の
  Thompson 抽出。
- `P>*` では、壊さなかった整数の列を今の値に固定し (`fix`)、壊した列と連続の列を `free` にする。核は今の LCG の腕と同じく節として足し、
  壊す量の扱いも同じ。
- 状態の行に `prop rounds N (solutions S, tightened cols T)` を足した。
- 1T (`solver.rs`)・4T (`lcgthread.rs`) の LCG の口に「伝播だけか」の引数を足した。

### 確かめ
- 1e9365d9a (fix は値): beasleyC3 の 1T・4T 60 秒でどちらも最適 754。fuzz の一式 (`fuzz_g.sh rg`、1T・4T) で誤答 0
  (tiny の refbad 1 は種 134 の HiGHS 側の誤り)。cargo test 525 本通過、check_default は全部一致。
- 1223e2767 (fix を範囲に): fuzz の一式 (`fuzz_g.sh rg`、1T・4T) で誤答 0 (tiny の refbad 1 は同じ種 134)。cargo test 525 本通過 (proprepair の
  単体のテスト 3 本に範囲の丸め・空の範囲の確かめを足した)、check_default は全部一致。8 問の比べは fix が値のときの 1e9365d9a のもの
  (RUINLM は値に固定するので動きは同じ)。

### r と rg の比べ (1e9365d9a、4T、種 1、600 秒、`res_g12.jsonl`)

16 行すべて time_limit、crash 0。最小化。

| 問題 | r の暫定解 | rg の暫定解 | rg の腕 4 の回数 | rg の伝播の回数 (解 / 締まった列) |
|---|---|---|---|---|
| highschool1-aigio | 48547 | 48710 | 1 | 0 |
| academictimetablesmall | 1298 | 1276 | 1 | 0 |
| rail01 | −25.19 | −33.54 | 6 | 2 (0 / 0) |
| rail02 | −83.09 | −86.67 | 1 | 0 |
| physiciansched3-3 | 3392808 | 3213076 | 530 | 322 (14 / 334970) |
| irish-electricity | 5679134 | 6144637 | 0 | 0 |
| splice1k1 | −201 | −181 | 84 | 25 (0 / 0) |
| neos-5104907-jarama | 解なし | 解なし | 0 | 0 |

- 新しい腕がはっきり効いたのは physiciansched3-3 だけ。腕 4 が 530 回回り (r は 1 回)、伝播の腕が 322 回で解 14 個を出し、暫定解は 5.3% 良い。
- ほかの 6 問では伝播の腕は 0〜25 回で解を出していない。暫定解の差 (rail01 は rg が良い、irish-electricity・splice1k1 は r が良い) は、
  4T のスレッドの時の揺れと、腕 4 が回り始めるまでの差 (irish-electricity の rg では腕 4 が 0 回) によるものと見る。
- splice1k1・rail01 の伝播の回は締まった列が 0 (伝播が手間の中で固定点に着かず固定だけの範囲で直したか、締めても自由な列が変わらなかった。
  どちらかは状態の行からは分けられない)。
- 腕 4 自体が回らない問題が多い (0〜1 回)。11 節の配分 (EwwjY) に入れて時間を回せるようになってから、この部品の効き目を改めて見る。
