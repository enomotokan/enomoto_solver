# CP-SAT の前処理のうち、当方に無い・弱いものの洗い出し (2026-12-02)

親 (HEAD5) の依頼 (利用者の指示「比較で参考になりそうなものの調べを全て始める」の 1 つ)。CP-SAT (ortools 9.15.6755) の前処理を
段・rule ごとに数え、同じ問題で当方の前処理の結果 (行・列・非零) と比べて、CP-SAT の方が大きく縮める問題と、その差がどの仕組みから
来るかを当方の前処理と対応づけ、取り入れる案を並べる。ほかの子の受け持ち (線形の行を論理の制約に言い換える → Gm3w
analysis/lcg_20261202、共通部分のくくり出し FindBig*LinearOverlap → JhRi analysis/factor_20261202) は除く。

## 1. 設定

- 問題: analysis/cpsat_20261202 の 249 問 (240 問と P の 58 問の和から、実行不能が既知の問題を除いたもの)。
- 台本: `pre.py` (1 問ずつ CP-SAT → 当方、ソルバーは同時に 1 つ、再開できる)。結果は `res.jsonl` (1 問 1 行)、集計は `summ.py` → `summ.txt`。
  全ログは `logs/` (コミットしない)。`python pre.py res.jsonl --reparse` で logs/ の当方のログを読み直して数えを書き直せる (解き直さない)。
- CP-SAT: model_builder で MPS を読み、`num_workers:1 random_seed:1 log_search_progress:true stop_after_presolve:true max_time_in_seconds:120`。
  MPModel から CP-SAT のモデルへ移すときに glop の LP 前処理 (`glop::...Preprocessor` の行、以下「glop 段」) が入り、その後に CP-SAT 自身の
  前処理の段 (`[DetectDominanceRelations]` など) が回る。前処理の後の大きさはログの `PresolvedNumVariables`・`PresolvedNumConstraints`・
  `PresolvedNumTerms`、仕組みごとの量は段の行の `#名前=数` と `Presolve summary` の rule ごとの回数から取る。
- 当方: 既定 (ビルド 2068aec39 以降の本体、1 スレッド) を `ENOMOTO_MIP_LOG=1` で走らせ、`MIP: solving the root LP` が出たところで止める
  (根の前処理が済んだところ)。前処理の後の大きさは、成分に分けて解く経路 (COMPSPLIT) の前の最後の `MIP: presolve: rows a -> b,
  free columns c -> d, nonzeros e -> f` の行 (使わなかった「presolve again」は除く)。プロービング・支配される 0-1 列の固定・平行な行と列・
  同値の対などもログの行から取る。早い FJ が最適を示して根の LP の前に終わった 4 問 (decomp2 など) も前処理の行は取れている。
- 比べから外したもの (summ.py):
  - CP-SAT が前処理で止まらなかった 21 問: 実行不能と誤る 11 問・`MODEL_INVALID` 10 問 (連続変数を整数に倍率をかけて置き換えると、
    行の範囲が空になる。例 qiu・neos-848589・buildingenergy)。
  - 段階 1 で CP-SAT が既知の値と食い違った問題 (合わせて 23 問。上の 11 問と、最適値の違う roi2alpha3n4・supportcase7・sct2・gmu-35-40 など 12 問)。
    これらは CP-SAT のモデルが元の問題と同じでないので、前処理の量も当てにならない。たとえば roi2alpha3n4 は CP-SAT の前処理で
    6816 → 126 列 (`dual: fix variable` 5236 回) まで縮むが、最適値 0 を返す (正しくは −63.208)。
  - 残り **216 問** (0-1 だけ 46・一般整数を含む 41・連続変数を含む 129) を比べた。
- 注意: 連続変数を含む問題では、CP-SAT は連続変数を整数に置き換え、小数の係数を近似してから前処理する。段階 1 で食い違わなかった問題でも、
  縮み方の一部はこの近似から来うる (例: `linear: divide by GCD`)。**元の問題と同じものを比べているのは 0-1・整数だけの 87 問**。
  行の数は表し方が違う (CP-SAT は節・含意・ExactlyOne・enforcement 付きの線形に分ける) ので比べに使わない。非零も CP-SAT は節の
  リテラルを含む項の数で、参考にとどまる。

## 2. 前処理の後の大きさの比べ (summ.txt。比 = (CP-SAT + 1) / (当方 + 1)、1 未満は CP-SAT の方が小さい)

| 型 | 問題 | 列の比の幾何平均 | CP-SAT が 0.9 倍未満 | CP-SAT が 1.1 倍超 | 非零 (項) の比 | 元からの列の残り: glop 段 / CP-SAT / 当方 |
|---|---:|---:|---:|---:|---:|---|
| 全部 | 216 | 1.051 | 42 | 23 | 0.916 | 0.899 / 0.619 / 0.589 |
| 0-1 だけ | 46 | **1.404** | 5 | 7 | 1.116 | 0.955 / 0.611 / 0.435 |
| 一般整数を含む | 41 | 0.988 | 9 | 2 | 0.968 | 0.897 / 0.559 / 0.566 |
| 連続変数を含む | 129 | 0.966 | 28 | 14 | 0.839 | 0.881 / 0.642 / 0.664 |

- 全体では当方の前処理の方がやや多く列を減らす。0-1 だけの問題では当方が大きく勝つ (ex10 12 列 vs 15099・neos-960392・neos-957323・
  neos-631710・hypothyroid-k1。どれも当方の列挙・同値・HNF などの効き)。
- **CP-SAT の方が 0.9 倍未満に縮める問題が 42 問**ある。0-1・整数だけでは 14 問: nu25-pr12 (1581 vs 4730)・cod105 (409 vs 1024)・
  neos-3083819-nubu (2329 vs 4303)・cryptanalysiskb128n5obj16・highschool1-aigio (25810 vs 44899)・bnatt400・neos8・decomp2・air03・
  lectsched-5-obj・sorrell3・k1mushroom・neos-3381206-awhea。連続変数を含む主なもの: traininstance2 (419 vs 2599)・traininstance6 (266 vs 1188)・
  map10・map16715-04・neos-827175・neos-5107597-kakapo・irish-electricity・atlanta-ip・supportcase12・mas76・mas74・piperout-27・piperout-08。
  問題ごとの表は summ.txt の「CP-SAT の方が列を大きく減らす問題」。

## 3. 差がどの仕組みから来るか (summ.txt「仕組みごとの CP-SAT と当方の数え」と、問題ごとのログ)

数えの意味は両者で少し違う (CP-SAT の回数は rule を当てはめた数で、消えた列の数ではない)。

| 仕組み | CP-SAT (段・rule) | 当方の対応 | 比べ (216 問) |
|---|---|---|---|
| 変数どうしの支配で固定 | DetectDominanceRelations (`domination: fixed to lb/ub`) — 0-1 に限らず、一般整数・(整数化した) 連続も。at most one の中の支配・含意の追加もする | `dominated_binary_fixings` (DOMCOL・PRED・REV、0-1 だけ、src/mip/mod.rs)。**固定が自由な列の 10% (`ENOMOTO_T_MIP_DOMCOL_MIN_FRAC`) に満たなければ捨てる** | CP-SAT が固定 23 問 (31730)、当方が使った固定 7 問。当方が見つけて捨てた問題 29 (irish-electricity 5444・blp-ar98 1539・n3div36 1518・rail01 624・neos-3083819-nubu 285・mzzv42z 251・nu25-pr12 172 など)。CP-SAT だけが固定: rail02 26022・neos-5093327-huahum 1085・atlanta-ip 752・mas76 50・mas74 30 など |
| 支配から含意を足す | `domination: added implications`・`in at most one`・`in exactly one` | なし | CP-SAT 67 問 (526255 回): netdiversion・rail507・fast0507・nw04・neos-787933・atlanta-ip・decomp2・nu25-pr12・air03 |
| 双対の固定 | `dual: fix variable` (ロックの数による固定と、TODO の「1 本だけの妨げる行」の数えあり) | dualfix・dualpropagate など (src/presolve/) | ロックの固定は当方もするがログに数えが出ないので回数は比べられない (列の数の比べには入っている) |
| プロービング | Probe (全段で probed 968 万、fixed_bools 39597、equiv 17561、new_binary_clauses 1925 万) | probing (implication の表と 0-1 の固定・同値)、LP probing、列挙 | 固定: CP>当 40 問 (highschool1-aigio 3010/0・drayage-25-23 2249/0・mzzv42z 3482/1281・traininstance2 2267/264・nu25-pr12 338/0・neos-3381206-awhea 306/0 など)。同値: CP>当 31 問 (atlanta-ip 3310/30・decomp2 3136/0・highschool1-aigio 1981/0・nu25-pr12 1450/0・cbs-cta 536/0)。和は当方が多い (固定 55911・同値 152764、列挙の効く問題で大きい) |
| プロービングの量 | 決定的な時間 (dtime) の枠で全 0-1 を数回 | 最初のプロービングが 0-1 の一部だけ: 61 問 (s250r10 48/270112・highschool1-aigio 9648/44687 など) | 大きい問題では CP-SAT も Probe を回さない (probed 0) ので、差が出るのは中くらいの問題 (highschool1-aigio・nu25-pr12・traininstance) |
| 重複した列 | DetectDuplicateColumns (同じ列を 1 つの変数にまとめ、整数は値域の和の変数にする) | parallelcols (`parallel columns merged`) | CP>当 10 問: 30n20b8 2878/0・irish-electricity 1913/61・piperout-27 557/0・piperout-08 291/0・swath1・swath3 60/0・nw04 40/0・nu25-pr12 19/0 |
| 重複した行 | DetectDuplicateConstraints (`duplicate: removed constraint`・右辺の違う組は `merged rhs` で 1 本の範囲に) | parallelrows (`merged N parallel rows`、右辺の違う組も範囲にまとめる) | CP-SAT の数えは節に言い換えた後の重複も含むので多め。右辺の違う組の併合は当方もしている (kakapo: CP 3237・当方 3192) |
| 1 列だけ違う行の組 | `dual: equivalent Boolean in near-duplicate constraints` (FindAlmostIdenticalLinearConstraints など) | なし | CP-SAT 11 問: neos-5107597-kakapo 1432・lectsched-5-obj 1371・net12 385・academictimetablesmall 75・comp21-2idx 58 |
| 対称性で前処理の中で固定 | `symmetry: fixed to false in general orbit` (軌道が at most one / exactly one に入るとき、1 つを残して偽に固定) と軌道の順序づけの含意 | 対称性は木の中の orbital fixing・orbitope・lex-leader で扱い、根の前処理では固定しない (cod105: 11 生成元・1 軌道、固定 0) | CP-SAT 45 問 (19147): s100 10332・square41 2860・co-100 1340・s250r10 835・cod105 614・proteindesign122trx11p8 576・neos-1456979 275 |
| 2 変数の等式の代入 | `affine: new relation` (x = a·y + b を代入) | doubleton・aggregator (postsolve の段数で見える) | traininstance6 (CP 8018・当方の postsolve 8012) のように同程度。差は主に別の仕組み (下) から |

問題ごとに見た主な差 (logs/):

- nu25-pr12 (整数、1581 vs 4730): CP-SAT はプロービングで 338 固定・1450 同値 (当方 0・0)、支配で 611 固定 (当方は 172 を見つけて 10% 未満で捨てた)、
  重複列 19。
- cod105 (0-1、409 vs 1024): 対称性で 614 固定 + at most one の扱い。当方は根で固定 0。段階 1 で当方 32.6 秒・CP-SAT 3.2 秒。
- neos-3083819-nubu (整数、2329 vs 4303): 支配で 1562 固定 (当方は 285 を見つけて捨てた)、affine 3234。
- highschool1-aigio (整数): プロービングで 3010 固定・1981 同値。当方は 44687 中 9648 しか調べず 0。
- traininstance2・6 (連続あり): プロービングの固定が CP-SAT 2267・1790 (当方 264・897) と右辺の違う重複行の併合。
- neos-5107597-kakapo (連続あり): 1 列だけ違う行の組から 1432 の同値 → affine で 1489 列が消える。
- mas76・mas74 (連続あり): 一般の支配で 50・30 固定 (当方 0)。段階 1 では当方の方が速い (mas76 当方 23 秒で最適・CP-SAT 時間切れ)。
- 30n20b8・piperout-27・piperout-08: 重複列 2878・557・291 (当方 0)。

## 4. 当方に無い・弱いもの (見込みと手間で並べる。どれも閾値なし・スレッド数によらない形で考える)

1. **支配される列の固定の 10% の判定を外す形の見直し** (手間: 小)。当方は 29 問で支配される 0-1 列を見つけて捨てている
   (irish-electricity 5444・blp-ar98 1539・n3div36 1518・rail01 624・neos-3083819-nubu 285・nu25-pr12 172 …)。CP-SAT は閾値なしで固定する。
   判定は「少しの固定で根のカットの流れが変わり遅くなる」(nw04・nu25-pr12・fiber、docs/improvement_history.md 2026-11-18) ために入れた
   普通の if で、閾値なしの方針に合わない。案: 固定は常に使い、遅くなる理由 (前処理のかけ直しの有無・根のカットの流れ) を切り分けて、
   かけ直しをしない・固定の後の問題の形だけで決める、など閾値を置かずに害を消す形を探す。測り方: 固定のあった問題 × 種 1〜3 の前後比べ。
2. **プロービングの強さと量** (手間: 中、見込み: 40 問で固定、31 問で同値が CP-SAT より少ない)。CP-SAT は線形の行を通した完全な伝播で
   0-1 を試し (`new_binary_clauses` を足しながら)、同値を見つける。当方は nu25-pr12・decomp2・highschool1-aigio で 0。案: (a) 当方の
   probing がどの行を通して伝播しているかを nu25-pr12・decomp2 で確かめ、CP-SAT が見つけた同値 (例 nu25-pr12 1450) を当方が見落とす理由を
   特定する。(b) 調べる 0-1 の数を件数の上限でなく、非零の数に比例した仕事量の枠で決める (highschool1-aigio 9648/44687)。
3. **対称性による前処理の中の固定** (手間: 中、見込み: 45 問、s100・square41・co-100・cod105 で大きい)。軌道が at most one (または exactly one)
   の行に入るとき、軌道の 1 つを残して 0 に固定する (CP-SAT の `fixed to false in general orbit`)。当方の対称性の検出 (生成元・軌道) は
   すでにあるので、根で軌道と集合詰め込み・分割の行の包含を見る段を足す。木の中の orbitope・orbital fixing との両立 (同じ対称性を二重に
   使わない) の確かめが要る。
4. **一般の列 (一般整数・連続) の支配** (手間: 中〜大、見込み: 23 問で CP-SAT が固定、rail02 26022・huahum 1085・atlanta-ip 752・mas76 50)。
   当方の `dominated_binary_fixings` は 0-1 だけ。Gamrath ほか (2015) の支配列 (境界の締めも含む) の形に広げる。rail02 は 0-1 だけの問題 (270869 列) なのに
   当方は 0 本 (`0 dominated binaries fixed`) なので、当方が見つけない理由 (候補の探し方 REV の行の選び方) をまず確かめる。
5. **重複した列の併合の取りこぼし** (手間: 小〜中、見込み: 10 問、30n20b8 2878・piperout-27 557・piperout-08 291)。当方の parallelcols が
   これらを併合しない条件 (整数列どうし・費用の比・境界) を確かめ、整数列は値域の和の新しい列にまとめる (CP-SAT の形) か、片方を固定できる
   場合に限る。
6. **1 列だけ違う行の組からの同値** (手間: 小〜中、見込み: 11 問、kakapo 1432・lectsched-5-obj 1371・net12 385)。2 本の行が 1 つの 0-1 列を除いて
   同じなら、双対の議論でその 2 列を同値にできる場合がある (CP-SAT `dual: equivalent Boolean in near-duplicate constraints`)。行から 1 項を
   抜いたハッシュで候補を探す。
7. **支配からの含意の追加** (手間: 中、見込み: 67 問、集合被覆型で多い)。固定まで行かない支配 (x が y を支配) を `y ≤ x` の含意として
   クリーク・含意の表に足す。根の伝播・カットにどれだけ効くかは測らないと分からない (CP-SAT は節として使う)。
8. 探索中の前処理のかけ直し・近傍探索の小さな問題の前処理し直し: 当方も再スタートでかけ直し、sub-MIP でも前処理をする (submip の経路)。
   前処理だけの計測では比べられないので、ここでは扱わない。

連続変数を含む問題の差 (traininstance・map10 など) は CP-SAT の整数化の近似と混ざるので、取り入れる前に整数だけの問題で効きを確かめる。
