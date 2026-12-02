# core: CP-SAT の core 型の作業者 (core・bool_core) の下調べ (2026-12-02、親 HEAD5 の依頼)

背景: comp07-2idx の 4 ワーカー・20 秒のログでは、改善解 35 回のうち 11 回が `core`、下界も `bool_core` で上がっていた。
HJZ2 の寄与の集計 (analysis/cpsatab_20261202 の 1 節) でも、問題全体の作業者の取り分 3.48 のうち core が多めだった。
当方には core 型の下界が無い (analysis/hybrid_20261202 の 2 節の対応表)。

1. CP-SAT の core の仕組みを、公開のソースから整理する (1 節)。
2. 当方の比べの整数だけの問題で、core の寄与を測る (2 節)。
3. 当方に「core の役」を足す案を書く (3 節)。

ソースは ortools v9.15 のタグ (`ortools/sat/` の optimization.cc・encoding.cc・cp_model_search.cc・cp_model_solver_helpers.cc・
sat_parameters.proto・max_hs.h) を読んだ。行番号はこの版のもの。計測の CP-SAT は pip の ortools 9.15.6755。

## 1. CP-SAT の core の仕組み (ソースから)

### 1.1 作業者としての置き方 (cp_model_search.cc)

- `core` の作業者は `optimize_with_core: true`・`linearization_level: 0` (LP なし)・`AUTOMATIC_SEARCH` (530〜542 行)。
  ソースの注: 「minizinc の問題集で速いので LP を切っている。core が作る新しい整数変数を LP に入れれば LP つきも役立つかもしれない」。
- LP つきの `core_default_lp`・`core_max_lp`、MIP で hitting set を解く `max_hs` (Davies・Bacchus の MaxHS。SCIP とのリンクが要る) もあるが、既定の並びに入らない。
- 既定の問題全体の作業者の並び (873 行〜): `default_lp`・`fixed`・`core`・`no_lp`・`max_lp`・`quick_restart`・… の順で、ワーカー数で切る。
  `fixed` は固定の探索の指定が無ければ外れるので、**4 ワーカーでは `default_lp`・`core`・`no_lp` の 3 本** (残り 1 本で LNS・FJ・違反の局所探索を交互に回す)。
  2 ワーカーでも core は 2 本目に入る。
- 目的の項が 1 つだけの問題、目的の無い問題では core を外す (960〜980 行)。

### 1.2 本体 (optimization.cc `CoreBasedOptimizer::Optimize`、1040 行〜)

目的を `Σ w_i x_i` (w_i > 0 にそろえる。負の係数は否定の変数に移す) とし、**「各項を下限に置く」を仮定 (assumption) として SAT で解く**。

1. **形の選び分け (1045〜1091 行)**: 下限・上限で固定された項を除いて、
   - 項が全部 0-1 なら、目的の 0-1 どうしの at-most-one を探して束ね (`PresolveObjectiveWithAtMostOne`、912 行)、`OptimizeWithSatEncoding` へ。
   - 一般整数を含んでも幅の和が 1e8 未満なら、整数を順序符号 `[x ≥ lb + k]` の束として同じ `OptimizeWithSatEncoding` へ。
   - それ以外は整数の仮定 `[x ≤ lb]` で回す一般の形 (1099 行〜。core ごとに新しい整数変数 `Σ core の項 ≤ 新変数` を足す)。
2. **`OptimizeWithSatEncoding` (677〜866 行、OLL / 総和の木の符号)**: 目的の各項を「符号の節点」(`EncodingNode`、重み付き) にする。
   1. **ハードニング (`ReduceNodes`)**: 上界 (最良解 − 1) と今の下界の差 gap より重い節点は、下限から動かせないので固定する。
   2. **層分け (stratification、`STRATIFICATION_DESCENT` が既定)**: 重みが閾値以上の節点だけを仮定にする。閾値の初期値は最大の重み。
      gap が小さいときは閾値を (gap + 2) / 2 まで下げる (その重みの節点どうしは at-most-one になるので符号が軽い)。
   3. **仮定つきで解く**: 仮定 = 「選んだ節点は今の値を越えない」。目的の制約 `目的 ≤ 最良解 − 1` は常に入っている。
      - **解けた (SAT)**: その解は最良解より良い (目的の制約より)。**これが core の作業者が改善解を出す仕組み**。重い項を下限に押さえたままの解なので、
        重い項から順に減らす貪欲な解になる。閾値を次の重みに下げて続ける。閾値が 0 なら最適。
      - **仮定のもとで解けない (ASSUMPTIONS_UNSAT)**: 矛盾した仮定の部分集合が **core** (`GetLastIncompatibleDecisions`)。
        伝播で縮め (`core_minimization_level` 既定 2 なので探索でも縮める)、core の中の最小の重み w だけ**下界を上げる** (core の少なくとも 1 項は下限を越えるので)。
        core の節点を 1 つの新しい節点に束ねる (`ObjectiveEncoder::ProcessCore`、encoding.cc 588 行)。新しい節点は「core の中で下限を越える項の数 − 1」を数え、重み w。
        重みが w より大きい節点は w を引いて残す (WPM1 の分割)。core の項が at-most-one なら (2w > gap、または 300 未満なら伝播で調べる) 深さ 1 の束にする。
   4. 下界が上がるたびに共有の下界を更新する。ログの `#Bound … bool_core (num_cores=… [size:… mw:… d:…] …)` がこれ。
   5. **cover の最適化 (`cover_optimization` 既定 true)**: 最後に作った節点の仮定を試し、すぐ偽になれば (伝播で決まれば) 下界を進める。
3. **一般の形 (1099 行〜)**: 同じ流れを整数の仮定で回す。`FindCores` (376 行) は WCE (Berg・Järvisalo) にならい、1 回の解きで互いに重ならない core を
   いくつも取る (`find_multiple_cores` 既定 true)。core ごとに w を全体から引き、閾値より軽くなった仮定を外して次の core を探す。
   ハードニング (`PropagateObjectiveBounds`、514 行) は gap / 重み で各項の上限を締める (max-SAT の hardening)。cover の最適化は新しい変数ごとに
   決まった時間 (0.5 決定的秒) で線形に下限を探す。

### 1.3 LP・ほかの作業者との関わり

- **core の作業者自身は LP を使わない** (linearization_level 0)。新しい変数を LP に入れる仕組みが無いため (ソースの TODO)。
  下界は SAT の推論 (CDCL の節の学習と伝播) だけで上げる。
- **共有するもの**: 上界 (共有の最良解。目的の制約 `目的 ≤ 最良解 − 1` を各作業者が持つ) と、下界 (`SharedResponseManager::UpdateInnerObjectiveBounds`)。
  ほかの作業者の解が出ると、core の側の gap が縮み、ハードニングと層分けの閾値が進む。core の下界は全体の下界として使われ、最適の証明に入る。
- **解の出方**: 上の 2.3 の「仮定つきで解けた」場合で、最良解より必ず良い。comp07-2idx (ほぼ全部が 0-1 の和の目的) では、3 本の core が 2.8〜5 秒で
  949 → 438 の改善を 11 回出した (2 節の手元の試し)。
- **解けないときの全体の下界**: core の下界は gap が閉じるまで上がり続け、ほかの作業者 (LP つき) の下界と比べて大きい方が残る。

## 2. 当方の比べの問題で、core が効く場面 (計測、ortools 9.15.6755)

(計測中。結果はここに書く)

## 3. 当方に「core の役」を足す案

(計測の後に書く)
