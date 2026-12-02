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

## 5. 試作 (既定オフ) と前後比べ (proto.py → res_proto.jsonl、proto_summ.py → proto_summ.txt)

ビルド cf29615023。確かめ: cargo test 通過、check_default 全部一致 (試作オフで既定の道筋は変わらない)、`scripts/mip_fuzz_vs_highs.py 300` を
4 つ (DOMCOL_ALL・PROBE_EQUIV_ALL・SYMAMO・DOMIMPL) を全部オンで誤答 0、DOMGEN オンで誤答 0。
前後比べは腕ごとに効きそうな問題だけ、{1T, 4T} × 種 1 × 60 秒 (74 回)。既知の最適と違う最適は 0 回。

| 試作 (環境変数) | 中身 | 効いた量 | 前後 (def → 試作) | 判断 |
|---|---|---|---|---|
| 1. `ENOMOTO_MIP_DOMCOL_ALL` (`r`: 固定して前処理をかけ直す、`f`: 境界だけ) | 支配された 0-1 の固定を 10% 未満でも捨てない | nubu 285・nu25-pr12 172・irish-electricity 1361・fiber 26・ns1952667 70 | nubu 5.0→6.1 秒 (1T)・3.0→4.8 (4T)、nu25-pr12 3.9→5.7・3.0→3.6、snp-02-004-104 4T のギャップ 0.02%→0.11%、fiber 同じ、irish・ns1952667 は両方解なし | 遅くなる。MIN_FRAC の理由 (vsscip_slow の nw04・nu25-pr12・fiber) どおりで、既定にしない |
| 4. `ENOMOTO_MIP_PROBE_EQUIV_ALL` | プロービングの equiv2 の段の同値を 5% 未満でも使う | atlanta-ip 80/81/31 組、cbs-cta 6 組 (既定では not used) | cbs-cta 7.5→3.5 秒 (1T)・17.1→18.3 (4T)、atlanta-ip のギャップ同じ (12.56%・13.43%)、nu25-pr12・decomp2 は見つける組が 0 で同じ | 差は小さく損もない。physiciansched3-3 (459〜618 組が not used) などを足して P で見る候補 |
| 3. `ENOMOTO_MIP_SYMAMO` | 軌道と行の交わり I (2 列以上・どの 2 列も同時に 1 になれない) の代表以外を 0 に固定し、固定した集合を保たない生成元を捨てる | cod105 55 列 (11 生成元 → 0)、neos-1456979 4 列 (4 → 0)、co-100 0 列。s250r10・proteindesign122trx11p8 は当方の検出で対称性なし | cod105 最適 33.1 秒 → 未了 (ギャップ 50%)、4T 18.4 秒 → 未了。neos-1456979 のギャップ 33.9%→37.4%・20.2%→28.5% | 悪くなる。数列の固定のために生成元が全部捨てられ、木の中の orbitope・lex-leader・orbital fixing が使えなくなるため。既定にしない |
| 一般の支配 (0-1) `ENOMOTO_MIP_DOMIMPL` | 0-1 の文字の支配 y_j ≥ y_k を含意の行 y_k − y_j ≤ 0 として足す (互いに支配する組は f = s(c+1) の大きい方を上に、組の向きを 1 つに揃える) | nu25-pr12 2349 行、fiber 349 行、nubu 26〜82 行 | nu25-pr12 3.9→7.8 秒・3.0→7.2、fiber 1.2→1.6 (4T)、nubu 同じ、physiciansched3-3・rail01 は両方解なし | 行が増えて LP が重くなる分が勝つ。既定にしない |
| 一般の支配 (一般の列) `ENOMOTO_MIP_DOMGEN` | 支配する側の文字の向きに境界がない列 (上限 ∞ など) なら、支配される列を境界に固定する (Gamrath ら 2015 の補題で δ = y_k を全部移せる) | CP-SAT が大きく減らした 28 問 (整数・混合) のうち nu25-pr12 の 3 列だけ | nu25-pr12 同じ | 当方の前処理の後には境界のない一般の列がほとんど残らない。両側に有限の境界を持つ一般の列は既定の PREGD `g` がすでに扱う。既定にしない |

ほかに確かめたこと:

- **rail02 の支配 (CP-SAT 26022・当方 0) は取りこぼしではない。** 診断 `ENOMOTO_MIP_DOMCOL_DIAG=1` (動きは変えない) で見ると、REV は 960 万組
  (上限 5000 万の内) を調べて 0。当方の最初の前処理がすでに 237904 → 194005 列にしており、CP-SAT の最後の列数 192890 とほぼ同じ。
  CP-SAT の `domination: fixed to lb.` は当方の前処理 (双対・空の列・優越) が消す分と重なっている。
- **2. 重複列は当方の前処理の後には残っていない。** 前処理の後の問題 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED`) で係数の比で揃えた平行な列を数えると、
  30n20b8・piperout-27・piperout-08・nw04・nu25-pr12 は 0 組、irish-electricity は費用の違う連続列 12 本、swath1・swath3 は 1 組。
  CP-SAT の重複列 (30n20b8 2878 など) は CP-SAT 自身の書き換え (整数化・節への言い換え) の後のもので、当方には当たらない。試作はしない。
- **3. SYMAMO を使える形にするには**、固定の後も生成元を捨てずに済む形が要る: (a) 固定した集合の固定部分群を Schreier–Sims で求める
  (手間: 大)、(b) 根の lex-leader・orbitope の順序と合う代表 (順序の最初の列) を選び、固定を lex-leader の行の帰結に限る (固定は木の中の
  orbitope の伝播が根で同じことをするので、得は前処理の大きさだけ)、(c) 生成元を全部失うときは固定しない (閾値ではなく「対称性の扱いを失わない」
  条件)。(c) なら cod105・neos-1456979 では何もしなくなり、効く問題が残るかは 45 問を数え直さないと分からない。手間は (c) 小・(b) 中。
- **4. プロービングの量** (highschool1-aigio が 44687 中 9648 しか調べない): 量の上限は work の上限で決まっており、閾値なしの配分 (例: 根の LP の
  手間に比例) に変えるのは、プロービングの手間と根・木の手間の釣り合いを P で測る必要がある。今回は試作していない (手間: 中)。
- **6. 1 列だけ違う行の組からの同値 (kakapo 1432・lectsched-5-obj 1371・net12 385)**: 行から 1 項を抜いたハッシュで組を探し、残りの 1 項ずつが
  双対の議論で同値になる条件 (両方の列がほかの行に出ない・費用が同じなど) を確かめる。手間: 小〜中 (前処理の新しい段 1 つ、後処理は同値の代入)。
- **7. 支配からの含意**: DOMIMPL として試作した (上の表)。行として足すと LP が重くなるので、行ではなく衝突・含意の表 (clique / implication) に
  入れて伝播・カットだけで使う形が次の候補 (手間: 中)。

まとめ: 試作 5 つのうち、既定にできるものはない。損のないのは PROBE_EQUIV_ALL だけで、効きも小さい (cbs-cta 1T)。P・240 で見るなら
PROBE_EQUIV_ALL と、SYMAMO の (c) の形。

## 6. 親の追加の依頼 (PROBE_EQUIV_ALL・DOMCOL_ALL の遅れの理由・SYMAMO の k の形)

### 6.1 PROBE_EQUIV_ALL は次の P の候補

`ENOMOTO_MIP_PROBE_EQUIV_ALL` は、プロービングの equiv2 の段の `ENOMOTO_T_MIP_PROBE_EQUIV2_MIN_FRAC` (0.05、根拠のない閾値) をなくす形でもある。
5 節の比べで損がなく (cbs-cta 1T 7.5→3.5 秒、atlanta-ip 同じ)、見つけた同値は正しい置き換えなので、次の P の候補に入れる。
P では physiciansched3-3 (459〜618 組が not used) のように捨てていた組の多い問題を見る。

### 6.2 DOMCOL_ALL が遅くなる理由 (nubu・nu25-pr12・nw04・fiber、種を変えた比べ)

1T・60 秒、種 1〜8 (nw04・fiber は 1〜4) の最適までの秒の幾何平均 (scratchpad の seeds.py、記録は下の表だけ):

| 問題 | 既定 | DOMCOL_ALL=1 (固定してかけ直す) | DOMCOL_ALL=f (境界だけ) |
|---|---|---|---|
| neos-3083819-nubu | 5.42 | 4.19 | 4.32 |
| nu25-pr12 | 3.46 | 5.21 | 9.83 |
| nw04 | 17.25 | 17.25 | 17.05 |
| fiber | 0.99 | 1.30 | 1.14 |

- **nubu は遅くならない。** 5 節の種 1 の遅れ (5.0→6.1 秒) は道筋の揺れ (根で最初の解が既定は 2.15 秒に 6312374、DOMCOL_ALL は 0.03 秒に 7145766 と別の道に
  入り、再スタートの時期が変わる)。種 8 つでは DOMCOL_ALL の方が速い。
- **nw04 は今は変わらない。** MIN_FRAC を入れたときの理由 (nw04 で 3440 列の固定に 2.35 倍) は、その後に前処理の前の支配の固定 (`ENOMOTO_MIP_INTSING` の `o`、
  41292 列) が入り、この段では固定が 0 になったので当たらない。
- **fiber は差が小さい** (0.3 秒)。根の限界は DOMCOL_ALL の方が高い (3.2894e5 → 3.3302e5) ので道筋の揺れ。
- **nu25-pr12 は本当に遅くなる。理由は多品種フロー (MCF) のカットが弱くなること。** `ENOMOTO_MIP_SEPSTAT=1` の根の伸びの内訳は、既定で mcf 462 (根の伸びの 54%)、
  DOMCOL_ALL=1 で 287 (37%)、DOMCOL_ALL=f で 0 (網の検出が `fail 'inconsistent'`、食い違い 1.35 > 0.02 × 58 弧)。根の限界が 5.3817e4 → 5.3734e4 (=1)・5.3575e4 (=f)
  に下がり、根の被約費用による固定が減る (再スタートの判定で 649 → 548・30 列)。=f では再スタートが起きず木が大きくなる (9.8 秒)。
  - 支配の固定 (172 列) は、ある品種の弧の流量の列を 0 にする。その品種のある節点の弧が全部 0 になると、流量保存の行が 0 = 0 になって消え (根の LP の行が 1697 → 1608)、
    網の検出は「品種ごとに全節点の行がそろう」ことを前提にしているので食い違いになる (analysis/nodewarm_20261129 の 13 節の、従属な等式を消したときと同じ形)。
  - 対称性ではない: `ENOMOTO_MIP_NO_SYMMETRY=1` でも 3.56 / 5.45 / 9.85 秒で同じ差 (固定の後は生成元が 1 → 25 個に増えるが、効きはない)。
  - ROWCLEAN でもない: `ENOMOTO_MIP_ROWCLEAN=0` でも f は 9.99 秒。
  - 網の検出の上限を緩めると (`ENOMOTO_T_MIP_MCF_MAX_INCONS=0.05`) f は 9.8 → 6.2 秒に戻るが、既定 (3.4 秒) には届かない (網は見つかるが、品種の欠けた節点で
    カットの集約が弱くなる)。

**10% の判定の置き換え**: 固定そのものは正しく、損は「固定の後の問題の形」を前提にする構造の検出 (MCF) を通して出る。固定の数とは関係がないので、数の割合の閾値は
原理的な規則ではない。原理的な置き換えの候補:
1. **構造の検出を固定の前の問題で行う** (網を前処理の終わりに探して保つ `ENOMOTO_MIP_DEPDROP=s` に近い形。ただし `=s` だけでは nu25-pr12 で 5.37 秒と既定より遅く、
   そのままでは使えない)。
2. **MCF の検出を、0 に固定した弧・消えた節点の行に強くする**: 品種 k の節点 v の行が消えていれば「v は品種 k の流れに出ない」として、その品種の網から v を除いて
   食い違いに数えない。これは nodewarm 13 節の失敗 (従属な等式の消去) も同時に直す。手間: 中 (mcf.rs の `identify_sources_targets` と品種ごとの節点の集合)。
3. 損得の比べ (固定で得るもの = 消える列・行、失うもの = 構造の検出) を前処理の中で行うのは、失うものが分離の後でしか分からないので難しい。

2 ができれば 10% の判定をやめられる見込み (nubu・nw04・fiber は今でも損がない)。ただし 5 節の snp-02-004-104 (4T のギャップ 0.02%→0.11%) のような
道筋の揺れは P で見る必要がある。

### 6.3 SYMAMO の k の形 (生成元を失わない形、`ENOMOTO_MIP_SYMAMO=k`。proto.py symk → res_symk.jsonl、proto_summ_symk.txt)

元の形 (`=1`) は、軌道と行の交わりで固定した後、固定した集合を保たない生成元を捨てるので、生成元を全部失うことがあった (cod105 は 11 → 0、neos-1456979 は 4 → 0)。
k の形は、候補 (軌道と行の交わり) ごとに「固定した後に残る生成元の数」を数え、1 つも残らない候補は使わず、残る数の最も多い候補から 1 つずつ固定してかけ直す。
CP-SAT が対称性で固定した 45 問のうち k の形が固定する 15 問と、元の形で悪くなった 2 問 (計 17 問) × {1T, 4T} × 種 1 × 60 秒。102 回で落ちた回 0、既知の最適と違う最適 0。

- **cod105・neos-1456979 の悪化は消える。** k の形ではどちらも固定 0 (どの候補も生成元を全部失うので使わない) で既定と同じ動き
  (cod105 は 32.9 / 18.7 秒 → 32.9 / 19.4 秒。元の形は 1T・4T とも未了 gap 50%)。neos-1456979 4T のギャップの差 (25.2% → 10.3%) は同じ動きでの 4T の揺れ。
- **k の形で良くなったもの**: cvs16r128-89 (15 列を固定、21 → 6 生成元。gap 37.4% → 30.9% (1T)、29.0% → 27.1% (4T))、brazil3 (わずか)。
- **k の形で悪くなったもの**: neos-911970 (12 列を固定、17 → 5 生成元。最適 46.6 → 59.8 秒 (1T)、22.3 → 31.6 秒 (4T)。元の形は 0 生成元で未了)、
  p0201 (0.9 → 1.4 秒、0.8 → 3.0 秒)、assign1-5-8 (gap 9.4% → 10.4%、7.1% → 8.0%。k と元の形で同じ固定)。
- ほかの 9 問 (highschool1-aigio・neos-1354092・neos-2746589-doon・neos-3656078-kumeu・neos-933966・ns1116954・ns1208400・supportcase18・wachplan) は
  どちらの形でも 60 秒で差が出ない (解なし・同じギャップ)。

**判断**: 生成元を全部失う固定をやめれば大きな悪化 (cod105・neos-911970 の未了) は消えるが、生成元を減らす固定は、残した生成元による軌道の固定 (orbital fixing) を
弱めるので、得 (固定した列) が損 (失う生成元) を上回る問題は cvs16r128-89 だけだった。既定オン (P の候補) にはしない。損得を原理的に比べるなら「固定で消える列の数」と
「失う生成元で軌道の固定が使えなくなる列の数 (失う軌道の大きさの和)」の比べになるが、後者は木の中でどれだけ効くかに依るので、この比べだけでは neos-911970 を外せない見込み。
