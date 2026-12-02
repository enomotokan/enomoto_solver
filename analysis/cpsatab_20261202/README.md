# CP-SAT の解析 (第 2 段): どの部品が解を出しているか・部品を外す試し (2026-12-02)

第 1 段 (analysis/cpsat_20261202) で、4 スレッドの一般整数を含む問題 (int 類) は CP-SAT が明らかに良かった。
その差がどの部品から来るかを、CP-SAT のログ (`log_search_progress`) と部品を外す試しで調べる。
ortools 9.15.6755 (`pip download` で 1 度落として `--no-index` で入れた)。問題の読み込みは第 1 段と同じ (model_builder → solver "sat")。

- one.py: 1 回解いて、改善解の行 `#数字 秒 best:値 next:[...] 部品名` から (秒, 値, 部品名) を取る。ログは logs/*.log.gz (コミットしない)。
- run1.sh → res1.jsonl: 1 節。summ1.py → summ1.txt。
- run2.sh → res2.jsonl (run2.out): 2 節。summ2.py → summ2.txt (既定は res1.jsonl の 4 ワーカーの行)。

## 1. 改善解を出した部品 (13 問 × {4 ワーカー 種 1〜3, 8 ワーカー 種 1, 1 ワーカー 種 1} × 60 秒、65 回、crash 0)

問題: CP-SAT が勝った comp07-2idx・comp21-2idx・splice1k1・supportcase6・neos-662469・nursesched-medium-hint03・square47・
cryptanalysiskb128n5obj16・highschool1-aigio・mzzv11・wachplan・30n20b8 と、当方が勝った proteindesign122trx11p8。

4 ワーカーの CP-SAT の組 (ログの表): 問題全体の作業者 `core`・`default_lp`・`no_lp`、最初の解の `fj`、交互に回る
`feasibility_pump`・`graph_arc_lns`・`graph_cst_lns`・`graph_dec_lns`・`graph_var_lns`・`ls` (違反の局所探索)・`rins/rens`・`rnd_cst_lns`・`rnd_var_lns`。
1 ワーカーは `main` の 1 つだけ (LNS も FJ もない)。

改善量の取り分 (1 回の最初の解から最後の解までの改善を 1 とした各部品の割合を、問題ごとに回の平均にして問題について足した値。解の出た 11 問、summ1.txt):

| 部品の組 | 4 ワーカー | 8 ワーカー |
|---|---:|---:|
| 変数で選ぶ LNS (rnd_var・graph_var) | 3.70 | 2.55 |
| 制約で選ぶ LNS (rnd_cst・graph_arc・graph_cst・graph_dec) | 3.09 | 3.08 |
| rins/rens (LP・pump) | 0.06 | 0.49 |
| 問題全体の作業者 (core・no_lp・default_lp・quick_restart・reduced_costs) | 3.48 | 3.96 |
| 違反の局所探索 (ls_*) | 0.68 | 0.90 |

- **改善の 6 割は LNS** (4 ワーカーで 6.85 / 11)。中でも `rnd_var` (無作為に選んだ変数を外す) が最大 (2.31)。制約で選ぶ近傍 (当方にない) も合わせて 3.09 あり、
  変数で選ぶ近傍と同じくらい効いている。問題ごとの上位: highschool1-aigio・comp07/21-2idx・nursesched・neos-662469 は `rnd_var`、
  supportcase6 は `rnd_cst`・`graph_dec`、mzzv11 は `graph_var`・`graph_arc`。
- **最初の解はほとんど FJ** (`fj_restart*`、4 ワーカーで 13 問中 約 8 問)。前処理のすぐ後に出る (comp07-2idx 1.3 秒・comp21-2idx 0.7 秒・mzzv11 2.2 秒・neos-662469 3.6 秒)。
  1 ワーカー (`main` だけ) では comp07-2idx 30.9 秒・neos-662469 55.5 秒・nursesched は解なし。FJ が出せないのは nursesched (core・rens_pump) と square47 (no_lp、26〜30 秒)。
- 問題全体の作業者では `core` (目的の下界を上げる探索) と `no_lp` が多く、splice1k1 は `no_lp`・`default_lp`、square47 は `no_lp`・`quick_restart`。
- 違反の局所探索 (`ls_restart*`) は改善の回数は多い (4 ワーカーで 300 回近く) が、改善量の取り分は小さい (0.68)。
- 1 ワーカーの CP-SAT は LNS・FJ がなく、第 1 段で 1 スレッドは当方が良かったことと合う (例 comp07-2idx: 1T は当方 723 対 CP-SAT 1017、4T は当方 26 対 CP-SAT 6)。
- cryptanalysiskb128n5obj16 は CP-SAT の前処理で解けて改善解の行がない (目的値 0)。wachplan は当方も同じ値 (−8) で、差は最適の証明。

## 2. 部品を外す試し (11 問 × 種 1〜3 × 8 設定 × 4 ワーカー × 60 秒、264 回、crash 0、既定は 1 節の 4 ワーカーの行で同じ機械)

1 節の 13 問から、前処理で解ける cryptanalysiskb128n5obj16 と証明だけの差の wachplan を除いた 11 問。設定 (1 つずつ変える):
`nolns` = `use_lns:false`、`nocst` = 制約で選ぶ LNS 4 つ (rnd_cst・graph_cst・graph_arc・graph_dec) を `ignore_subsolvers`、
`novar` = 変数で選ぶ LNS 2 つ (rnd_var・graph_var) を外す、`nofjls` = `use_feasibility_jump:false num_violation_ls:0`、
`lin0`・`lin2` = `linearization_level`、`nocore`・`nonolp` = 問題全体の作業者 `core`・`no_lp` を外す。

gap は全ての回 (res1・res2) の最良の目的値を参照値にした相対の差 (summ2.py の頭の説明)。比は種 1〜3 の平均の、全 11 問の幾何平均 (summ2.txt):

| 設定 | 最後の gap の比 | 最初の解の時刻の比 | primal integral の比 |
|---|---:|---:|---:|
| nolns | 1.00 | 0.93 | 0.96 |
| nocst | 1.03 | 1.01 (10 問) | 1.02 |
| novar | 0.87 | 0.96 | 0.98 |
| nofjls | 0.97 | **1.19** | 1.03 |
| lin0 | 0.94 | 1.00 | 0.99 |
| lin2 | 0.91 | 0.99 | 1.04 |
| nocore | **0.56** | 1.06 | 1.02 |
| nonolp | **0.50** | 1.13 | 0.96 |

- **FJ・違反 LS を外すと、最初の解が全 11 問で遅くなる** (比 1.19。comp07-2idx 1.32 → 2.28 秒、comp21-2idx 0.74 → 1.22 秒、neos-662469 3.86 → 5.27 秒、supportcase6 11.2 → 13.6 秒)。
  最後の gap はほとんど変わらない (0.97): FJ の役は「早く最初の解を出す」ことで、最後の値は LNS と問題全体の作業者が決める。
- **LNS を全部外しても、11 問の平均では最後の gap は変わらない** (1.00) が、問題ごとには大きく割れる: nursesched-medium-hint03 0.46 → 0.72、
  neos-662469 0.47 → 0.70 と悪くなり、comp21-2idx 0.18 → 0.11、square47 0.37 → 0.27 と良くなる (LNS に回していた時間が問題全体の作業者に回る)。
  1 節の「改善の 6 割は LNS」は「LNS が無ければ解が出ない」ではない。LNS が改善を先に取るので、無ければ他の部品が同じ改善の一部を後から取る。
- **制約で選ぶ LNS を外すと少し悪くなる** (1.03)。nursesched は 3 回中 1 回で 60 秒以内に解が出なかった (最初の解は rens_pump・core から来る問題で、
  制約で選ぶ近傍が最初の改善を作っていた)。変数で選ぶ LNS を外すとむしろ良い (0.87: 制約で選ぶ近傍が同じ時間を取って代わる)。
  2 種類の近傍は互いにかなり代わりになり、片方だけでも大きくは落ちない。
- **nocore・nonolp が大きく良いのは、空いた枠に `max_lp` が入るため** (ログの `3 full problem subsolvers: [default_lp, max_lp, no_lp]`)。
  neos-662469 (gap 0.47 → 0.0003・0.0000) と supportcase6 (0.31 → 0.001) の改善の大部分は `max_lp` の 1 回の解 (neos-662469 nocore 種 1:
  635238 → 184476.5 (22.1 秒)、supportcase6 nocore 種 1: 82219 → 51997 (46.6 秒))。`max_lp` は linearization_level 2 の LP (カットを含む強い緩和) で
  木を探す作業者。全員を level 2 にする `lin2` ではこの跳びは出ない (neos-662469 0.49): 効いているのは「強い LP の木を別の作業者として持つこと」。
  一方 nocore は highschool1-aigio (0.22 → 0.43)・nursesched (0.46 → 0.85) を悪くする (core が目的の下界から解を作る問題)。
- linearization_level 0・2 は平均で少し良い (0.94・0.91) が、問題ごとの上下が大きく、種 3 つの差の中。

まとめ: 4 ワーカーの CP-SAT の強さは 1 つの部品ではなく、**性質の違う作業者を並べること** (FJ で早い最初の解、LP なし・弱い LP・強い LP の木、
2 種類の LNS) から来る。外すと、どれかの問題で必ず大きく悪くなり、別の問題では空いた時間で良くなる。

## 3. 当方に無い部品と、入れるときの条件の案

当方の該当コードを読んだ結果 (file:line は 2026-12-02 の ccr-1beed81b-ex0uhq):

| CP-SAT の部品 | 当方 | 差 |
|---|---|---|
| 変数で選ぶ LNS (rnd_var・graph_var) | ALNS-CP の `random`・`graph`・`rins` (src/mip/alns_cp.rs:4)。難しさ d は `AdaptiveParameterValue` の移植、選び方は UCB1 (alns_cp.rs:6-10) | ほぼ同じ |
| 制約で選ぶ LNS (rnd_cst・graph_cst・graph_dec・graph_arc) | 試作 `ENOMOTO_MIP_ALNS_CST` (`r`・`g`、既定オフ、alns_cp.rs:63-72)。graph_arc は MIP に当たる制約がない | 試作あり、未計測 |
| LNS の部分問題の解き方 | 外さない整数列を暫定解に固定 (alns_cp.rs:380-387) し、LP の基底・pseudocost・打ち切り値を渡して 500 ノードの MIP (alns_cp.rs:393、heuristics.rs:2250-2293)。**暫定解はヒントとして渡さない** | CP-SAT は基の解をヒントとして渡し、部分問題も LP の強さが作業者で違う |
| LNS を回す場所 | 木の中 (`ENOMOTO_T_MIP_LNS_FREQ`) と、4 スレッド以上のときだけのヒューリスティクス役のスレッド (スレッド数 × 0.25、solver.rs:5236 の `heur_role_count`、役は `self.alns` を回す) | 1〜3 スレッドでは専用の作業者がない |
| FJ (最初の解) | 根の FJ・Local-MIP (solver.rs:12829 付近、木の始めに `join_fj_thread` で止める)。重みの減衰・再出発は試作 `ENOMOTO_MIP_LSBOOST` の `e`・`j` (既定オフ、src/mip/mod.rs:122-134、analysis/lsboost_20261202 で計測中) | 根の後は FJ が続かない。減衰・再出発は試作 |
| 違反の局所探索の作業者 (ls) | 根の Local-MIP のみ。木の間ずっと回る局所探索の作業者はない | 無し (ただし 2 節では取り分が小さく、外しても最後の gap は 0.97) |
| 性質の違う問題全体の作業者 (no_lp・core・max_lp) | 木のスレッドは全部同じ設定 (同じ LP・同じカット)。ポートフォリオは既定オフ | **無し**。2 節で最も効き目が大きい差 |

入れる案 (優先の順。どれも新しい閾値を置かない形):

1. **制約で選ぶ近傍を UCB の腕として足す** (試作 `ENOMOTO_MIP_ALNS_CST` をそのまま計測する)。起動の条件は置かない: 腕を足せば UCB1 が問題ごとの利得で
   選ぶので、効かない問題では 10 回の試し以後ほとんど選ばれない。2 節で 2 種類の近傍は互いに代わりになるので、大きな改善は期待しない (比 1.03 程度)。
2. **LNS の部分問題に暫定解をヒントとして渡す**。外さない列は暫定解に固定しているので暫定解は部分問題でも実行可能だが、打ち切り値で切られるので
   暫定解としては使えない。渡すのは、サブ MIP の根の FJ・Local-MIP の出発点 (Local-MIP は今は列の下限から始める、src/mip/localmip.rs:562) としてである
   (CP-SAT の LNS も基の解をヒントにして、そこから局所探索・潜りを始める)。条件は不要 (今ある情報を出発点に使うだけ)。
3. **木のスレッドに性質の違いを持たせる** (2 節の max_lp・no_lp の効き目)。4 スレッドで 1 本だけ、カットを多めにする/LP を解かず伝播だけで潜る、
   のように設定を変える。どの設定を何本にするかは、既にあるヒューリスティクス役の判定 (限界効用・証明の寄与、`heur_trigger_eval`) と同じく
   **スレッドごとの改善の取り分を UCB の利得として役を選び直す**形にし、本数の割合は置かない。1 スレッドでは使えない (CP-SAT の 1 ワーカーも `main` だけ)。
4. **一般整数の割合で FJ を根の後も続けるか決める**: CP-SAT で FJ が最初の解を出した comp07/21-2idx・mzzv11 などは一般整数の多い問題。
   根の後に FJ を続ける時間の割合を、一般整数の列の割合 g (0〜1) そのものにする (g = 0 の純粋な 0-1 問題では今まで通り根で止め、
   g が大きいほど長く続ける)。割合 g をそのまま重みに使うので新しい定数はない。これは LSBOOST の `j` (再出発) の結果を見てから決める。

計測は 1 と 2 から (どちらも既定オフの試作で、比べ方は 1 節・2 節の問題と 1・4 スレッド × 種 1〜3)。

## 4. 案 2 の試作 `ENOMOTO_MIP_ALNS_HINT` (既定オフ) の前後比べ (2026-12-02、親の依頼)

中身: ALNS-CP (alns_cp.rs の `alns_cp_run`) のサブ MIP に暫定解を渡す。
- 写し方: サブ MIP の前処理の後の空間に写す (`x/d` と hnfsubst。mod.rs の `SUBMIP_HINT` → solver.rs の `FJ_HINT`)。
- 使い方: サブ MIP の根で、その点から FJ2 を 1 回回す (サブ MIP では今は FJ を回さない)。
- 時間の上限: 外側の根の FJ と同じ式。
- 受け入れ: 打ち切り値より良い解だけ。最初の版は、FJ2 が返した出発点そのもの (打ち切り値より悪い) をサブ MIP が受け入れていたので直した。
- 確かめ: cargo test 434・check_default 一致・fuzz 1T・4T 不一致 0 (hint/)。

計測: 2 節の 11 問 × {1T, 4T} × 種 1 × {def, hint} × 60 秒、44 回 (hint/run.py → hint/res.jsonl)。

| 問題 | 1T def | 1T hint | 1T hint の回数/受け入れ | 4T def | 4T hint | 4T hint の回数/受け入れ |
|---|---:|---:|---|---:|---:|---|
| comp07-2idx | 58 | 58 | 5/0 | 6 | 6 | 0/0 |
| comp21-2idx | 157 | 162 | 17/1 | 132 | 157 | 13/0 |
| neos-662469 | 304496 | 304496 | 11/1 | 695722.5 | 564616 | 9/1 |
| 30n20b8 | なし | なし | 0/0 | 302 | 302 | 19/0 |
| mzzv11 | −21630 | −21630 | 0/0 | −21648 | −21638 | 0/0 |
| 他の 6 問 | 同じ | 同じ | 0/0 | 同じ | 同じ | 0/0 |

- **効き目なし**。60 秒で ALNS-CP のサブ MIP が少ない (0〜19 回) うえ、FJ2 が暫定解から打ち切り値より良い点を見つけたのは 44 回で合わせて 3 回だけ。
- 外さない列を暫定解に固定した部分問題では、暫定解の近くの 1 手・数手の改善はサブ MIP の根の LP と潜りで見つかる。そのため、FJ2 の出発点を変えても足しにならない。
- comp21-2idx は 1T・4T とも悪くなった (FJ2 がサブ MIP の時間を使う分)。neos-662469 4T・mzzv11 4T の差は、4T の揺れ (mzzv11 は hint の回数 0)。
- 既定オフのまま。CP-SAT の LNS がヒントで得をするのは、部分問題を CP の探索 (ヒントの値を先に試す) で解くからで、LP で解く当方には当たらない。
