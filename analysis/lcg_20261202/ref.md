# LCG の手本の調べ (Chuffed・CP-SAT のコードを読む、2026-12-02)

LCG の探索役の試作 (Gm3w、analysis/lcg_20261202/README.md) の設計の参考として、公開の 2 つの実装のコードを読んだ記録。測定はしていない。
読んだ版: Chuffed f698d56 (2026-07-12)、OR-tools b11de38 (2026-11-30、ortools/sat のみ)。どちらも github の浅い clone。
パスは Chuffed は `chuffed/`、CP-SAT は `ortools/sat/` からの相対。〔確〕はコードで確かめたこと、〔推〕は推論。

## 1. 整数の範囲の命題を遅延で作る仕組み

| | Chuffed | CP-SAT |
|---|---|---|
| 命題の形 | 狭い変数 (幅 ≤ `eager_limit` 1000) は EL: [x=v]・[x>=v] を全値ぶん最初に作る。広い変数は LL: [x<=v] だけを遅延で作る (`core/init.cpp:25`、`core/options.h:88`) 〔確〕 | [x>=v] だけ。`IntegerEncoder::GetOrCreateAssociatedLiteral` (`integer.cc:285`) 〔確〕 |
| 作る時点 | 理由・節・決定で求められたとき (`vars/int-var-ll.cpp:136-147` が値で並べた双方向リストに挿入) 〔確〕 | 決定のとき (`integer_search.cc:2107`) と、新しい整数の衝突解析 (ICR) で 1-UIP が命題のない整数リテラルになったとき (`integer_resolution.cc:943-950`) だけ 〔確〕 |
| 命題どうしの含意 | 順序節は張らない。境界が動いたとき、間の既存の命題を 2 リテラルの理由 `Reason(~p)` で真にする (`vars/int-var-ll.cpp:189-197`) 〔確〕 | 値の順の map で両隣とだけ 2 項節を張る (`AddImplications`、`integer.cc:198-229`) 〔確〕 |
| 命題のない境界 | なし (境界は必ず命題) | trail の項目 `{bound, var, prev_trail_index, reason_index}` (`integer.h:1201-1209`)。`reason_index < 0` は lazy reason で、`EnqueueWithLazyReason` (`integer.h:842-857`) は (説明器, slack, 番号) を積むだけ、説明は衝突解析の中で初めて作る (`integer.cc:2102`) 〔確〕。境界を積むとき、それ以下で最も強い既存の命題も真にする (`integer.cc:1879-1918`) 〔確〕 |

当方との違い: 当方の衝突は命題を作らず、境界のリテラル `(列, 上限か, f64 の値)` のまま持つ (`src/mip/conflict_pool.rs:12`)。CP-SAT の「命題のない境界 + 必要なときだけ命題」に近く、段 1 はこの形のままでよい。命題 (SAT の変数) が要るのは watched literal・VSIDS・LBD を節の単位で回すときなので、そのときは CP-SAT の作り方 (両隣だけと含意、穴の正規化) に倣う。

## 2. 線形の行の伝播の説明

- **Chuffed**: Σ a x ≥ c の形の `LinearGE` が、伝播のたびに全変数の今の境界のリテラルを並べた節を作る (`primitives/linear.cpp:118-135`) 〔確〕。最小化も緩めもしない (固定済みの変数も入る)。係数は int、和は int64 で、作るときに Σ|a|·max_limit が INT64_MAX を超えうれば止める (`linear.cpp:426-436`)。定義域は ±5e8 に制限 (`vars/int-var.h:89-90`) 〔確〕。
- **CP-SAT**: 既定は全行をまとめて扱う `LinearPropagator` (`new_linear_propagation=true`、`sat_parameters.proto:1720-1723`)。伝播の式は `slack = rhs − Σ c_i lb_i`、`new_ub = lb + slack / coeff`、余り `propagation_slack = (div + 1) coeff − slack − 1` を説明の緩めに使う (`linear_propagation.cc:770-772`) 〔確〕。説明は行と slack を渡すだけ (`linear_propagation.cc:723-730`) で、緩めは解析側: `RelaxLinearReason` (`integer.cc:1156-`) が coeff × (境界 − trail の 1 つ前の境界) をヒープに入れ、slack が尽きるまで各変数の境界を前の値へ戻す。レベル 0 の境界は説明から落とす (`integer.cc:1176`) 〔確〕。
- **オーバーフロー**: CP-SAT はモデル検査で「正の項の和・負の項の和・その差が int64 に収まる」を要求し (`cp_model_checker.h:76-87`)、伝播の本体では検査を省く。int128 版 `IntegerSumLE128` もある (`integer_expr.h:170-171`) 〔確〕。

当方との違い: 当方の説明 (`src/mip/domain.rs:1394` `explain`) は「大域的な境界からの寄与の大きい変更から、必要量に足りるまで選ぶ」(HiGHS の resolveLinearLeq) で、緩めの考えは CP-SAT と同じ向き。ただし (1) 選んだ変更の値を「必要なだけ弱い値」に戻さず、その時点の境界のまま使う (CP-SAT は境界そのものを前の値へ戻すので節が弱く・短くなる)、(2) f64 で、許容の誤りが 2 度誤答を出している (traininstance6・blend2、`domain.rs:1488-1518` のコメント、analysis/wrongans_20261105.md)。

## 3. LP を伝播に使うときの説明

- **CP-SAT** (既定 `use_exact_lp_reason=true`、`sat_parameters.proto:1648`) 〔確〕: 双対値を乗数にし、`ScaleMultipliers` (`linear_programming_constraint.cc:3071-3140`) で 2 の冪を掛けて整数に丸め (`ScalingCanOverflow` が偽になる最大の冪を二分探索、最後に gcd で割る)、行の整数和 + 目的の行で新しい整数の制約 Σ ≤ rc_ub を作り、`IntegerSumLE128` で伝播させる (`PropagateExactLpReason`、`:3609-3744`)。被約費用による締め付けと目的の下界がこの 1 本の伝播で出て、説明は普通の線形の説明になる。Farkas (双対の ray) も同じ手順で矛盾の制約にする (`PropagateExactDualRay`、`:3746`)。丸めの後に乗数を整数のまま調整して強める `AdjustNewLinearConstraint` (`:3497`)、和は `AddProductTo128` で |結果| ≤ 2^125 を保つ (`:95-107`)。浮動小数のままの古い経路 `FillReducedCostReasonIn` (`:1080`) も残る。
- **Chuffed** (`--mip`、既定 off) 〔確〕: long double の単体法、被約費用による固定の説明は目的の上界のリテラル + RC≠0 の変数の今の境界 (`mip/mip.cpp:196-243`)。LP 実行不能では全変数の今の境界を説明にする (`mip.cpp:170-172`、Farkas で絞らない)。

当方への含意: 段 2 で「葉の LP」の結果を探索役に返すなら、CP-SAT 式に「双対値を 2 の冪で整数化した行の和を 1 本の線形の制約にし、普通の線形の説明に流す」のが安全 (f64 の許容を説明に持ち込まない)。当方には既に双対証明を理由にする経路がある (`domain.rs:1468-1487` の `proofs`、`PROOF_REASON_BASE`) ので、それを整数化した行に置き換える形が近い。

## 4. 節の消し方・再スタート・決定

| | Chuffed | CP-SAT (既定値は `sat_parameters.proto`) |
|---|---|---|
| 節の削除 | LBD なし。学習節が `nof_learnts` (100000) かメモリの 1/4 を超えたら、活動度の低い半分のうち理由に使われていないものを消す (`core/sat.cpp:606-614`、`core/conflict.cpp:215`) 〔確〕 | LBD ≤ 5 は永久保存 (`clause_cleanup_lbd_bound`、`:210`)。ほかは 10000 本ごと (`:189`) に活動度の低い順に半分 (`:201`) を消す (`sat_solver.cc:3286-3395`)。節の活動度の減衰 0.999 (`:263`) 〔確〕 |
| 再スタート | 既定は実質なし (`restart_scale` 1e9)。`-f` で 100 衝突単位、Luby 風・幾何などを選べる (`core/engine.cpp:532-559`) 〔確〕 | Luby (`restart_period` 50) と LBD・深さの移動平均 (窓 50) を切り替え (`:302-316`、`restart.cc:113-126`) 〔確〕 |
| 決定 | VSIDS (増分 1.05 倍/衝突 ≒ 減衰 0.952、`core/conflict.cpp:50`)。位相保存なし (`#define PHASE_SAVING 0`、`core/options.h:12`)、解の値を位相にする `--sbps` (既定 off) 〔確〕 | VSIDS の減衰 0.8 → 5000 衝突ごとに +0.01 で 0.95 まで (`:250-260`)。位相保存あり (`:72`)、1000 衝突ごとに位相を初期値・最長の部分割当・乱数・局所探索の解などで回す (`sat_decision.cc:128-154`)。整数の値は LP 解の周り → 最良解の値 (既定 off) → 目的の向き (`integer_search.cc:470-513`) 〔確〕 |

当方との違い: 当方の衝突プールは LBD も活動度もなく、「調べられて使われなかった回数」(年齢) が 1000 を超えたら消す (`conflict_pool.rs:170` `ENOMOTO_T_MIP_LIT_CONFLICT_AGE`、`:490-501`) と、容量を超えたら古いものから上書き (HiGHS の conflict aging)。watched literal もなく、変わった列を含む衝突を全部なめる (`conflict_pool.rs:441-460` の `col_index`)。

## 5. 目的の伝播

- **CP-SAT** 〔確〕: 目的変数 obj を Σ c x ≤ obj でつなぎ、解が出たらレベル 0 に戻って `obj ≤ best − 1` を理由なしで積む (`optimization.cc:294-298`)。レベル 0 の境界は説明から落ちるので、学習節は「目的 ≤ best − 1」を前提にした形になる (上界が締まるほど強い) 〔推〕。
- **Chuffed** 〔確〕: 解ごとに根に戻り、[obj ≤ best − 1] を仮定 (最上位の決定) として置く (`core/engine.cpp:341-364`)。仮定が偽になれば最適性の証明。学習節は [obj ≤ k] を含むので、上界に依らずに成り立つ 〔推〕。

当方への含意: 当方の衝突は大域的な境界 (`domain.rs:1370-1372` の `glo`・`gup` は根の境界と大域的な境界のきつい方) を前提に作るので、目的の上界 (カットオフの行) を大域的な事実として扱う CP-SAT 式と同じ扱いになる。ただし、ほかのスレッドへ配る衝突 (`conflict_pool.rs` の `unshared`・`used_buf`) が、受け手の上界がまだ緩いときに成り立つかは、上界を前提にした衝突では保証されない 〔推〕。CP-SAT は他のワーカーの上界もレベル 0 で取り込む (`cp_model_solver_helpers.cc:898-906`) ので、配る側と受け手の前提が揃う。

## 6. 衝突解析

- **Chuffed** 〔確〕: 普通の 1-UIP (`core/conflict.cpp:345-378`)。節の最小化なし。同じ変数の境界の命題 ([x>=5] と [x>=3]) をまとめない。
- **CP-SAT** 〔確〕: 従来は SAT の 1-UIP (`sat_solver.cc:2533`) で、整数の理由は trail の位置の大きい順にヒープで展開し、同じ変数のより弱い境界は足さない (`integer.cc:2276-`、`:2430-2457`)。新しい ICR (`integer_resolution.cc:714-`) は整数リテラルのまま 1-UIP を取り、1 つの線形伝播でまとめて押した項目は一緒に展開する (`SameLazyLinearReason`、`:785-790`)。最小化は RECURSIVE + 2 項含意 (`sat_parameters.proto:125-136`)。

当方 (`domain.rs:1312` `analyze_multi`): HiGHS 式で、深さの段ごとに UIP まで置き換え、1 回の解析で複数の衝突 (最後の段から、`domain.rs:1601` の `'outer` の繰り返し) と再収束の衝突 (`domain.rs:1688`) を作る。整数リテラルのままの解析で、CP-SAT の ICR に近い。同じ列・側は最も新しい (きつい) 変更だけ残す (`to_lits`、`domain.rs:1574-1585`)。最小化 (recursive) はない。理由で遡れるのは行の伝播と (試作の) 双対証明・カットの写しだけで、それ以外の理由 (プロービング・被約費用など、`reason` が −3 以下) に当たると、その段で 1-UIP に届かず止まる (`domain.rs:1612` の `resolvable`、`stop_k`)。

## 7. Gm3w の段 1・2 への設計の注意

1. **説明は lazy に、緩めは解析側で** (CP-SAT `linear_propagation.cc:723-730`、`integer.cc:1156-`)。伝播では (行の番号, 押した境界) だけを積み、衝突のとき行から説明を作る。当方の `explain_change` (`domain.rs:1468`) は既にこの形なので流用できる。足すべきは「選んだ変更を、必要な分だけ弱い値 (trail の前の値) に戻す」緩め。これで節が弱くなり、ほかの枝でも当たる (`conflict_pool.rs:146` の `holds` が成り立ちやすくなる)。
2. **整数の演算で説明を作る**。探索役が整数の列だけを LP なしで扱うなら、係数と右辺が整数の行 (あるいは整数に直せる行) に限り、i64 + 検査 (正・負の項の和が収まるかを読み込み時に一度) または i128 で計算する (CP-SAT `cp_model_checker.h:76-87`、`integer_expr.h:170-171`)。当方の f64 の許容は 2 度誤答を出している (`domain.rs:1488-1518`) ので、探索役の説明に持ち込まない。連続列を含む行の扱い (連続列は境界を大域的な値に固定して読む、など) を段 1 で決めておく。
3. **節の持ち越しには LBD を**。当方のプールの年齢 1000 (`conflict_pool.rs:170`) は「使われないまま調べられた回数」で、LBD・活動度がない。CP-SAT の「LBD ≤ 5 は永久保存、ほかは 10000 本ごとに活動度の低い半分を消す」を出発点にする。持ち越す節の上限は今のプールの容量 (`LitConflictPool::new` の `cap`、`conflict_pool.rs:156`) との兼ね合い。
4. **watched literal は境界リテラルでも使える**が、境界の「成り立つ」は値の比較 (`holds`、`conflict_pool.rs:146`) なので、見張るのは「列のどちら側が変わったか」(当方の `proofprop('l')` の向きの絞り、`conflict_pool.rs:437-445`) と組み合わせる。今の `col_index` のなめ (`conflict_pool.rs:441-460`) は列ごとの全衝突を毎回見るので、衝突が増えると線形に重くなる。
5. **線形の行を論理の制約に言い換える**のは、CP-SAT・Chuffed どちらもしておらず、線形の伝播器のまま説明を節にしている。言い換えは 0-1 の行 (集合被覆・パッキング) に限るのが安全 〔推〕。一般の行は伝播器のまま説明だけ節にする方が両者の実績に沿う。
6. **目的は大域的な事実として**: 上界はレベル 0 の理由なしの境界にし (CP-SAT `optimization.cc:294-298`)、目的の行を普通の線形の行として伝播させる。ほかのスレッドとの衝突の共有では、上界を前提にした節は受け手の上界が同じかきついときだけ使う (5 節の注意)。
7. **再スタート・決定**: Chuffed は既定で再スタートせず位相保存もなし、CP-SAT は Luby×50 と移動平均の切り替え・位相保存・VSIDS 減衰 0.8→0.95。段 1 はまず Luby と位相保存 (初期の位相は今の最良解の値、Chuffed `--sbps` / CP-SAT `exploit_best_solution` 相当) だけで動かし、統計を見て足すのが手堅い 〔推〕。
8. **伝播できない理由で止まらない**: 当方の解析はプロービング・被約費用などの理由 (reason ≤ −3) に当たると段の UIP を諦める (`domain.rs:1325-1366` の `resolvable`、`1612-1616`)。探索役の中では理由を必ず「行の番号」か「節」にし (Chuffed・CP-SAT とも全ての伝播が説明を返す)、説明できない締め付けは探索役の中ではしない。
