# HiGHS にあって当方にない (または弱い) カット生成・前処理の手法 (2026-12-14、HEAD5 経由の利用者の依頼、FKBv)

材料:
- HiGHS 1.16.1 のソース。PyPI の highspy 1.16.1 の sdist で、sha256 09d0f85d… は PyPI の値と一致。作業用の場所に置き、読むだけ。
- GitHub の ERGO-Code/HiGHS のリリースノート (v1.10.0〜v1.16.1、読むだけ)。v1.16.1 が最新で、v1.17 はない。master の FEATURES.md にも、出ていない MIP の変更はない。
- 当方の src/mip。

突き合わせは補助のエージェントで行い、要の所は手で確かめた。表の「確かめ」の列は次の意味。
- 済: 両側のソースを読んだ。
- 手: 私が手でも確かめた。
- 推: 推測。

`H/` は HiGHS の `highs/`、`E/` は当方の `src/mip/`。

## 1. 一覧 (根の下界に効く見込みの高い順)

| # | 手法 | HiGHS | 当方 | 確かめ | 手間 |
|---|---|---|---|---|---|
| 1 | カットの境界の置き換えに使う変数上下限 (VUB/VLB) の元 | 4 つの元から作る (H/mip/HighsTransformedLp.cpp:36-63):<br>・0-1 列が 1 本の行 (長さを問わず、残りの最小活動量から。H/presolve/HPresolveVarBndAggregation.cpp:13-115)<br>・プロービングの含意 (H/mip/HighsImplications.cpp:151-190)<br>・クリーク<br>・プールのカット (H/mip/HighsCliqueTable.cpp:1259 `extractCliquesFromCut`) | 既定は 2 非零の行 (連続 1・整数 1) だけで、1 列 4 本まで (E/cuts.rs:65-93)。長い行の含意 `VB_ROWIMPL`・プロービングの含意 `VB_IMPL` は試作で既定は切。カットからは取らない | 済 | 中 |
| 2 | 暗黙の整数 (双対側・複数行・暗黙の等式) | H/presolve/HPresolveImpliedInts.cpp:83-150。双対側は費用を問わず、列の入る全部の行の両側の辺と係数が 1/a 倍で整数、列の境界も整数なら暗黙の整数。主側は双対から決まる「暗黙の等式」(`isImpliedEquationAt*`) も等式として使う | 既定は 1 本の行・費用が非零の列だけ (E/problem.rs)。`DUAL_IMPLINT_MULTI` (2026-12-13、試作) は費用つきで止める側の辺だけ整数を求める (費用 0 は見ない)。主側は `row_lo == row_up` だけ | 済・手 | 小 |
| 3 | 変数上下限のクリークでの集約 (implied variable bound aggregation、waihi の件) | H/presolve/HPresolveVarBndAggregation.cpp:118-322 (呼び出し HPresolveProbingUtil.cpp:327)。y の VUB を `y <= ub - a x` にそろえ、0-1 列をクリーク被覆して、クリークごとに 1 本の行にまとめる | なし (`VUBAGG` は x = y の集約で別物) | 済・手 (ファイルの有無) | 中 |
| 4 | 被覆による不等式の強化 (`strengthenInequalities`) | H/presolve/HPresolveStrengthenIneq.cpp:14-275。違反量を被覆で繰り返し減らし、何本もの係数をまとめて締める | 単一の係数の締め (E/mod.rs の `tighten_coefficients`) だけ | 済・手 (ファイルの有無) | 中 |
| 5 | 一般整数列の変数上下限による置き換え | H/mip/HighsTransformedLp.cpp:68-101・258-310 | E/cuts.rs の `intvub_mode()` は既定 0 (実装は残る) | 済 | 小 |
| 6 | mod-k の分離 (GF(k) を解く、k = 2, 3, 5, 7) | H/mip/HighsModkSeparator.cpp。LP の等号の行 (カットの行も) を変数上下限で置き換えてから使い、まとめた行を CMIR に回す | 既定は zero-half (mod 2) だけ。`SNFMODK`・`MUSHAGG` は試作 | 済 | 大 |
| 7 | 集約行・単体表の行に持ち上げつき被覆を試し、CMIR と比べる | H/mip/HighsCutGeneration.cpp:1389-1490 (`tryGenerateCut`) | 移植はある (E/cuts.rs:2738) が、印がないと使わない | 済・手 (assign1-5-8 では効かない、cutgap 10.2) | 小 |
| 8 | CMIR の δ の候補 | x > 0 の整数列の |a| 全部、1/integralScale、min(1, 初めの尺度)、最大の δ + 1、最良の δ の 2・4・8 倍 (H/mip/HighsCutGeneration.cpp:530-640) | 境界の内側の整数列の |a| を 8 個までと、その 1/2・1/4・1/8 (E/cuts.rs:1195-1250) | 済 | 小 |
| 9 | 台が全部整数ならカットの係数を整数にし、右辺を切り下げる | H/mip/HighsCutGeneration.cpp:764-900 | 最大係数を 1 にそろえるだけ (E/separation.rs の `finish_cut_impl`) | 済 | 小 |
| 10 | 分離の中での遅延プロービングとクリーク表の併合 | H/mip/HighsImplications.cpp:788-826 (`separateImpliedBounds` で未探索の非整数の 0-1 列を探る) | 前処理で作った含意だけを使う | 済 (当方は grep で見つからず) | 中 |
| 11 | 単体表の行の元と選び方 | 整数の行の論理変数も元にし、DSE の重みで点数を付け、fill の予算で選ぶ (H/mip/HighsTableauSeparator.cpp:57-170) | 既定は構造変数だけ。`TAB_SLACK`・`TAB_HIGHS_RULES` は試作 | 済 | 小 (試作あり) |
| 12 | 前処理の列挙 (0-1 だけの短い行の解を全部たどる) | H/presolve/HPresolveEnumeration.cpp (v1.13.0、PR #2695) | `enumerate_rows` があるが、既定では途中で止まる | 他の調べの引用 (analysis/presolvegap_20261213 の 2 節) | 小〜中 |

同じ程度か当方が上で、一覧から外したもの: 1 台の機械の割り付けの分離器 (当方 E/sms.rs、既定で使う)、HiGHS 型の経路の集約、プールの点数と平行度、連続列の変数上下限の向きの選び方、クリーク行の拡張、論理変数の整数性。

## 2. 版 (リリースノートから、手法の名前の出るもの)

| 版 | 手法 (PR / issue) |
|---|---|
| v1.10.0 | プロービングの持ち上げ (Achterberg ほか 2019、既定は切、`mip_lifting_for_probing`) |
| v1.11.0 | CMIR カットの締め (#2333)、カットの尺度の上限 (#2337)、前処理の係数の締めの直し (#1517)、implied bound カットの係数の直し |
| v1.12.0 | 双対で決まる列の固定 (#2409) |
| v1.13.0 | 単一列の詰め込み (#2623)、支配される列の高速化 (#2639)、含意を境界の変更で使う (#2671)、節点での分離の可否 (#2678)、**0-1 だけの短い行の列挙 (#2695、表の 12)**、行の 0-1 列がクリークかの判定 (#2761) |
| v1.15.0 | 前処理で締めた変数の境界を残す (#3010)、implied bound の再確かめ (#3091) |
| v1.16.0 | **1 台の機械の割り付けの分離器 (#2990)**、**プロービングの中の双対固定 (#3244)**、**含意の集約 (#3264)**、**Fourier–Motzkin の消去 (#3255)**。直し: `strengthenInequalities` (#3234・#3468、表の 4)、**変数上下限の集約 (#3562、表の 3)**、無効なカット (#3177・#3179・#3507・#3591) |
| v1.16.1 | 支配される列・クリークの分割・根のカットの分離の高速化 (#3706・#3640・#3812)、解析中心の計算を省く印 (#3803) |

- リリースノートに PR の題名はなく、短い説明だけ。表の 1・2・5〜11 がどの版で入ったかは、リリースノートからは分からない (1.10 より前からある見込み、推)。
- 版の分かる新しいもの (v1.13〜v1.16) で当方にないのは 3・4・12 と、プロービングの中の双対固定・Fourier–Motzkin の消去・含意の集約。後の 3 つは今回のソースの突き合わせに入っていない (推)。

## 3. cutgap の 30 問のどれに効きそうか (推。確かめは問題ごとの切り分けが要る)

| # | 効きそうな問題 | 根拠 |
|---|---|---|
| 1 (変数上下限の元) | uccase9・nexp-150-20-8-5 (経路の集約が主)、buildingenergy (rows_cmir が主) | 経路の集約・flow cover・CMIR の材料が増える |
| 2 (暗黙の整数) | assign1-5-8 (確かめた、0.092 → 0.337) | cutgap 10.3 節。型 Q のほか 5 問には同じ形の列がなかった |
| 3 (変数上下限の集約) | waihi (利用者の挙げた件)。cutgap の 30 問では未確かめ | |
| 4 (被覆による不等式の強化) | bab2 (rows_cmir だけで伸びる)、germanrr | ナップサックの形の行 |
| 6 (mod-k) | brazil3 (worse_dual2 9 節で mod-k が効く)、qap10 | |
| 10 (分離の中のプロービング) | nursesched-sprint02 (衝突の組が足りない、presolvegap 3 節)、neos-5195221-niemur (クリークの等式が使われない) | |
| 11 (単体表の行) | germanrr・netdiversion・radiationm40-10-02・supportcase40 (単体表のカットが伸びの大半) | |
| 12 (列挙) | net12 (根の LP 当方 68.4、HiGHS 128.6) | presolvegap 2 節 |

## 4. 見立て

- 根の下界に一番効きそうなのは、カットを作る材料の差。変数上下限の元 (1・5)、暗黙の整数 (2)、前処理の行の書き換え (3・4) が該当する。
- どれも単独の分離器より広く効く。1・2・5 は当方に試作があるので、既定にするかを測れば済む。
- カット生成の細部 (7〜9) と mod-k (6) は、効き目が問題ごと。1〜5 の後に回すのがよい。
- Gzxc は、型 Q の残り 6 問について、HiGHS の根の伸びがどの族と段から来るかを切り分けている。問題ごとの数は Gzxc の切り分けで、手法の側はこの一覧で、と分担する。

## 5. 1 位・5 位の根の比べ (HEAD5 の依頼、cutgap の 30 問、1T、ノード 1、300 秒、版 bd57416de、`vb30.sh`)

閉じ方の基準は cutgap と同じ (HiGHS の根の LP、`summary.json`)。

- def と rowimpl (`ENOMOTO_MIP_VB_ROWIMPL=1`、FKBv の台、`res_vb30_def.jsonl`・`res_vb30_rowimpl.jsonl`):
  - 閉じ方が 0.01 より大きく変わったのは 2 問: neos-848589 0.778 → 0.793、neos-4413714-turia 0.513 → **0.299** (根 204 → 283 秒)。残り 28 問は同じ。
  - neos-4763324-toguru は根が 126 → 300 秒 (時間切れ)。
  - 見立て: 長い行からの変数上下限は、cutgap の 30 問の根にはほとんど効かない。turia では悪くなる。
- vbimpl (`VB_IMPL=1`)・intvub (`INTVUB_ALL=1`) (Ghq、`res_vb30_vbimpl.jsonl`・`res_vb30_intvub.jsonl`、同じ版):
  - vbimpl: 閉じ方が 0.01 より大きく変わった問題は 0 問。
  - intvub: germanrr が 0.158 → 0.130 に下がった 1 問だけ。
  - 時間はどちらもほぼ全問で約 2 倍だが、Ghq の台が遅いため (腕の差ではない)。閉じ方だけを比べた。
- 見立て: 1 位 (長い行・プロービングの含意からの変数上下限) と 5 位 (一般整数列の置き換え) は、cutgap の 30 問の根には効かない。
  P58 + lcgproof には回さない。1 位のうち、クリーク・カットから変数上下限を作る部分は当方に試作がなく、ここでは測っていない。

## 6. 4 位 (strengthenInequalities) の根の比べ (cutgap の 30 問、1T、ノード 1、300 秒、版 c195c8097、`vb30.sh si,def2`)

- 試作: `src/mip/strengthen.rs` (HiGHS の strengthenInequalities を移したもの)。前処理の係数締めの直後に 1 回かける。`ENOMOTO_MIP_STRENGTHEN_INEQ=1` で入り、既定は切。
  - 整数列の上下限が、この段ではまだ小数のことがある。丸めずに使うと誤答が出た (vs_highs 25/1000 など)。関数の中で丸めるように直した。
  - 直した後の fuzz: 一式 22 本 (1T・4T) がすべて bad 0、implint 2000 本も bad 0。
- 既定は同じ版で取り直した (`res_vb30_def2.jsonl`)。`res_vb30_def.jsonl` (bd57416de) と比べると、変わったのは assign1-5-8 の 0.089 → 0.324 だけ。DUAL_IMPLINT_MULTI の既定化による。
- si (`res_vb30_si.jsonl`) と def2 の比べ:
  - 閉じ方が 0.01 より大きく変わったのは 1 問: radiationm18-12-05 0.706 → 0.785 (根 15.0 → 16.9 秒)。
  - physiciansched3-3 は 0.043 → 0.045。残り 28 問は小数 3 桁まで同じ。
  - 根の時間は、腕の差というより揺れの範囲 (neos-848589 194 → 174 秒、radiationm40-10-02 131 → 136 秒など)。
- 見立て: 4 位も cutgap の 30 問の根にはほとんど効かない。誤答は出ないので、試作として残す (既定は切)。
- 片付け (2026-12-14、HEAD5 の検討の依頼): 根にほとんど効かないので、試作を消した。消したのは 05d339656 (本体 strengthen.rs) と 030a27b67 (前処理へのつなぎ) で、git revert で打ち消している。もう一度試すときは、この 2 つを戻せばよい。整数列の境界を関数の中で丸める直しも、この中に入っている。
