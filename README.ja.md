# ENOMOTO-Solver

[English README](README.md)

ENOMOTO-Solver は，Python のモデリングインターフェースと Rust のコアからなる，線型最適化問題(LP)・混合整数線型最適化問題(MIP)求解用のソルバーです．

**対応環境**：次の OS で，CPython 3.9 以降に対応しています(3.9・3.13・3.14 でテスト済み)．wheel は abi3(Python の安定 ABI)なので，各 OS で 1 つの wheel がすべての対応バージョンに入ります．

| OS | アーキテクチャ |
|---|---|
| Windows | x86_64 |
| Linux(glibc 2.28 以降，manylinux_2_28) | x86_64，aarch64 |
| macOS | x86_64(Intel)，arm64(Apple シリコン) |

LP の解法には**傾き・切片双対二段解法**を実装しています．これは，双対単体法のフェーズ1の一つである人工上下限法(双対問題に対する大M法)の M を，数値として固定せず記号的に扱う方法です．

- **局面A(傾き問題)**：計算なしに双対実行可能となる全スラック基底から出発し，無限の上下限を ±1 に，右辺を 0 に置き換えた問題を解きます．その最適値から，元の問題が有限な最適値を持ちうるかが分かります．
- **局面B(切片問題)**：局面Aの最終基底から，傾きを固定して得られる問題を通常の双対単体法で解きます．
- **後処理**：人工の境界に残った変数があれば，最適性を保ったまま主比検定で有限な境界へ移します．

これにより，**数値の M を選ばずに，双対単体法だけで**，LP が有限な最適値を持つか，非有界か，実行不可能かを判別し，有限な最適値を持つ場合は最適基底解を返します．

このほか，次も実装しています．

- **近接内点法 + クロスオーバー**：近接内点法(IP-PMM，Mehrotra の予測子・修正子法)で内点の最適解を求め，クロスオーバー(主・双対の押し出しと基底の選択)で最適基底解に直します．仕上げは単体法で行います．
- **二つの解法の並列実行**：`threads` を 2 以上にすると(既定は，使える CPU の数 + 1 の半分．HiGHS と同じ)，LP(整数最適化では warm start できない緩和問題)を，傾き・切片双対二段解法(1 スレッド)と近接内点法 + クロスオーバー(残りのスレッド)で同時に解き，先に結論を出した側を採ります(もう一方は打ち切ります)．
- **混合整数線型最適化(MIP)**：分枝切除法(制約伝播，切除平面，主ヒューリスティクス，対称性の処理など)で解きます．緩和問題はすべて傾き・切片双対二段解法で解き(ノードでは親の最適基底から warm start)，根の緩和問題に有限な最適値がないときは，切片問題の変数を整数に制限した問題で実行不可能か非有界かを判別します(`distinguish_infeasible_unbounded=True` のとき)．ソルバーに複数のスレッドを与える(`threads` を 2 以上にする)と，分枝限定法を並列化します．根の処理の後は，未処理のノードを共有して木の探索を複数のスレッドで分け合います(根の緩和問題は二段解法と近接内点法 + クロスオーバーで同時に解きます)．

## インストール

PyPI からインストールできます(上の「対応環境」なら，ビルド済みの wheel が入るので Rust などは不要です)．

```sh
pip install enomoto-solver
```

PyPI の wheel は，リンク時最適化(LTO)とプロファイルに基づく最適化(PGO)をかけてビルドしています．
x86-64 の wheel(Linux，Windows，Intel の macOS)には，Rust の本体が 2 つ入っています．どの x86-64 の CPU でも動くものと，x86-64-v3 の CPU(AVX2，FMA，BMI2 などを持つもの．おおむね 2015 年ごろ以降の CPU)向けのものです．
読み込むときに CPU を調べ，x86-64-v3 に対応していればそちらを使います．
環境変数 `ENOMOTO_CORE` に `base`(どの x86-64 の CPU でも動くもの)，`v3`，`auto`(既定)を与えると，どちらを使うかを決められます．
arm64 の wheel(Linux の aarch64，Apple シリコンの macOS)には本体が 1 つだけ入っています．

### ソースからビルドする場合

開発やベンチマークの実行には，リポジトリを取得してビルドします．次のものが必要です．

- Python 3.9 以降
- Rust のツールチェーン(`rustc`，`cargo`)
- [maturin](https://www.maturin.rs/) 1.5 以降(拡張モジュールのビルドに使用)
- ベンチマークを実行する場合のみ：[highspy](https://pypi.org/project/highspy/) と C コンパイラ(Netlib のデータの展開に使用)

```sh
git clone https://github.com/enomotokan/enomoto_solver.git
cd enomoto_solver
python -m venv .venv
# Windows: .venv\Scripts\activate   /   Linux・macOS: source .venv/bin/activate
pip install maturin
maturin develop --release
```

必ず `--release` を付けてビルドしてください．デバッグビルドは何倍も遅くなります．

ソースからビルドすると，Rust の本体は 1 つで，LTO・PGO はかかりません．その CPU の種類のどの機種でも動く形になります．
手元の CPU に合わせてビルドするには，`RUSTFLAGS` を与えます(できたものは，ほかの機械では動かないことがあります)．

```sh
RUSTFLAGS="-C target-cpu=native" maturin develop --release
```

PyPI の wheel と同じ形(LTO，PGO，x86-64 では x86-64-v3 向けの本体も)の wheel を手元で作るには，`scripts/build_dist_wheel.sh`(bash．Windows では Git Bash)を使います．
Rust の `llvm-tools`(`rustup component add llvm-tools`)が必要です．
この台本は次のことを順に行います．

1. 計測用の wheel をビルドする．
2. それを一時的な仮想環境に入れ，`scripts/pgo_train.py` が作る問題を解いてプロファイルを取る．
3. プロファイルを使ってもう一度ビルドする．x86-64 では，1〜3 を x86-64-v3 向けにも行う(プロファイルは同じ命令の版で取ったものでないと合わないため)．
4. `scripts/make_dual_wheel.py` で 2 つの wheel を 1 つにまとめる．

```sh
pip install maturin
rustup component add llvm-tools
bash scripts/build_dist_wheel.sh      # wheel は dist/ にできる
pip install dist/enomoto_solver-*.whl
```

`maturin develop --release` の数倍の時間がかかります(4 コアで約 35 分)．
`PGO=0` で PGO を，`DUAL=0` で x86-64-v3 向けのビルドを省けます．
`maturin build` に渡す引数は `MATURIN_ARGS` で足せます(PyPI と同じにするなら `MATURIN_ARGS="--features pyo3/abi3-py39"`)．
自分でビルドした 2 つの wheel をまとめるには `python scripts/make_dual_wheel.py BASE_WHEEL V3_WHEEL OUT_DIR` を使います．
2 つの wheel は版とタグが同じで，2 つ目は `-C target-cpu=x86-64-v3` を付けてビルドしたものにします．

## 使い方

### 問題の定義と求解

```python
import math
from enomoto_solver import Model

M = Model()
x = M.add_variable(float, 0, 10)          # 連続変数 0 <= x <= 10
y = M.add_variable(float, 0, math.inf)    # 上下限は無限でもよい
M.set_objective(x + 2 * y, sense="maximize")
M.add_constraint(x + y <= 10)
M.add_constraint(x - y >= -4)

sol = M.solve()                     # 設定は solve の引数で渡す (例: M.solve(threads=4, time_limit=60))
print(sol.status, sol.objective)    # optimal 17.0
print(x.value, y.value)             # 3.0 7.0
```

- `M.add_variable(型, 下限, 上限, name=None)` で，モデル `M` に変数を作ります．型は `float`(連続)か `int`(整数)です．上下限には `±math.inf` を使えます(整数変数でもかまいません)．自由変数は `M.add_variable(float, -math.inf, math.inf)` です．`Variable(...)` を直接呼ぶことはできません(どのモデルに入るかを明らかにするため)．
- 変数を `for` で 1 つずつ作っても速さは問題ありません(1 個あたり約 2 マイクロ秒，100 万個で約 2 秒)．
- 多くの項の和は `quicksum(...)` で作ってください．組み込みの `sum(...)` は途中の和を毎回複製するので，項の数の二乗の手間がかかります(1 万項で約 0.5 秒，10 万項で約 50 秒)．`f += 項` もその場で足し込むので速く書けます．

  ```python
  from enomoto_solver import quicksum
  xs = [M.add_variable(int, 0, 1) for _ in range(n)]
  M.set_objective(quicksum(c[i] * xs[i] for i in range(n)), sense="maximize")
  M.add_constraint(quicksum(w[i] * xs[i] for i in range(n)) <= cap)
  ```

  `quicksum` には変数・式・数値を混ぜて渡せます．式が 1 つもなければ数値の和(空なら `0.0`)を返します．
- 線型式は `+`，`-`，スカラー倍，数値での割り算で，制約は `<=`，`>=`，`==` で書きます．目的関数と制約は線型式に限ります．変数どうしの積(`x * y`)，べき乗(`x ** 2`)，式での割り算(`1 / x`)のように二次以上になる式を作ると，線型でないことを示す `TypeError` になります．
- `set_objective(f, sense="minimize" | "maximize")` で目的関数を設定します(既定は最小化)．
- スレッド数・時間制限などの設定は，すべて `M.solve(...)` の引数で渡します(`Model()` を作るときではありません)．例：`sol = M.solve(threads=4, time_limit=60)`．
- `solve()` の引数(すべて省略可)：

  | 引数 | 意味 |
  |---|---|
  | `threads` | 使うスレッドの数(既定は，使える CPU の数 + 1 の半分．HiGHS と同じ．`enomoto_solver.default_threads()`)．2 以上なら LP を二段解法と内点法 + クロスオーバーで同時に解き，整数最適化では木の探索も分け合います．詳しくはすぐ下の「スレッド数(`threads`)」． |
  | `lp_solver` | LP の解法(既定 `"auto"`．下の「LP の解法の選択」)．以前の名前 `root_solver` も受け付けますが，非推奨です(`DeprecationWarning` を出します)． |
  | `distinguish_infeasible_unbounded` | 有限な最適値がないとき，実行不可能か非有界かを区別するか(既定 `False`．下の「結果の状態と，実行不可能・非有界な問題」)． |
  | `time_limit` | 制限時間(秒)．既定の `None` は無制限で，解き終わるまで止まりません．LP にも整数最適化にも効き，期限で止まると status は `"time_limit"` です(整数最適化では暫定解があれば値を読めます)． |
  | `mip_rel_gap`，`node_limit` | 整数最適化の打ち切り条件(相対ギャップ(既定 0)，ノード数(既定 無制限))． |
  | `log` | ログを出すか(既定 `True`．下の「ログ」)． |
  | `seed` | 整数最適化の乱数の種(0 以上 2**64 未満の整数．既定 `None`)．下の「乱数の種(`seed`)」． |

- `solve()` は常に `Solution` を返し，実行不可能・非有界・求解失敗でも例外は送出しません．結果は `Solution.status` で判断します．`status` が `"optimal"` のとき(整数最適化で打ち切ったときは，暫定解があれば)だけ `objective` に値が入り，各変数の値を `.value` で読めます．それ以外では `objective` は `None` で，`.value` を読むと `RuntimeError` になります．

### スレッド数(`threads`)

`solve(threads=...)` で使うスレッドの数を指定します．省略すると，HiGHS と同じく(このプロセスが使える CPU の数 + 1) / 2 にします(`enomoto_solver.default_threads()`．論理コアが 4 なら 2，8 なら 4)．このプロセスが使える CPU の数(`enomoto_solver.max_threads()`)を超える値は，そこで頭打ちにします．プリソルブなどの並列区間も含め，求解全体をこの数のスレッドで動かします．

| `threads` | LP(`lp_solver="auto"`) | MIP |
|---|---|---|
| 1 | 傾き・切片双対二段解法で始めます．使った計算の量が内点法 1 回分の見込みに達しても終わらなければ，近接内点法 + クロスオーバーと交互に進め，先に結論を出した側を採ります(同時に動くのは常に 1 本です)． | 緩和問題も木の探索も 1 スレッドで解きます． |
| k ≥ 2 | 二段解法(1 スレッド)と近接内点法 + クロスオーバー(k − 1 スレッド)で同時に解き，先に結論を出した側を採ります． | warm start できない緩和問題(根など)を左と同じように同時に解き，根の処理の後は k 本のスレッドで木を分け合って探索します(下の「探索の並列化」)． |

同時実行では，始める前にスレッドを二段解法用(1 本)と内点法 + クロスオーバー用(残り)の別々のプールに分けるので，二つの解法が互いのスレッドを奪い合うことはありません．二段解法が先に解ければその基底解をそのまま使い，内点法 + クロスオーバーが先なら，クロスオーバーの仕上げ(二段解法の主ループ)で得た最適基底をそのまま使います．負けた側は打ち切り，その終了は待ちません．

```python
import enomoto_solver
sol = M.solve(threads=enomoto_solver.max_threads())   # 使える CPU をすべて使う
```

### 結果の状態と，実行不可能・非有界な問題

`solve()` は次の属性を持つ `Solution` を返します．`status` は `"optimal"`，`"infeasible"`，`"unbounded"`，`"infeasible_or_unbounded"`，`"not_solved"` のいずれかです(整数変数を含むモデルでは，さらに `"time_limit"`，`"node_limit"` があります)．

| 属性 | 意味 |
|---|---|
| `status` | 結果の状態(上のいずれか)． |
| `objective` | 解の目的値(元の向きで，定数項を含みます)．`"optimal"` のとき，および整数最適化で打ち切ったときに暫定解があれば値が入ります．それ以外は `None`． |
| `node_limit_hit` | 整数最適化でノード数の上限(`node_limit`)により打ち切ったか．LP では常に `False`． |
| `best_bound` | 整数最適化で証明済みの最適値の限界(最小化なら下界，最大化なら上界)．最適値はこの値と `objective` の間にあります．実行不可能なら `inf`(最大化なら `-inf`)．LP では `None`． |
| `mip_gap` | 整数最適化の相対ギャップ \|`objective` − `best_bound`\| / max(\|`objective`\|, 1)．`mip_rel_gap` 以下になると `"optimal"` で終わります．暫定解がなければ `inf`．LP では `None`． |
| `nodes` | 整数最適化で処理した分枝限定法のノード数(全スレッドの合計)．LP では `None`． |

既定では，有限な最適値がないと分かった時点(局面Aの終了時)で止まり，`"infeasible_or_unbounded"` を返します．`distinguish_infeasible_unbounded=True` を渡すと局面Bまで進み，両者を区別します．

### 線型最適化（LP）

```python
M = Model()
z = M.add_variable(float, -math.inf, math.inf)
M.set_objective(z)                  # z を最小化
M.add_constraint(z <= 5)

sol = M.solve(distinguish_infeasible_unbounded=True)
print(sol.status)                   # unbounded
```

整数変数を含むモデルでも同じです．根の緩和問題で局面Aが有限な最適値がないと示したとき，既定では `"infeasible_or_unbounded"` を返します．`distinguish_infeasible_unbounded=True` なら，切片問題(局面Bの問題)の変数を整数に制限した問題を分枝限定法で解き，実行可能解があれば `"unbounded"`，実行不可能なら `"infeasible"` を返します(切片問題の実行可能解 x⁰ と局面Aの傾き x¹ から，x⁰ + M x¹ が目的値をいくらでも下げる整数解になるためです)．

### LP の解法の選択

`solve(lp_solver=...)` で LP の解法を選べます(整数変数を含まないモデルにだけ効きます．整数最適化の緩和問題は，常に傾き・切片双対二段解法を warm start で使って解きます．整数変数を含むモデルに `"auto"` 以外を指定すると `UserWarning` を出し，指定を無視して解きます)．

| `lp_solver` | 解法 |
|---|---|
| `"auto"`(既定．`None` も同じ) | `threads` が 2 以上なら，傾き・切片双対二段解法(1 スレッド)と近接内点法 + クロスオーバー(残りのスレッド)を並列に実行し，先に結論を出した側を採ります．`threads=1` なら二段解法で始め，内点法 1 回分の見込みの計算量で終わらなければ，2 つの解法を交互に進めます．切り替えは時刻でなく計算の量で決めるので，同じ問題は毎回同じ道筋で解けます． |
| `"simplex"` | 傾き・切片双対二段解法だけ． |
| `"ipm_crossover"` | 近接内点法 + クロスオーバーを最後まで続けます(クロスオーバーの押し出しに独自の時間の上限はありません)．二段解法で解き直すのは下に挙げる場合だけで，理由をログに 1 行出します． |
| `"interior"` | プリソルブも独立した近接内点法(IP-PMM)．基底解ではなく，検証用です． |

`"ipm_crossover"` で，二段解法で解き直すのは次の場合だけです．

- 内点法が収束しないとき(最も良い点から作った頂点が実行可能から遠いときを含みます)
- 内点法が，実行不可能か非有界の見込みと判断したとき
- 内点法の因子が大きすぎて，内点法を実行できないとき
- クロスオーバーを数値的に続けられないとき(基底を選べない，基底が特異になる)

どの解法を使っても，実行不可能・非有界の判定は二段解法が行います．`"auto"` で内点法 + クロスオーバー側が採られるのは，単体法で最適性を確かめた基底解が得られたときだけです．

### 混合整数線型最適化（MIP）

```python
M = Model()
items = [(M.add_variable(int, 0, 1), value, weight) for value, weight in [(60, 10), (100, 20), (120, 30)]]
M.set_objective(quicksum(v * value for v, value, _ in items), sense="maximize")
M.add_constraint(quicksum(v * weight for v, _, weight in items) <= 50)
sol = M.solve(time_limit=60, threads=4)   # 60 秒・4 スレッドで解く
print(sol.objective, [round(v.value) for v, _, _ in items])   # 220.0 [0, 1, 1]
print(sol.best_bound, sol.mip_gap, sol.nodes)                 # 220.0 0.0 0
```

整数変数を含むモデルは，傾き・切片双対二段解法で緩和問題を解く分枝切除法で解きます．

- **プリソルブと制約伝播**：平行な行の統合，probing，活動量に基づく境界の締め付け，衝突解析と双対証明．
- **切除平面**：CMIR(Gomory 相当の tableau 行を含む)，lifted flow cover，{0, 1/2}-Chvátal–Gomory(zerohalf)．
- **主ヒューリスティクス**：丸め，fix-and-propagate，Feasibility Pump，Feasibility Jump，潜り込み，内点法の解からの丸め，サブ MIP による改善(RINS，RENS，DINS，Crossover など)．
- **探索**：擬似コストによる信頼性分岐，plunge(子ノードへの潜り込みと warm start)，再スタート，対称性の検出と対称性を崩す不等式(orbitope を含む)．

#### 探索の並列化

`threads` が k ≥ 2 のとき，探索は次のように並列に動きます．

- **warm start できない緩和問題**：根の LP と再スタート後の根の LP は，始める基底がないので，二段解法(1 スレッド)と近接内点法 + クロスオーバー(k − 1 スレッド)で同時に解きます．ノードの緩和問題は，親の最適基底から warm start する二段解法で解きます(数反復で終わるので，内点法を同時に走らせても勝ち目がなく，手間だけが増えるためです)．ヒューリスティクスの中で解くサブ MIP(RINS など)は小さいことが多いので，基底のない求解も二段解法だけで解きます．木の探索が k 本のスレッドを使い始めた後は，同時実行をしません．
- **根**：根の切除平面とヒューリスティクスは，根を解いたスレッド(主スレッド)が行います．
- **木の探索**：主スレッドに未処理のノードが 2 つできた時点で，根の処理を終えた木の写しから残りの k − 1 本のスレッドを始めます(根で解き終わる問題では，追加のスレッドを作りません)．各スレッドは自分の待ち行列のノードを処理します．待ち行列が空になったスレッドがあれば，ほかのスレッドが下界の小さいノードを共有の待ち行列を通して渡します．全てのスレッドが待っていて，共有の待ち行列も空になったら探索を終えます．
- **ヒューリスティクス専用のスレッド**：k ≥ 4 のとき，⌊k/4⌋ 本のスレッドが木の探索を離れて改善ヒューリスティクス(適応的な大近傍探索)を回し続けることがあります．大近傍探索が 1 秒あたりに閉じる木の量が，木の探索の 1 スレッドが閉じる量以上と見込まれる間だけこの役に就きます(木の進み具合は未処理のノードの重み 2^−深さ で，大近傍探索の寄与は暫定解の改善で刈れる木の重みの指数移動平均で測ります)．そうでなくなるか，20 回続けて暫定解を改善できなければ木の探索に戻ります．最適性の証明より良い暫定解を優先するときは環境変数 `ENOMOTO_MIP_FOCUS=primal` を，使わないときは `ENOMOTO_MIP_NO_HEUR_ROLE=1` を指定します．
- **スレッド間で共有する情報**：暫定解(最良の目的値は全スレッドの枝刈りに使います)，大域的な境界の締め付け，擬似費用の観測(16 ノードごとに合算)，双対証明と衝突(64 ノードごとに取り込み)．
- ノードを処理する順序がスレッドの進み具合で変わるため，k ≥ 2 では実行ごとにノード数や求解時間が変わることがあります(求まる最適値は変わりません)．

打ち切り条件は `time_limit`(秒)，`mip_rel_gap`(相対ギャップ，既定 0)，`node_limit`(ノード数)で指定します．上限で止まったときは `status` が `"time_limit"` か `"node_limit"` になり，暫定解があれば `objective` と各変数の `.value` を読めます．`Solution` の `best_bound`(証明済みの限界)，`mip_gap`(相対ギャップ)，`nodes`(処理したノード数)にも結果が入ります．

**乱数の種(`seed`)．** `seed` は整数最適化の探索の乱数(木の中のヒューリスティクス，並列の Feasibility Jump・Local-MIP のスレッドなど)に混ぜます．
- `None`(既定)なら，環境変数 `ENOMOTO_T_MIP_SEED` があればその値，なければ 0 を使います．0 は `seed` を足す前と同じ動きです．
- `threads=1` なら，同じ種で同じ結果(ノード数・目的値)になり，再現できます．
- 2 スレッド以上では，同じ種でもスレッドのタイミングで探索の道筋が揺れることがあります．
- 種を変えて回すと，問題ごとの求解時間の揺れを確かめられます．
- 負の値・2**64 以上は `ValueError`，整数でない値(`bool` を含む)は `TypeError` になります．
- LP(整数変数のないモデル)では使いません．

相対ギャップは，暫定解(探索中に見つかった実行可能解のうち目的値が最も良いもの)の目的値と証明済みの限界の差を

  相対ギャップ = |暫定解の目的値 − 証明済みの限界| / max(|暫定解の目的値|, 1)

で測ったものです(分母は，目的値が 0 に近いときに比が極端に大きくならないよう 1 未満なら 1 にします)．最適値は証明済みの限界と暫定解の目的値の間にあります．探索中は，限界が「暫定解の目的値 − max(`mip_rel_gap` × max(|暫定解の目的値|, 1), 10⁻⁹ × max(|暫定解の目的値|, 1))」に届いたノードを枝刈りするので(目的関数の整数変数の係数がすべて共通の刻みの倍数で，目的関数に連続変数がないときは，刻み 1 つ分良くできないノードを枝刈りします)，未処理のノードがなくなったとき，相対ギャップは `mip_rel_gap` 以下(既定の `mip_rel_gap=0` なら 10⁻⁹ 以下)です．このとき `"optimal"` として終わります．したがって既定では，`"optimal"` は LP 緩和の許容誤差の範囲で最適性を証明したという意味です．保証を緩めて早く止めたいときは `mip_rel_gap=1e-4` などを指定してください．

返す解は報告の前に研磨します．整数変数はちょうどの整数に丸め，連続変数があれば，整数変数をその値に固定した元の問題の LP を解き直し，その解が元の解より制約を破らず目的値も悪くならなければそれに取り替えます．`objective` は返す値から誤差補償つきの和で計算し直すので，返す解の目的値と丸め誤差の範囲で一致します(`benchmarks/` の MIPLIB 2017 の問題では，参照の最適値との相対誤差は 10⁻¹⁵ 以下)．暫定解は探索の途中でも見つけるたびに同じように研磨し，刈り込みにも研磨した目的値を使います．分枝限定法の中の LP は許容誤差の範囲で多くの行を少しずつ破った解を返すことがあり，そのままでは目的値が本当の値より低くなるためです．研磨で違反が減れば，目的値が悪くなってもその解を採ります．時間の上限までに研磨の LP が解けなかった解には，行と境界の違反に双対値を掛けて見積もった分を目的値に足します．

### 論理の制約

0-1 変数(境界が [0, 1] に収まる整数変数)の論理の制約を直接書けます．文字(リテラル)は 0-1 変数 `x`(`x = 1` のとき真)か，その否定 `~x`(`x = 0` のとき真)です．

```python
M = Model()
a, b, c = (M.add_variable(int, 0, 1) for _ in range(3))
M.add_or(a, b, c)          # a ∨ b ∨ c        (a + b + c ≥ 1)
M.add_implies(a, ~b)       # a ⇒ ¬b           ((1 − a) + (1 − b) ≥ 1)
M.add_at_most_one(a, c)    # a と c のうち真は高々 1 つ   (a + c ≤ 1)
M.set_objective(3 * a + 2 * b + 4 * c)
sol = M.solve()
print(sol.objective, a.value, b.value, c.value)   # 2.0 0.0 1.0 0.0
```

- `add_or(*lits)`(節：少なくとも 1 つの文字が真)，`add_implies(a, *b)`(`a` が真なら `b` のどれかが真)，`add_at_most_one(*lits)`，`add_exactly_one(*lits)`，`add_equiv(a, b)`(a ⇔ b)，`add_xor(a, b)`(2 つのちょうど一方が真)があります．
- どれも 1 本の 1 次の行に直し(否定の文字 `~x` は `1 − x` として入ります)，`add_constraint` と同じ口で渡します．プリソルブと遅延節生成(LCG)の探索がこの行を節・高々 1 つの制約として見つけて使うので，節の多い問題も解けます．
- 文字は別々の引数で渡します(リストは `M.add_or(*lits)` のように展開します)．同じ文字の重複は 1 つとして扱います．空の並び，0-1 でない変数，ほかの `Model` の変数は `ValueError` になります．`x` と `~x` を両方含む節はいつも成り立つので何も足しません．文字が打ち消し合ってどの割り当てでも成り立たない制約は `ValueError` になります．
- 指標制約(文字が真のときだけ 1 次の制約を課す)は，大きな係数(big-M)が要るので用意していません．

### MPS ファイルの読み込み(`readModel`)

`Model.readModel(path)` で MPS ファイル(末尾が `.gz` なら gzip 圧縮のまま)を空の Model に読み込みます．読み取りは Rust コア(`src/mps.rs`)が行います．変数は列の順に `M.variables` に並び，`M.get_variable(列の名前)` で取り出せます．

```python
M = Model()
M.readModel("neos-911970.mps.gz")
sol = M.solve()
print(sol.objective, M.get_variable("C0001").value)
```

形式:

- まず自由形式(空白区切り)で読みます．名前に空白を含まない固定欄形式も，そのまま同じに読めます(MIPLIB・Mittelmann の問題はこの形です)．
- 自由形式で読めないとき(同じ行の名前が 2 回出る，欄の数が合わない，など)だけ，データの行を固定欄の桁(2〜3・5〜12・15〜22・25〜36・40〜47・50 桁以降)で読み直します．このとき名前に空白を含められます(Netlib の `forplan` は `DEDO3 1R` のような行の名前を持ちます)．HiGHS も自由形式で読めなければ固定形式で読み直します．固定欄でも読めなければ，自由形式で読んだときのエラーを返します．
- 区切り: `NAME`・`OBJSENSE`(`MAX`/`MAXIMIZE`/`MIN`/`MINIMIZE`，同じ行でも次の行でもよく，`OBJSENS` も可)・`ROWS`(`N`/`L`/`G`/`E`)・`COLUMNS`(`'MARKER'` の `'INTORG'` と `'INTEND'` の間が整数列)・`RHS`・`RANGES`・`BOUNDS`(`UP`/`LO`/`FX`/`FR`/`MI`/`PL`/`BV`/`LI`/`UI`)・`ENDATA`．`*` で始まる行は注釈です．`ENDATA` の無いファイルは途中で切れたものとしてエラーになります．

約束事は HiGHS にそろえています:

- 最初の `N` 行が目的で，2 本目以降の `N` 行は捨てます．目的の行の右辺 `v` は目的の定数 `-v` です．
- `MARKER` で囲まれた整数列は，`BOUNDS` に何も書かれなければ `[0, 1]` です．書かれたら，書かれなかった側は `0`・`+inf` です．
- `RANGES` は，`E` 行なら値の符号で上下どちらに広げるかを決め，`L`/`G` 行なら絶対値で広げます．範囲のある行は `<=` と `>=` の 2 本の制約になります．
- `COLUMNS` で同じ列・行が 2 回出たら足し合わせます．同じ行への 2 回目の `RANGES` と，同じ列の同じ側への 2 回目の境界は捨てます．
- 定義されていない行・列への参照は，警告を出して飛ばします．
- 変数の境界・行の右辺・範囲で絶対値が 10²⁰ 以上の値は無限大とみなします(`add_variable`・`add_constraint` でも同じです)．下限が `+inf`，上限が `-inf` になる値は `ValueError` になります．係数はそのまま読みます．

HiGHS と違う点:

- 係数はファイルどおりに読みます(絶対値 10⁻⁹ 以下の係数も捨てません)．
- 下限が書かれていない列に負の `UP` を与えると，下限を `-inf` にします(多くの読み手の約束．HiGHS は下限 0 のまま)．

読めるデータが無いファイル(空・注釈だけ・`NAME` だけ)は `ValueError` になります(変数 0 個の問題としては読みません)．

扱えないもの(`ValueError` になります): 二次の項(`QUADOBJ`・`QSECTION`・`QMATRIX`・`QCMATRIX`)・`SOS`・`INDICATORS`・`GENCONS`・`PWLOBJ`・半連続と半整数の境界(`SC`・`SI`)．

### ログ

`solve()` は既定で，最初に作者・ライセンス・連絡先の案内と問題の大きさを，求解中は要点を，最後に結果を標準出力に出します．求解中の要点は次のとおりです．

- LP：プリソルブ後の大きさ，使う解法，並列実行ではどちらの解法が先に結論を出したか．
- MIP：プリソルブ後の大きさ，根の LP の値，根の切除平面による値の変化，再スタート，探索の経過(経過時間，処理したノード数，未処理のノード数，証明済みの限界，暫定解の目的値，相対ギャップ．5 秒ごと)．

上の「混合整数線型最適化（MIP）」の例では次のように出ます．

```text
ENOMOTO-Solver 0.1.0 (MIT License)
Author: Kan Enomoto (https://enomoto-math-labo.com/en)
For optimization consulting requests and bug reports, contact enomotokan@gmail.com

Problem: 3 variables (3 integer), 1 constraints, 3 nonzeros, maximize; threads 1
Presolve: 1 rows, 3 columns -> 1 rows, 3 columns (0.00s)
Root LP: objective 2.2000000000e2 (0.00s)
     time      nodes      open        best bound         incumbent       gap
     0.0s          0         0     2.200000000e2     2.200000000e2     0.00%
Result: optimal, objective 220, best bound 220, gap 0.00%, nodes 0 (0.00s)
```

探索の経過の各列の意味は次のとおりです．

| 列 | 意味 |
|---|---|
| `time` | 求解を始めてからの経過時間． |
| `nodes` | 処理した(緩和問題を解いた)ノードの数(全スレッドの合計)． |
| `open` | 未処理のノードの数．分枝で作られて待ち行列に入ったまま，まだ緩和問題を解いていない部分問題の数です(全スレッドの合計)．0 になれば探索は終わりです． |
| `best bound` | 証明済みの限界(最小化なら最適値の下界，最大化なら上界)． |
| `incumbent` | 暫定解(見つかった実行可能解のうち目的値が最も良いもの)の目的値．まだなければ `-`． |
| `gap` | 相対ギャップ(上の「混合整数線型最適化（MIP）」)を百分率で表したもの． |

`solve(log=False)` なら案内もログも出しません．

## ベンチマーク結果

### 線型最適化

HiGHS 1.15.1，CLP 1.17.11，SoPlex 8.1.0 と 207 問の LP で比較しました(2026年9月29〜30日に計測)．各欄は「解けた問題数 / 求解時間のずらした幾何平均(秒)」です(10 秒ずらし．解けなかった問題は制限時間の 600 秒として計算)．太字は各行で最良の値です．

| 問題集合 | ENOMOTO | HiGHS | CLP | SoPlex |
|---|---|---|---|---|
| Netlib，有限の最適解あり(93問) | 93 / **0.152** | 93 / 0.166 | 93 / 0.164 | 92 / 0.741 |
| Kennington(16問) | 16 / **0.964** | 16 / 1.68 | 16 / 1.16 | 16 / 5.76 |
| Mittelmann LPopt(40問) | 12 / **377** | 11 / 405 | **18** / 393 | 7 / 503 |
| Netlib 実行不可能(29問) | 29 / **0.00597** | 29 / 0.0154 | 29 / 0.0743 | 28 / 1.53 |
| 実行不可能な問題の双対，非有界(29問) | 29 / 0.0588 | 29 / 0.335 | 28 / 2.01 | 29 / **0.0332** |
| 全体(207問) | 179 / **10.6** | 178 / 11.0 | **184** / 11.3 | 172 / 13.4 |

207問全体の幾何平均は，ENOMOTO 0.084 秒，HiGHS 0.183 秒，CLP 0.100 秒，SoPlex 0.146 秒です．ENOMOTO は誤った答えを1つも返しませんでした．局面Aで有限の最適解がないと検出した非有界な27問では，非有界か実行不可能かの区別に要した追加の時間は求解時間の2%程度でした．

- 計算機：AMD Ryzen 7 5700U のノート PC(8コア16スレッド，メモリ 16 GB)，WSL2 の Ubuntu 22.04(メモリ上限 12 GB)．ENOMOTO と HiGHS は16スレッド，CLP と SoPlex は逐次．時間制限とスレッド数以外はすべて既定の設定です．
- 時間は求解の呼び出しのみ(MPS ファイルの読み込みとモデルの構築は含まず，プリソルブとポストソルブは含む)で，3回の中央値です(300 秒以上かかった場合は1回)．1回ごとに新しいプロセスで解いています．
- Mittelmann は，plato.asu.edu から取得できる公開 44 問から，この計算機のメモリに載らない最大の4問(thk_48，L2CTA3D，dlr2，Dual2_5000)を除いた40問です．
- 全体の表，問題ごとの時間，生データは [benchmarks/paper/summary.md](benchmarks/paper/summary.md)，`per_problem.csv`，`results.json` にあります．再現の手順(Linux)は [scripts/paper_bench/README.md](scripts/paper_bench/README.md) を参照してください．

### 混合整数線型最適化（MIPLIB 2017）

HiGHS 1.15.1 と MIPLIB 2017 の小〜中規模の 40 問で比較しました(2026年10月12日に計測)．どちらのソルバーにも 16 スレッドと 60 秒の時間制限を与えました．

| | ENOMOTO | HiGHS |
|---|---|---|
| 解けた問題数 / 求解時間の10秒ずらした幾何平均(秒) | **22** / **22.3** | 20 / 25.4 |

両方が最適と証明した問題で，目的値が食い違ったものはありませんでした．問題ごとの結果は次のとおりです．「t」は時間制限で打ち切ったことを表し，そのときの目的値は打ち切りの時点で最良の整数解(暫定解)の値です(「-」は整数解なし)．太字は，時間では速い方，両方が打ち切った問題では目的値の良い方です．

| 問題 | ENOMOTO [s] | HiGHS [s] | ENOMOTO 目的値 | HiGHS 目的値 |
|---|---:|---:|---:|---:|
| gen-ip002 | t | t | **-4783.73** | -4762.79 |
| gen-ip054 | t | t | **6852.68** | 6858.88 |
| pk1 | t | t | **11** | 14 |
| gr4x6 | **0.01** | 0.07 | 202.35 | 202.35 |
| markshare_4_0 | **3.46** | t | 1 | 1 |
| mas74 | t | t | **11801.2** | 12014.9 |
| mas76 | **39.42** | t | 40005.1 | 40005.1 |
| neos5 | t | t | 15 | 15 |
| p0201 | 2.28 | **0.92** | 7615 | 7615 |
| misc07 | **8.25** | 32.60 | 2810 | 2810 |
| flugpl | **0.03** | 0.11 | 1.2015e+06 | 1.2015e+06 |
| dcmulti | **1.10** | 1.37 | 188182 | 188182 |
| gt2 | 0.08 | **0.06** | 21166 | 21166 |
| khb05250 | 0.79 | **0.34** | 1.0694e+08 | 1.0694e+08 |
| qnet1 | 3.65 | **0.76** | 16029.7 | 16029.7 |
| rout | **9.76** | 38.98 | 1077.56 | 1077.56 |
| 10teams | 5.99 | **1.91** | 924 | 924 |
| air03 | **0.78** | 3.37 | 340160 | 340160 |
| blend2 | **0.56** | 3.37 | 7.59898 | 7.59898 |
| fiber | 1.70 | **1.09** | 405935 | 405935 |
| noswot | t | t | -41 | -41 |
| qiu | **36.18** | t | -132.873 | -132.873 |
| neos-911970 | t | **13.27** | 58.34 | 54.76 |
| 30n20b8 | t | t | - | **553** |
| binkar10_1 | 33.68 | **27.44** | 6742.2 | 6742.2 |
| neos-860300 | 34.44 | **20.09** | 3201 | 3201 |
| eil33-2 | **42.06** | t | 934.008 | 987.674 |
| nw04 | **8.11** | t | 16862 | 52674 |
| assign1-5-8 | t | t | 214 | **212** |
| beavma | 1.00 | **0.29** | 383285 | 383285 |
| blp-ar98 | t | t | **6995.88** | - |
| ran14x18-disj-8 | t | t | 3744 | 3744 |
| h80x6320d | t | **21.24** | 6757.85 | 6382.1 |
| supportcase26 | t | t | 1946.56 | **1772.96** |
| timtab1 | t | **55.36** | 880252 | 764774 |
| bppc4-08 | t | t | 62 | **53** |
| cvs16r128-89 | t | t | **-35** | -3 |
| mik-250-20-75-4 | **5.00** | 18.54 | -52301 | -52301 |
| neos-1456979 | t | t | - | **205** |
| graph20-20-1rand | t | t | -6 | **-8** |

- 計算機：AMD Ryzen 7 5700U のノート PC(8コア16スレッド，メモリ 16 GB)，Windows 11．時間制限とスレッド数以外はすべて既定の設定です(相対ギャップの既定値は ENOMOTO が 0，HiGHS が 1e-4)．
- 時間は求解の呼び出しのみ(MPS ファイルの読み込みとモデルの構築は含まない)で，1回の計測です．各問題は別々のサブプロセスで解き，ずらした幾何平均は 10 秒ずらし，解けなかった問題は 60 秒として計算しています．
- 生データは [benchmarks/miplib_results_16t_60s_20261012.json](benchmarks/miplib_results_16t_60s_20261012.json) にあります．`python scripts/run_miplib_benchmark.py --time-limit 60 --threads 16` で再現できます(問題は初回に MIPLIB のサイトから取得します)．

### Netlib での HiGHS との手軽な比較

Netlib の LP データには再配布を明示的に認めるライセンスがないため，このリポジトリには含めていません([docs/netlib-data.md](docs/netlib-data.md))．最初に一度だけ取得・展開します．

```sh
python scripts/setup_netlib_data.py          # ネットワーク接続と C コンパイラが必要
```

そのうえで HiGHS と比較します(`pip install highspy`)．

```sh
python -m enomoto_solver.benchmark_highs --max-vars 100000 --out netlib_results.csv
```

各問題は別々のサブプロセスで解きます．計測する時間は求解の呼び出しのみで(MPS ファイルの読み込みとモデルの構築は含まない)，どちらのソルバーもプリソルブとポストソルブを含みます．

## ディレクトリ構成

| パス | 内容 |
|---|---|
| `python/enomoto_solver/` | Python のモデリングインターフェース(`Model`，`Variable`，`Function`，`Constraint`)とベンチマークのスクリプト |
| `src/model.rs` | Python から呼ばれる入口 |
| `src/presolve.rs`，`src/presolve/` | プリソルブ(スケーリング，行・列の縮約，ポストソルブ) |
| `src/simplex.rs` | 標準形の構築，連結成分への分解，主単体法 |
| `src/simplex/slope_intercept_dual.rs` | 傾き・切片双対二段解法 |
| `src/simplex/lu.rs` | 疎 LU 分解と Forrest–Tomlin 更新 |
| `src/simplex/crossover.rs` | 近接内点法 + クロスオーバー |
| `src/simplex/race.rs` | 二段解法と内点法 + クロスオーバーの並列実行 |
| `src/interior_point.rs`，`src/interior_point/` | 近接内点法(IP-PMM)と KKT 系の分解 |
| `src/solver.rs` | LP の解法の振り分け(`lp_solver`) |
| `src/mip/` | 分枝切除法(制約伝播，切除平面，ヒューリスティクス，対称性) |
| `src/params.rs` | 許容誤差と調整用パラメータ |
| `docs/improvement_history.md` | 実装の変更とその計測結果の記録 |
| `benchmarks/netlib_dev_results.csv` | 開発中に行った Netlib の計測結果(1行が1問・1回の計測．`source_file` 列が元の結果ファイル名) |
| `benchmarks/paper/` | 原稿に載せた HiGHS・CLP・SoPlex との比較(207 問，制限 600 秒．`scripts/paper_bench/`) |
| `benchmarks/mittelmann_results.*` | 以前の Mittelmann LPopt ベンチマークの HiGHS との比較(2026-09-24，公開 44 問，制限 600 秒．`scripts/run_mittelmann_benchmark.py`，Linux 専用) |

## 論文

手法と数値実験は次の原稿にまとめています．査読で不採録となったため学術誌には掲載されていません．原稿は [paper_extended_simplex_method/paper_en.pdf](https://github.com/enomotokan/paper_extended_simplex_method/blob/main/paper_en.pdf) にあります．

榎本 観，「双対単体法のみによる線型最適化問題の完全な判別：傾き・切片双対二段解法」(未公刊原稿)．

## 生成 AI の使用について

線型最適化・混合整数最適化の傾き・切片双対二段解法の着想と理論は著者によるものです．実装の大部分は，著者の設計と指示のもとで AI コーディングアシスタント(Anthropic 社の Claude)が行い，どの実装上の工夫を採用するかは著者が比較実験に基づいて判断しました．

## ライセンス

[MIT License](LICENSE) © 2026 Kan Enomoto
