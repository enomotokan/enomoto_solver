# 問題の特殊な構造を利用した解の発見・改善ヒューリスティクスの調査 (2026-12-18)

依頼: HEAD5 経由の利用者の依頼。調査だけで、実装はしない (利用者に見せてから決める)。
計測用の機械は使わず、presolve 後の行列を書き出す短い診断の回 (1T、presolve の直後で止める) だけを回した。

先にある関連の記録 (これらと重ならないように書いた):

- `reports/分野特有の解法の汎用化.md` (12-11): 分野ごとの解法を汎用化した候補の順位表 (1 位 塊ごとの fix-and-optimize LNS、2 位 Wedelin 型 Lagrange、5 位 Umetani の集合分割の局所探索 など)。
- `analysis/blocklns_20261211`: 上の 1 位 (BLOCKLNS) を試して**閉じた**。解を見つけず、FJ と Local-MIP の時間を食った (rail02 37→486 s、highschool 23→97 s)。
- `analysis/nosol_20261205`: 解なしの問題の型 (R 実行不能、A 根が終わらない、B、C 組合せの実行可能性、T 1T だけ)。
- `analysis/typegap_20261214`: turia の min-max、qap10 の割り当て交換の案。

## 0. 結論 (先に)

1. **HiGHS 1.16 には構造に特化した主ヒューリスティクスがない。** `clique()` は `#if 0` で消えている (HighsPrimalHeuristics.cpp 1716–1784 行)。構造は、lock や clique の順で整数列を並べることと、sub-MIP に clique 表を渡すことで、間接に使っているだけ。
   **SCIP 10 の分解を使うヒューリスティクス** (padm, dps, dks, gins の usedecomp, trustregion) は、利用者が渡す分解 (SCIP_DECOMP) が前提で、自動で検出しない。
   **LP を使わずに構造を使うもの**は、clique, vbounds, locks だけ。これらは我々も heur_scip.rs に持っている。
   つまり、**型を自動で見分けて専用の手を打つことは、二つの比較相手もしていない。** 我々が先に進める余地はあるが、手本になるコードもない。
2. 型の判定は、presolve 後の行を MIPLIB 2017 の 17 の行クラスに分け、そこに列の組の判定を足す、という作りで閾値なしにできる (§2)。256 問を数えると、**集合分割と割り当ての構造が、最も多くの問題に当たる**。この構造は、解なしで負ける問題と主ギャップで負ける問題の両方に多い (§3)。
3. 優先順 (§5) は次のとおり。
   1. **集合分割・割り当ての行を保つ交換の手** (Local-MIP と FJLCG の手として足す)。
   2. **集合被覆・分割の Lagrange の手** (CFT や Wedelin)。
   3. **大 M の離接の手** (2 値を反転させ、連続を LP で直す)。
   4. **施設配置の開閉の手** (add/drop/swap)。
   5. **min-max の目的の二分**。

   時間の添字で区切る relax-and-fix は当たる問題 (cmflsp, irish) が重いが、検出が不確かで、BLOCKLNS が閉じた理由 (時間を食う) と同じ危うさがあるので、後ろに回した。

## 1. 手法の一覧 (調べたもの)

全文は `catalog.md` (333 行) に置いた。中身は以下。

- §1: HiGHS, SCIP, GCG, Gurobi, CPLEX の実装の現状。
- §2: MIPLIB の行クラスの定義。
- §3: 閾値を使わない検出。
- §4.1–4.12: 型ごとの手法の表 (出典、必要な情報、LP の要否、検出の仕方)。
- §5: 実装のメモ。

ここには要点だけ書く。カタログの書誌の一部は記憶によるもので、*(要確認)* の印がある。

| 型 | 代表的な手法 | LP | 汎用ソルバでの実装 |
|---|---|---|---|
| 集合被覆・分割・詰め | CFT (Caprara–Fischetti–Toth の Lagrange + 貪欲 + 固定)、Wedelin の Lagrange、Umetani の 2-flip 近傍、clique 固定 + 伝播 | 不要 | SCIP heur_clique、GCG heur_setcover、Gurobi NoRel (既定では止めてある) |
| 割り当て・GAP | MTHG (Martello–Toth の貪欲)、ejection chain、shift/swap の局所探索、Lagrange (容量を緩める) | 不要 | なし |
| 施設配置 | add/drop/swap、y を固定して x を LP か輸送問題で解く、Lagrange | 部分的 | なし |
| ロットサイズ | relax-and-fix、fix-and-optimize (期間や品目の窓) | 要 (sub-MIP) | SCIP gins の rolling horizon (分解が前提) |
| スケジューリング | 時間添字型: 窓で区切った relax-and-fix。big-M 型: 順序を反転させて LP で直す、indicator の手 | 要 | SCIP heur_indicator / indicatordiving |
| ネットワーク・多品種流 | slope scaling、経路の再配分、容量の固定 + 流れの LP | 要 | なし (我々は mcf.rs を分離器として使っている) |
| ナップサック・ビンパッキング | FFD/BFD、ナップサック DP、core 問題 | 不要 | なし |
| min-max | 目的の値の二分 + 実行可能性の問い、主の値を締める | 不要 | なし |
| 塊の角 (block-angular) | PADM、DPS、DKS、塊ごとの LNS | 要 | SCIP (分解が前提)、Gurobi Partition 属性 (利用者が付ける) |
| グラフ彩色・clique | DSATUR、tabucol、clique の分割 | 不要 | SCIP heur_clique |
| 2 段階確率計画 | シナリオに分けて解き、合意を取る (progressive hedging) | 要 | なし |

CPLEX の polishing (Rothberg 2007) と Gurobi の PartitionPlace は、型を問わない枠組み (解の pool の上の進化、利用者が付けた分割) で、自動の型判定ではない。

## 2. 型の判定 (閾値を使わないやり方)

`classify.py` は MPS か presolve 後の書き出し (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3`) を読み、次を出す。

- **行クラス**: MIPLIB 2017 の順 (empty, free, singleton, aggregation, precedence, variable bound, set partitioning, set packing, set covering, cardinality, invariant knapsack, equation knapsack, bin packing, knapsack, integer knapsack, mixed binary, general linear) で、最初に当たったものを取る。負の係数の 2 値は補って (1−x) として見る。
  rail01 で MIPLIB の統計 (aggregation .444、set partitioning .308、cardinality .22) と一致することを確かめた。最初の版は補いをしておらず、rail01 の 97% をナップサックに入れていた (`class_v1` は捨てた)。
- **列の組の割合** (閾値なし。条件に当たる列の割合をそのまま使う):
  - 割り当て: ちょうど 1 本の分割行に入る 2 値の割合。
  - GAP: そのうち容量の行 (ナップサック) にも入るものの割合。
  - 施設配置: 変数上限の行で 2 本以上の x を縛る y について、縛られる x の割合。
  - 弧: ちょうど 2 本の等式行に、符号が逆で大きさが同じ係数で入る列の割合。
  - 大 M: 2 値 1 本と、符号が逆の非 2 値 2 本からなる 3 列の行の割合。
  - グラフ: 2 列の詰めの行の割合。
  - min-max: 目的が 1 列だけのとき、その列が入る行の割合。

`docs/backlog.md` の方針に合わせて、**型の割合はそのまま「その型の手に回す時間の割合の重み」に使う** (§5)。固定の閾値で入るか入らないかを決めない。どれも presolve がすでに作っている行と列の情報だけで出せる。`classify.py` は Python で 1 問 1 秒もかからない。Rust で書けば、presolve の後に 1 回、行列を 1 度なめるだけで済む。

**測れなかったもの (表には入れていない)**:

- **塊の角**: 連結成分で見た。ほとんどの問題で、全体が 1 つの成分になるか、最大のクラスを抜くと自明な単独の列ばかりが残るかで、意味のある数にならなかった。必要なら Khaniyev (2018) のモジュール性による分割を実装する必要がある。
- **時間の添字**: 均衡行の鎖、precedence の DAG、連続する 1 の並び。
- **2 段階**: 同じ形の塊が、共有する列でつながる形。

この三つは検出できていないので、§3 の数には入っていない。

## 3. 問題の数

対象は rel240d の 240 問、P58、lcgproof の和集合 256 問 (P∖A 16 問、L∖A 3 問)。presolve 後の行列で数えた。presolve 後の列が 0 のとき (academictimetablesmall は presolve 中に解が出る) と、書き出しが出ないとき (markshare2, markshare_4_0) は元の MPS で数えた。

「>0」は、その型の割合が正の問題の数 (甘い数)。「最大」は、その型が問題の中で最大の割合を持つ問題の数 (厳しい数)。GAP は定義上いつも割り当て以下なので、「最大」は 0 になる。

| 型 | 240 (>0 / 最大) | P58 | lcgproof | 全 256 |
|---|---|---|---|---|
| 被覆・分割・詰め | 177 / 69 | 39 / 13 | 16 / 9 | 187 / 72 |
| 割り当て (分割行に 1 回) | 95 / 32 | 20 / 7 | 7 / 1 | 101 / 33 |
| 一般化割り当て (分割 + 容量) | 74 / 0 | 13 / 0 | 5 / 0 | 77 / 0 |
| 施設配置 (y が複数の x を縛る) | 38 / 6 | 4 / 0 | 1 / 1 | 40 / 6 |
| 流れの保存 (弧の列) | 96 / 7 | 21 / 3 | 4 / 0 | 103 / 9 |
| ナップサック・ビンパッキング | 102 / 11 | 24 / 5 | 3 / 0 | 110 / 13 |
| 大 M の離接 | 47 / 4 | 5 / 1 | 1 / 0 | 48 / 4 |
| グラフ (2 列の詰めの行) | 61 / 0 | 5 / 0 | 5 / 0 | 62 / 0 |
| min-max (目的が 1 列) | 26 / 1 | 5 / 1 | 2 / 0 | 26 / 1 |
| 変数の上下限・優先 | 141 / 37 | 28 / 10 | 7 / 0 | 150 / 41 |
| 一般の線形 (混合) | 191 / 73 | 46 / 18 | 13 / 8 | 201 / 77 |

### 3.1 ENOMOTO だけが解を出さなかった問題 (数え直し)

`fails.py` で rel240d の結果を自分で数え直した。数え方は HEAD5 と同じで、def が有限の目的値を持たず、実行不能でもなく、scip_t1, highs, v021, nolcg のどれかが有限の目的値を出したものを数える。

- **1T は 8 問で、HEAD5 の数と一致した。** ns1952667 は誰も解いていないので入らない (前に「9」とあったのは数え違いで、それも確かめた)。
- **4T は自分の規則では 3 問** (app1-2 は v021、bab2 は highs、savsched1 は def が落ちた分で、すでに直してある)。HEAD5 の 4 問との違いは triptim1 だけ。triptim1 は 4T の結果に scip_t1 (1T の回) を入れるかどうかで変わる。scip_t1 を入れれば 4 問になり、HEAD5 と一致する。

| 問題 | 解を出したもの | 型の割合 (上位) |
|---|---|---|
| app1-2 (1T, 4T) | scip / v021 | 一般の線形 .99 (2 段階の形と思われるが、未判定) |
| bab2 (1T, 4T) | highs | 被覆・分割 .94、割り当て .23、GAP .21 |
| cmflsp50-24-8-8 (1T) | highs | 一般の線形 .65、vb .35 (ロットサイズ。時間の添字は未判定) |
| germanrr (1T) | highs | vb .95 |
| irish-electricity (1T) | highs | 一般の線形 .67、vb .19、施設配置 .13、大 M .11 (起動停止の計画) |
| neos-2746589-doon (1T) | highs | vb .65、被覆・分割 .34、弧 .30、割り当て .18 |
| ns1644855 (1T) | scip | 割り当て 1.00、GAP 1.00 |
| rd-rplusc-21 (1T) | 全部 | 割り当て .99、GAP .99 |
| savsched1 (4T) | highs, v021, nolcg | 被覆・分割 .79 (落ちた分で、すでに直した) |
| triptim1 (4T、scip_t1 を入れたとき) | scip_t1 | 一般の線形 .62、被覆・分割 .38、弧 .19、大 M .13 |

誰も解を出していない問題 (1T で 14 問) の型も `shtypes_out.txt` に残した。主なものは次のとおり。

- 割り当て 1.0: neos-1354092、peg (.71)、bohle (実行不能)。
- 被覆・分割 ≥ .9: bab6、supportcase22。
- 施設配置 .95 + 弧 .78: jarama。
- 弧 1.0: supportcase19。
- ナップサック .97: ns1952667。

### 3.2 主ギャップで負けた問題 (他の誰かより悪い。上位)

| 問題 | ギャップ 1T / 4T | 型の割合 (上位) |
|---|---|---|
| satellites2-60-fs | 1.95 / .53 | 割り当て .96、被覆・分割 .84 |
| brazil3 | .85 / .37 | 被覆・分割 .94、割り当て .14 |
| neos-4532248-waihi | .84 / .04 | vb .99、割り当て .97、GAP .92 |
| neos-5107597-kakapo | .80 / .54 | 大 M .97 |
| nursesched-medium-hint03 | .79 / .80 | 被覆・分割 .99 |
| momentum1 | .77 / .41 | 割り当て .83、施設配置 .43 |
| highschool1-aigio | .68 / .56 | 被覆・分割 .94、割り当て .18 |
| trento1 | .65 / .66 | 一般の線形 .94 |
| splice1k1 | .59 / .12 | 被覆・分割 .50、ナップサック .50 |
| neos-3216931-puriri | .42 / .41 | 被覆・分割 .92、割り当て .45 |
| ns1760995 | .41 / – | 割り当て .99、被覆・分割 .98 |
| roi5alpha10n8 | .36 / .24 | ナップサック .50、被覆・分割 .35 |
| CMS750_4 | .27 / – | 大 M .48 |
| glass4 | .25 / – | 割り当て 1.0、大 M .32 |
| tbfp-network | .25 / – | 被覆・分割 1.0、割り当て .96 |
| neos-4763324-toguru | .20 / .12 | 割り当て 1.0 (min-max) |
| neos-4413714-turia | .16 / .18 | 割り当て 1.0 (min-max) |
| academictimetablesmall | .16 / .82 | 被覆・分割 .93、グラフ .22 |
| markshare2 | – / .50 | 一般の線形 1.0 (等式のナップサック + 余り) |
| square47 | – / .45 | 被覆・分割 .96 |
| map10 | – / .04 | 施設配置 .92 |

負けた数は 1T が 76 問、4T が 70 問。全部の一覧は `shtypes_out.txt` にある。

上位 25 問の内訳 (重なりあり):

- 被覆・分割、または割り当てが最大の型の問題: 1T で 17 問、4T で 13 問。
- 大 M が目立つ問題 (kakapo, CMS750_4, glass4, trento1): 4 問。
- 施設配置の問題 (momentum1, map10, irish): 3 問。
- min-max の問題 (turia, toguru): 2 問。

## 4. 我々の手持ち (型ごと)

| 型 | 既にあるもの | 足りないもの |
|---|---|---|
| 被覆・分割・詰め | FJ / FJ2、Local-MIP (lift, breakthrough、**集合分割の行の中の入れ替え `LMIP_SWAP` (既定、cand1113)**)、heur_scip の clique_heur, locks_heur、LCG (clique 伝播)、ALNS-CP の graph 近傍 | Lagrange (CFT / Wedelin)。FJ の側の行を保つ手。分割行どうしをまたぐ 2 段の交換 (ejection chain) |
| 割り当て・GAP | GAPALLOC、Local-MIP、FJLCG | MTHG、ejection chain、2 つの割り当てを互いに取り替える手 (行 2 本の swap) |
| 施設配置 | vbounds_heur, vbounds01、RENS / RINS | 開閉の add/drop/swap と、x を LP で解き直す手 |
| ロットサイズ・時間 | T1PRIMAL、TPRE、ALNS-CP の rins / dins | 時間の窓の relax-and-fix / fix-and-optimize (時間の添字の検出も) |
| 大 M・スケジューリング | heur_shift (shifting)、LCG、alldiff | 2 値の反転 + 連続の LP 修復 (indicator 型の手) |
| ネットワーク | mcf.rs (分離器)、network.rs, hidnet.rs、HNFPRE_LAT | slope scaling、経路の再配分 |
| ナップサック・ビンパッキング | ROWFOLD、twoopt (簡略版) | FFD / BFD |
| min-max | (なし。typegap の候補 B) | 目的の値の二分 |
| 塊の角 | BLOCKLNS (閉じた)、ALNS-CP の graph 近傍 | PADM / DPS (分解の検出がない) |
| グラフ彩色・clique | clique_heur、LCG | DSATUR |
| 2 段階 | なし | シナリオの分解 |
| 型を問わない | ALNS-CP (11 の腕)、crossover, DINS, mutation、LCGPRIMAL、FP、diving、SUBFIX (試作) | — |

## 5. 優先順と、成果 ÷ 秒の腕としての組み込み方

順位は「当たる問題 × 見込みの効き ÷ 作る手間」で付けた。「当たる問題」には、§3 の「>0 / 最大」と、負けた問題での型の割合を使った。「効き」は、カタログの出典と、比較相手が持っていないことから見積もった。

どれも**同じ形で腕にする**。

- 型の割合 s (§2) を腕の事前の重みにする。s が 0 の型の腕は作らないし、回さない。それ以外は FJLCG / ALNS-CP の UCB に入れる。
- 報酬は「目的の改善 (または初めての解) ÷ 使った秒数」にする。今の腕と同じ。
- 腕は FJLCG の時間の枠の中で回す。そうすれば、効かない問題では UCB が時間を絞る。これは BLOCKLNS が閉じた理由 (枠の外で時間を食った) を避けるためで、前提として要る。

| 順位 | 手 | 当たる問題 (256 問中、>0 / 最大) | 負けた問題で当たるもの | 手間 | 腕の形 |
|---|---|---|---|---|---|
| 1 | **分割・割り当ての行を保つ交換** (行の中で 1→0 と 0→1 を対にする 2-flip / swap、ejection chain は 1 段まで)。Umetani の近傍、GAP の shift / swap | 割り当て 101 / 33、被覆・分割 187 / 72 | 解なし: bab2, ns1644855, rd-rplusc、(誰も解いていない: neos-1354092, peg)。ギャップ: satellites2, waihi, momentum1, puriri, ns1760995, tbfp, glass4, turia, toguru, nursesched, highschool | 小〜中 (Local-MIP と FJ の手の種類を 1 つ足す。行の情報はもうある) | Local-MIP / FJ の手の一種にする。腕は増やさず、手の選び方の重みを割り当ての割合にする |
| 2 | **集合被覆・分割の Lagrange** (CFT: 劣勾配、Lagrange の費用での貪欲、列の固定)。報告の 2 位 (Wedelin) と同じ系統 | 被覆・分割 187 / 72 | ギャップ: brazil3, nursesched, highschool, academictimetablesmall, square47, splice1k1。B 型の rail01 / rail02 | 中〜大 (劣勾配と貪欲を新たに書く。LP は使わない) | FJLCG の新しい腕 (Lagrange の乗数を持ち越して続きから回す)。見つけた解は pool と FJ に渡す |
| 3 | **大 M の離接の反転 + 連続の LP 修復** | 大 M 48 / 4 | ギャップ: kakapo (.80)、CMS750_4、glass4、trento1。解なし (4T): triptim1 | 中 (2 値を決めた後の連続の LP は、既存の sub-LP の道具で解ける) | ALNS-CP の近傍の一種 (大 M の行の 2 値を反転させた近傍) |
| 4 | **施設配置の開閉** (y の add / drop / swap と、x の LP) | 施設配置 40 / 6 | ギャップ: momentum1, map10, irish。誰も解いていない: jarama | 中 | ALNS-CP の近傍 (y だけを動かし、x は自由にする) |
| 5 | **min-max の目的の二分** (目的の列の上限を締めて、実行可能性を FJ / LCG に問う) | min-max 26 / 1 | ギャップ: turia, toguru | 小 | FJLCG の腕。typegap の候補 B と同じ |
| 6 | 時間の窓の relax-and-fix / fix-and-optimize | 未判定 (時間の添字の検出が先に要る) | 解なし: cmflsp, irish、(germanrr?) | 大 (検出と sub-MIP の両方) | ALNS-CP の近傍 (窓) |
| 7 | 固定費ネットワークの slope scaling | 弧 103 / 9 | 解なし: doon。ギャップ: atlanta-ip, netdiversion | 大 (LP を繰り返す) | FJLCG の腕 |
| 8 | FFD / BFD、ナップサック DP | ナップサック 110 / 13 | ns1952667 (報告の 9 位、DP)、crypt (実行不能かもしれない) | 小〜中 | 開始解の作り方の一つ |

### 補足

- **1 位を先頭にした理由**: 当たる問題が最も多く、解なしとギャップの負けの両方に当たる。比較相手 (HiGHS 1.16、SCIP 10) はどちらもこの型の交換の手を持たない。
- **訂正 (2026-12-18、送った後に気づいた)**: 初めの版で「Local-MIP には分割行を保つ対の手がない」と書いたのは誤り。Local-MIP には `ENOMOTO_MIP_LMIP_SWAP` (src/mip/localmip/swap.rs、2026-11-12 から既定、analysis/binheur_20261111) があり、集合分割の行 (等式・0-1・係数が同じ・Σ = 1) の中で 1 を立てる列を入れ替える組の手を、違反行の tight move に相手を付ける形ですでに持っている。したがって 1 位の中身は「足す」ではなく、(a) FJ の側に同じ手がないこと、(b) 2 つの割り当てを互いに取り替える手 (2 本の分割行で同時に入れ替える swap) と ejection chain がないこと、(c) 今の組の手が違反行の tight move から始まる (違反がない時は目的の行からだけ) ので、目的を良くする入れ替えの探し方が狭いこと、のどれが止まりの元かを 1 問で確かめてから決める (GZRx の受け持ち、12-18 から)。
- 2 位は、報告 (12-11) の 2 位と同じ系統。報告が書くとおり、rail01 と rail02 は純粋な被覆ではない (aggregation が 44%)。そのため、効くのは nursesched や highschool のような被覆・分割が 9 割を超える問題のほうになる見込み。
- **作らない方がよいもの**: 塊ごとの LNS (BLOCKLNS)。分解の検出ができておらず、閉じた結果もある。分解が要る PADM / DPS も同じ理由で後に回す。

## 6. ファイル

| ファイル | 中身 |
|---|---|
| `catalog.md` | 手法の一覧の全文 (§1 の元)。下調べの subagent が作ったもの |
| `classify.py` | 行クラスと列の組の割合を出す |
| `drive.py` | 問題ごとに、取ってくる → 元を分類 → presolve 後を書き出す (1T、`ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=1`) → 分類 → 消す |
| `class.jsonl` | 256 問の、元と presolve 後の分類の結果 |
| `probs.json` | 問題の集合 (all / A=240 / P=P58 / L=lcgproof) |
| `fails.py` | rel240d の結果から、解なしの問題と主ギャップで負けた問題を数える |
| `shtypes.py`, `shtypes_out.txt` | 型の割合、数の表、負けた問題の型 |

再現の手順:

```
python3 drive.py <作業 dir>
python3 fails.py ...
python3 -I shtypes.py <作業 dir>
```

`shtypes.py` は `types.py` という名前だと標準ライブラリを隠すので、この名前にした。

## 7. 型の判定の部品 (src/mip/structype.rs、2026-12-18)

HEAD5 の依頼 (利用者の依頼「構造を使う解探しをそれぞれ試作」) を受けて、優先順 1〜8 の試作で共通に使う部品として、2 節の判定を Rust に移した。

- `structype::analyze(p: &MipProblem) -> StructType` は、O(非零の数) で次を返す。
  - `row_class`: 行ごとの型。MIPLIB 2017 の 17 種類 (`RowClass`)。
  - `class_count`、`class_share(c)`: 型ごとの数と割合。
  - `shares`: 型の割合 (`TypeShares`)。欄は setppc、assign、gap、facility、arc、knap、bigm、edge、minmax、vb、general で、どれも 0〜1。`named()` で名前と値の組になる。
  - `partition_rows`、`partition_deg`: 集合分割の行と、列ごとに入っている集合分割の行の数。
  - `binary`: 2 値の列か。
- 診断 `ENOMOTO_MIP_STRUCTYPE_DEBUG=1`: 前処理の最後 (`build_prestruct` の入口、サブ MIP は除く) で 2 行出す。動きは変えない。
- Python 版と比べた結果:
  - glass4 と kakapo は全部の欄が一致した。
  - satellites2-60-fs は行の型と arc の割合が違った。原因は判定の違いではなく、比べた問題の段の違い。Rust は従属な等式を消す前 (DEPDROP の前) の行で数え、Python は消した後の書き出し (`DUMP_PRESOLVED3`) で数えている (行が 14650 と 14061)。
- 直した誤り: Python 版は、Σ x ≥ 1 の被覆の行を ≤ の向きに直してから調べていたので、invariant knapsack と判定していた。被覆を先に見るように直した (`classify.py` も同じに直した)。どちらも「被覆・分割・詰め」の集まりに入るので、3 節の表の数は変わらない。

## 8. 優先順 1 の前提を確かめる (2026-12-18、GZRx)

確かめたのは、「分割・割り当ての行を保つ交換の手がないことが、止まりの元か」という前提。この台で 300 秒の診断の回を回した (`ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_LOCALMIP_DEBUG=1`、既定のまま)。計測ではない。

| 問題 | T | 目的 (300 s) | 暫定解の出どころ | Local-MIP の組の手 (`LMIP_SWAP`) |
|---|---|---|---|---|
| satellites2-60-fs (最適 −19) | 1 | 18 | 木 0.2 s (80)、locks 88.7 s (18) | Local-MIP は前処理の中の 0.78 秒だけ (PRECHAIN L の上限 5 s) |
| satellites2-60-fs | 4 | 3 | LCG のスレッドだけ (41 → 24 → 16 → 5 → 3) | 4 スレッドで組の手 計 9 万回。違反は目的の行だけ。改善 0 (FJLCG の 3 本とも Local-MIP 0/1、磨き 1〜2 巡で改善なし) |
| ns1760995 (最良 −549) | 1 | −253.6 | 木 0.58 s だけ | 根の LP が 300 秒で終わらない (ノード 0)。Local-MIP は前処理の中の 1.7 秒で解なし |
| ns1760995 | 4 | −489.1 | **Local-MIP 76.5 s (−253.6 → −488.7)**、LCG のスレッド 90 s | 組の手 計 3 千回 |

前提は外れた。

- 交換の手は既にあり (`LMIP_SWAP`)、satellites2 の 4T では 9 万回使われている。そのうえで目的が良くならない。satellites2 で効いているのは LCG のスレッド。
- ns1760995 では、Local-MIP は 4T で効く (1 回の磨きでギャップの大半を詰める)。一方 1T では、根の LP が終わらない間 Local-MIP に時間がまったく回らない。

**1T の負けの多くは、手の種類の問題ではなく、時間の配り方の問題に見える。** FJLCG (`c`) は 4T の PRECHAIN のスレッドだけで動き、1T は動きを変えない。

そのため、1 を「新しい手を足す」から、次の二つに変える案を HEAD5 に出した (返事待ち)。

- (i) **1T でも、根の LP と FJLCG (Local-MIP と LCG の腕) を成果 ÷ 秒で時分けする。** 重みは structype の割合 (assign と setppc) を事前に使う。
- (ii) satellites2 型 (Local-MIP が効かず LCG が効く) については、2 本の分割行をまたぐ交換を足すかどうかを、(i) の後に決める。

## 9. 構造を使う腕の口 (XArm) と、1T の交互の連鎖 `ENOMOTO_MIP_FJLCG1T` (2026-12-18、GZRx)

HEAD5 経由の利用者の判断で、8 節の (i) で進める。あわせて、ほかの子の腕 (2 Lagrange Gzxc、6 relax-and-fix FK7C、8 FFD・DP FKBv) が 1T でも同じ枠で回る口を先に決めた。

### 9.1 腕の口 (src/mip/fjlcg.rs、7958d4100f)

- `trait XArm { run(&mut self, &XCtx) -> Option<解>, needs_best, dead }` と、登録の関数 `fjlcg::xarms`。各腕は自分の `xarm(sp, &StructType, seed)` で作り、xarms に 1 行で登録する。
- 腕の番号: 4 LAGR (Gzxc)、5 MINMAX (FinV、手で配線)、6 BINPACK (FKBv)、7 RNF (FK7C)。NARM = 8。
- 点数の重みは型の割合 (structype)。割合が 0 なら腕を作らない。
- prechain.rs の worker の側 (選び・回し・成果の記録) は GZRx が配線した。登録がなければ動きは変わらない。
- 暫定解なしで回す組み立ての腕 (`needs_best = false`) があるときだけ、解が出る前から腕の配分 (`l` の形) で選ぶ。

### 9.2 `ENOMOTO_MIP_FJLCG1T` (src/mip/fjlcg1t.rs と prechain.rs の `Baton`、既定は切)

- 1T で、PRECHAIN の worker を 1 本立てる。主と worker はバトンで交互に動き、同時に動く CPU は常に 1 本。
  - worker は、渡された期限まで腕を回す (腕の `t_end` もその期限で切る)。区切りで休んで主に返し、主はその間待つ。
- 渡す所:
  - 根の LP の反復の合間 (`cancel::with_yield`。PRELCG の根の LP の LCG の合間の呼び口にも 1 行足した)。
  - 根のカットの各ラウンドの受け取り口。
- 渡す秒 (新しい閾値なし):
  - worker の取り分 w = (当たった回 + 2 m0) / (回 + 2)。当たりは、1 回の間に連鎖の最良が良くなったこと (T1PRIMAL の h と同じ)。
  - 事前の m0 = 1 − (general linear の行の割合)。型の割合はこの事前にだけ使う。
  - 根に入ってからの主の秒を T、worker が使った秒を S とする。貯え w T − S が腕の 1 回の長さ (FJ の 1 切れ、0.2 秒) 以上になったら、貯えを全部渡す。
- 根に入って連鎖を付け替えたら、主の暫定解をすぐ worker に渡す (根の LP の間は受け取り口を通らないため)。
- 木に入るとき (根のカットのループの終わり) に、今の 4T と同じく連鎖を止める。
- worker の打ち切りは、求解の期限まで延ばす (時間は渡す秒で決まるため)。
- 直した不具合: 1T では PARHOLD の空きのコアが 0 なので、worker に `SEARCH_ID` の印を付けると休んだままになり、主が待ち続けて止まった。交互の連鎖では印を付けないようにした。

### 9.3 手元の確かめ (この台、診断の回。計測ではない)

| 問題 (1T) | 既定 | FJLCG1T=1 |
|---|---|---|
| ns1760995 (300 s) | −253.6 | **−269.5** (Local-MIP が 135 s に。2 回で worker 46 s、成果 0.65) |
| satellites2-60-fs (300 s) | 18 (locks 88.7 s) | 18 (locks 122 s。worker 15 s、成果 0、取り分は 0.29 まで下がった) |

ns1760995 の 4T は −489 なので、1T ではまだ届かない。最初の 1 回 (版の用意: FJ_P3 の問題・Local-MIP を作る 9 秒ほど) が長く、貯えの 1 回の長さがそれに引きずられて、渡す回が 2 回だけになった。

易しい問題 (P58 から 8 問、1T、120 s)。値は 既定 → FJLCG1T、秒:

- 10teams 3.6 → 3.9
- air03 5.0 → 6.4
- dcmulti 1.34 → 1.42
- mzzv42z 23.8 → 24.1
- nubu 3.7 → 3.5
- roll3000 57.4 → 54.5
- **30n20b8: 時間切れ → 67.9 (最適)**
- timtab1 63.0 → 59.9

目的値はどれも一致した。

### 9.4 直したところ (push の後、同じ日)

ns1760995 1T (300 s) を、直すたびに回した。

| 版 | 渡した回 | worker の秒 / 根の LP の秒 | 当たり | 目的 |
|---|---|---|---|---|
| a: 1 回の長さ = 直前の 1 回の秒、成果 = 改善の相対の量 | 2 | 46 / 134 | 成果 0.65 | −269.5 |
| b: 1 回の長さ = FJ の 1 切れ | 9 | 26 / 128 | 成果 0.80 | −253.6 (worker の解 12 本はどれも主より悪く、受け付けられず) |
| c: b に加えて、根の始めに主の暫定解を渡す。成果を当たり (0/1) にする | 7 | 24 / 120 | 0 / 7 | −253.6 |

- a の −269.5 は、worker が自分の系統 (−95 から) を磨いた結果、たまたま主を越えたもの。
- b で、主の暫定解 (−253.6、0.7 s) が worker に渡っていないことが分かった。根の LP の間は受け取り口を通らないため。c で、根の始めに渡すように直した。
- c では、24 秒の worker の時間で主の解を越えられなかった。取り分は外れのたびに下がる (7 回で 0.22)。4T では、Local-MIP が 1 スレッドを 76 秒使って −253.6 → −488.7 にしている。1T で同じ所まで行くには、取り分の事前 (重み 2) がその秒数に届くまで続かない。
- 取り分の形 (成果 ÷ 秒の貯え) はそのままにして、計測で当たる問題の分布を見てから決める (HEAD5 に台を頼んだ)。
- 確かめ (版 a のコード):
  - fuzz 1T 14 種 (`fuzz1t.sh 1`) で誤答 0 (REFBAD は fuzz_tiny の種 134 だけで、いつもと同じ)。
  - cargo test 通過。
  - check_default (既定の道筋) は 6 問とも一致。
  - b・c の直しは、試作を入れたときの時間の配り方と渡す時期だけを変える。

## 10. 型の割合の直しと注 (2026-12-18 の夕方)

### 10.1 施設配置の割合に、集約した結びつきの行を足した (GtBL の依頼、HEAD5 経由)

- 足した行の形は Σ a_j x_j ≤ M y + b。2 値の列 y がちょうど 1 本で、ほかの列 (2 値でない、2 本以上) の係数はどれも y と逆の向き (≤ の形に直して x は正、y は負)。
  - IBAGG の型の行で、y = 0 で x をまとめて締める (変数上限の行の集約の形)。
- neos-848589 には変数上限の行がなく、この形の行しかない。そのため施設配置の割合が 0 になり、GtBL の施設配置の近傍が回らなかった。直した後は 0.9986。
- `structype::analyze` だけを直した。Python 版 (`classify.py`) と 3 節の表は、変数上限の行だけの数え方のまま。
  - 3 節の表の「施設配置」は、この形の問題の分だけ少なく出ている。
- cargo test に、この形の 1 問を足した。

### 10.2 被覆・分割・詰め (setppc) の割合の注 (Gzxc の Lagrange の結果から、HEAD5 の依頼)

setppc の割合が 9 割を超える問題は多い。ただしこの割合は、詰め、cardinality、2 文字の含意 (x ≤ z を補変数で x + z̄ ≤ 1 と見たもの) の行を含めた数え方である。CFT がそのまま効く「費用が被覆の列にある純粋な被覆」の割合ではなかった。

- brazil3 と highschool1-aigio: 目的が 1 列だけで、被覆の列の費用は 0。
- nursesched: 費用は罰金の列にあり、被覆の行は含意の連鎖になっている。
- rail01: aggregation が 44%。

そのため Gzxc の Lagrange の腕 (A_LAGR) は効かず、閉じた。詳しくは `lagrange.md` の 2・3 節を参照。5 節の優先順 2 の「当たる問題 187 / 72」は、この意味で多く見積もっていた。

## 11. FJLCG1T の比べの計測 (2026-12-18〜19、FPUQ・GtTw・GtBL・Gzxc)

- 条件: def と f1t (`ENOMOTO_MIP_FJLCG1T=1`) を、1T・600 秒・種 1 で比べた。台本は `run.py K`、分担は `f1t_shards.json`。
  - 結果は `res_f1t_s0..3.jsonl` の 278 行 (139 問 × 2) で、crash は 0。
  - 同じ問題の 2 本は、どの組も同じ台・同じ版で回した。途中で取り込んだ版は台によって違う (行ごとに commit 欄がある)。
- 集計: `agg_f1t.py` (出力は `agg_f1t_out.txt`)。

| 組 | 問題 | 解けた数 def / f1t | 両方最適の時間の比 f1t/def (95% 区間) | 時間切れを含む問題の最後の目的値 (f1t が良い・同じ・悪い) | 主の積分の和 def / f1t |
|---|---|---|---|---|---|
| 目標 (rel240d 1T の主ギャップ負け 76 + 解なし 8) | 84 | 1 / **3** (glass4・traininstance6) | 1 問だけ | **31・29・17** | 7765.7 / **6141.7 (−21%)** |
| P58 (目標と重ならない分) | 55 | 49 / 49 | 1.044 [0.963, 1.134] | 2・3・1 | 34.1 / 34.9 |

- 目標の組で大きく良くなった問題:
  - kakapo 18747 → 6597、splice1k1 −121 → −178、momentum1 501289 → 469560、CMS750_4 333 → 252
  - turia 93.5 → 83.8、waihi 73.9 → 65.1、roi5alpha10n8 −35.0 → −40.7、neos-873061 135.2 → 115.4
  - germanrr は解なし → 4.79e7 (解を出した)
- 悪くなった問題 (17 問) のうち大きいもの:
  - satellites2 −7 → 18、brazil3 133 → 188、neos-848589 4085 → 5832、map10 −472 → −424
  - ほかは 1〜3% の差
- P58 で 1.25 倍より遅かった問題 (秒):
  - 30n20b8 50.8 → 132.6、mas76 15.9 → 42.9、timtab1 69.5 → 183.2、noswot 8.2 → 20.5、mas74 247 → 364
- P58 で 0.8 倍より速かった問題 (秒):
  - neos-911970 145.5 → 42.6、neos5 179 → 125、neos17 17.9 → 11.0
- 30n20b8 と timtab1 は、手元の 120 秒の回 (9.3 節) では f1t のほうが速かった。木の道筋が変わったことによる揺れが大きい。
- 注: 「良い・悪い」と主の積分の向き (最小化・最大化) は、両方の最後の目的値と暫定解の履歴の向きから推している。MIPLIB の最大化の問題は少ないが、確かめは要る。
- 見立て:
  - 解の悪い (時間切れの) 問題では、はっきり良い。主の積分が 21% 減り、良い 31 対 悪い 17。
  - 易しい問題の時間は区間が 1 をまたぐ (1.044)。ただし、木の道筋が変わって 2 倍前後遅くなる問題が 4 問ある。
  - 既定にするかどうかの判断材料は、種 2 での再現と、P58 の遅い 4 問の中身 (渡した秒が多すぎたのか、道筋の揺れか)。
