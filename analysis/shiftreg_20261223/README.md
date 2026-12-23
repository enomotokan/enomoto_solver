# shiftreg2-7 の not_solved (根より前で諦める) の調べ (2026-12-23、HEAD5 の依頼)

v031cmp_20261223 の rand_t4_1 で、shiftreg2-7 は v031・先端の両方が `not_solved` (下界 -inf、ノード 0、暫定解あり) だった。
誤答ではないが、正しく扱えていない型。新先端 (1dc648df2、今日の既定入り) で 1T・4T を見直し、止まった理由を突き止めた。

## 1. 結果の並べ (種 1、600 秒)

| | 状態 | 暫定解 | 下界 | 秒 |
|---|---|---|---|---|
| 新先端 1T | not_solved | 9000207.40 | -inf | 28.6 |
| 新先端 4T | not_solved | 375.62 (Local-MIP、33.8 秒) | -inf | 34.2 |
| (前回) v031 4T / 先端 4T | not_solved | 362.85 / 340.53 | -inf | |
| HiGHS 1.x 1 スレッド 300 秒 | time_limit | **231.032** | 230.054 (ノード 3847) | 300 |
| LP の緩和 (元の問題、HiGHS・当方とも) | optimal | | 206.733052 | 0.6 / 0.17 |

最適値は 230.05〜231.03 の間 (HiGHS 300 秒では証明できず)。当方の暫定解は 1T で 9.0e6 (罰則の変数が残った解)、4T でも 375.6 と大きく劣る。

## 2. 何で止まったか

**根の LP の数値の失敗。** 前処理の誤り・期限の扱いではない。

- 前処理: 8540 行 x 9628 列 → 2984 行 x 4724 列 (DEPDROP で 2540 行)。整数 2520 列を固定。目的の定数 5.2000087677e7。
  前処理後の問題 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3`) の LP の緩和は HiGHS で 206.733052 (1.1 秒) と元の問題と同じ値。
  前処理は正しい (暫定解も元の問題で実行可能)。
- 期限: 失敗は 28 秒 (600 秒の上限のずっと前)。時間切れではない。
- 根の LP (MIP の LP、LP の前処理なし、2540 行 x 11404 列 (固定 6680 列を含む)):
  1. 双対単体法の主ループは 6873 反復で終わる。ただし費用の摂動 (HiGHS と同じ式。最大費用 1e6 を 4 乗根で減衰した基準 1.6e-5 に
     (|c_j|+1) を掛けるので、費用 1e6 の罰則の列では約 30) を外すと、**978 列が真の費用で双対実行不能** (最大 84.6)。
  2. 仕上げの主単体法への引き継ぎが**退化で止まる**: 5700 反復目から目的値が動かず、`ENOMOTO_T_PRIMAL_NO_IMPROVE_ITERS` (2 万反復) の
     見張りで打ち切り → 安全モード (safe_pivot・完全な摂動) で解き直しても同じ → `Error` (65316 反復、12 秒)。
  3. 尺度の安全網 (`ROOTLP_SCALE_RESCUE`) は行列の係数の幅 32 < 1e4 なので試されない (費用の幅 1e6/0.02 は見ていない)。
     強制しても (`ENOMOTO_T_MIP_ROOTLP_RESCUE_MIN_RANGE=1`) 写しも元も `Error`。
  4. 内点法 + クロスオーバーの解き直しも、頂点から同じ主単体法の引き継ぎで止まり `Error` → 根の LP なしで `NotSolved`。
- 4T も同じ (根の LP Error 18.8 秒 → 33.8 秒で NotSolved。その間に Local-MIP が 375.62 を見つけただけ)。

### 試したノブ (1T、種 1。どれも not_solved のまま)

| ノブ | 根の LP |
|---|---|
| `ENOMOTO_MIP_ROOTLCG=0` | Error (12.3 秒)。LCG の差し込みは無関係 |
| `ENOMOTO_MIP_DEPDROP=0` | Error (15.4 秒) |
| `ENOMOTO_T_MIP_ROOTLP_RESCUE_MIN_RANGE=1` (尺度の写しを強制) | 写し Error 68980 反復、元 Error |
| `ENOMOTO_MIP_ROOTLP_PERTURB=0.1` / `0.01` (摂動を縮める) | Error (12.4 / 11.7 秒) |
| `ENOMOTO_T_PRIMAL_NO_IMPROVE_ITERS=1e6` (見張りを外す) | 主単体法は約 200 秒かけて 206.733 (最適値) に届くが、真の費用で 300 列ほどが 1e-8〜1.5e-7 の双対実行不能のまま残り、引き継ぎ 3 回の上限で Error (206 秒) |
| 上 + `ENOMOTO_POLISH_DUAL_TOL=1e-7` (HiGHS の許容) | 引き継ぎ 1 回 70 秒 (32 万反復) を 3 回、それでも 2〜19 列残って Error (220 秒) |
| `ENOMOTO_MIP_ROOTLP_PRESOLVE=1` (試作: LP の経路で解いて点から解き直す) | LP の経路は 206.733 を 1.63 秒。**最適な点からの MIP の LP の解き直しが Error** (98056 反復、17.6 秒) |
| `ENOMOTO_MIP_ROOTLP_PRESOLVE=d` (双対も LP の経路で、主双対の点からクロスオーバー) | クロスオーバーが失敗 (14.5 秒) → 点から解き直しも Error |

### LP の経路との違い

同じ前処理後の問題を当方の LP の経路 (`lp_solver="simplex"`、`lp_presolved.py`) で解くと 206.733052 (1.7 秒)。双対単体法の後に
真の費用で 919 列が双対実行不能になるのは同じだが、**主単体法の引き継ぎは 12075 反復・1.46 秒で終わる**。LP の経路は LP の前処理で
2540 行 x 11404 列を 1827 行 x 3750 列に縮めて (固定列・冗長な行を除いて) から解く。MIP の LP の形 (前処理なし) では
同じ引き継ぎが退化で 30 万反復を超え、最適な点から始めても終わらない。

## 3. 直しの案 (作るかは HEAD5 の判断)

- **案 A (本筋、中〜大)**: 仕上げの主単体法 (`simplex.rs` の `run_phase`、双対単体法からの引き継ぎ) の退化対策。
  HiGHS は摂動を外した後の主単体法で上下限の摂動 (bound perturbation) をかける。当方の主単体法は退化で目的値が動かないまま回る。
  主の上下限の摂動 (と、終わりに外して双対単体法で仕上げる) を入れれば、この形の LP (費用の幅 5e7、退化の強い等式) が解ける見込み。
  ほかの「根の LP Error」(momentum1 など) にも効きうる。正しさ (最適性の判定) を変える直しなので、作る前に報告する。
- **案 B (小、回避策)**: 根の LP が `Error` で、LP の経路 (LP の前処理つき) が最適を返したら、MIP の LP の基底は諦めても
  **LP の経路の双対 y からラグランジュの下界** (`std_lower_bound_safe` と同じ丸めに安全な式。どんな y でも正しい下界) を作り、
  下界 -inf の代わりに使う。あわせて、根の LP なしでも残り時間は LP を使わないヒューリスティクス (FJ・Local-MIP) を回し続けて
  暫定解を良くする (いまは 28〜34 秒で返る)。状態は `time_limit`、下界 ≈ 206.7、暫定解は 375 前後より良くなる見込み。木は回らないので
  最適 (≈230) には届かない。
- **案 C (中)**: 根の LP の求解自体を LP の前処理つきの形で行い、木の LP も前処理後の形で持つ (HiGHS の `evaluateRootNode` が LP の前処理を
  かけるのと同じ)。点からの解き直しが失敗するので、試作 `ROOTLP_PRESOLVE` のまま (点 → MIP の LP) では足りない。大きな作り。
- 見張りのノブ (`ENOMOTO_T_PRIMAL_NO_IMPROVE_ITERS`・`ENOMOTO_POLISH_DUAL_TOL`) を変えるだけでは直らない (上の表)。

## 4. ファイル

- `check.py`: `lp` (元の問題の LP の緩和を HiGHS と当方で)、`mip` (HiGHS で MIP)。
- `lp_presolved.py`: 前処理後の MPS の LP の緩和を HiGHS と当方で (`LPS=simplex` などで当方の解法を選ぶ)。
- ログ: `analysis/v031cmp_20261221/slowrest/logs/shift_*.log` (`logrun.py` に `new` = `../es_new` (1dc648df2) を足した)。
  `shift_dbg.log` は `ENOMOTO_DEBUG_EXT_ITERS=1 ENOMOTO_MIP_DEBUG_LP=1` つき。
- MPS (`*.mps`) は大きいので入れない (`.gitignore`)。前処理後の問題は
  `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=<ファイル> ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=1` で作り直せる。

## 5. 案 B の試作 `ENOMOTO_MIP_ROOTFAIL` (既定では使わない、HEAD5 の依頼で作った)

`src/mip/solver.rs` の [`rootfail`] と `Solver::rootfail_rescue`。根の LP が二段解法でも内点法でも解けずに `NotSolved` に落ちる所 (主の最初の
求解だけ。再スタートの後・サブ MIP・木を分け合う従のスレッドでは使わない) で:

- `b`: 根の LP (今の MIP の LP の行・列の上下限・費用) を LP の経路 (LP の前処理つき) で解き、双対も LP の経路で解いて
  (`rootlp_dual_by_lp_path`、試作 `ROOTLP_PRESOLVE=d` のもの)、丸めに安全なラグランジュの下界 `lagrange_bound_safe` を作る。
  - L(π) = Σ_i (π_i > 0 なら π_i lo_i、π_i < 0 なら π_i up_i) + Σ_j min_{l_j <= x_j <= u_j} d_j x_j は、どの π でも下界。符号の合わない乗数は 0 にする。
  - 被約費用 d_j は誤差の上限 e_j = 1.01 (k + 2) ε (|c_j| + Σ|a_ij π_i|) の幅 [d - e, d + e] のどこでも成り立つ値を取る。
    無限の境界に向かう列は行からの含意の上下限 (`implied_col_bounds_safe`、相対・絶対 1e-9 で外向きに広げる) を使い、それもなければ -inf。
    最後に和の丸めの分 (項の数 + 2) ε Σ|項| と、目的の定数を足す丸めの分を引く。暫定解の値を超えない。
  - 費用 1e6 の上限のない罰則の列 (shiftreg2-7 の 728 列など) は、真の d_j = 0 でも幅が上限なしの向きに掛かり -inf になる。乗数を一様に
    (1 - θ) 倍 (θ = 0, 1e-12, 1e-10, 1e-8, 1e-6) した値を試し、有限で最大のものを採る (どの θ でも正しい)。shiftreg2-7 は θ = 1e-12 で
    -5.1999880944e7 (定数を足して 206.7325、LP の値 206.7331)。
- `h`: 期限まで LP を使わない解探し (Feasibility Jump 2 秒と Local-MIP 30 秒を交互、出発点は暫定解、なければ LP の経路の点)。
- `f` (試験用): 主の最初の求解の根の LP を解けなかったものとして扱う (下界の fuzz 用)。

### shiftreg2-7 (種 1、600 秒、`ENOMOTO_MIP_ROOTFAIL=bh`)

| | 状態 | 暫定解 | 下界 | 秒 |
|---|---|---|---|---|
| 1T 既定 | not_solved | 9000207.40 | -inf | 28.6 |
| 1T bh | time_limit | **429.07** | **206.7325** | 600 |
| 4T 既定 | not_solved | 375.62 | -inf | 34.2 |
| 4T bh | time_limit | **481.76** | **206.7325** | 600 |
| HiGHS 300 秒 | time_limit | 231.03 | 230.05 | 300 |

LP の経路は主 1.7 秒・双対 0.23 秒。暫定解は大きく良くなるが、木が回らないので HiGHS (231) には届かない (FJ・Local-MIP の当たり次第で
1T の 2 回は 482.35・429.07)。

### 確かめ

- 下界の fuzz `fuzz_rootfail.py` (`ENOMOTO_MIP_ROOTFAIL=bf` で根の LP を必ず失敗させ、返った下界が HiGHS の最適値を超えないこと・暫定解が
  最適値を下回らないことを見る。奇数の種は最大化):
  - mip_fuzz_vs_highs の型 1T 300 + 5000 問、4T 2000 問: bad 0 (強制の経路 4989/5000 などで下界はすべて有限、最適値 − 下界 平均 3.9)
  - bigbound の型 (9.2e17 の有限の上限) 1T 5000 問: bad 0
- 既定の fuzz 一式 (`fuzz_suite.sh` = fuzzthreads_20261207/fuzz_default.sh に `ENOMOTO_MIP_ROOTFAIL=bh` を足したもの) 1T・4T: 15 本すべて bad 0
  (`fuzz_suite_t1.out`・`fuzz_suite_t4.out`)。この経路に入る問題はないので、既定の道筋が変わらないことの確かめ。

## 6. 既定化 (2026-12-23、HEAD5 の判断): `ENOMOTO_MIP_ROOTFAIL` を既定 `bh` に (`=0`・`off` で前の形、`f` は試験用のまま)

- 利用者向けの言い方: 根の LP が解けないときは、時間の上限まで LP なしの解探しを続けてから、見つけた最良の解と正しい下界を返す (状態 time_limit)。
  前は数十秒で not_solved (下界なし) を返していた。根の LP が解ける問題では何も変わらない。
- 確かめ (先端 39e41d5fd の上、`default/`): check_default 6 問一致 (`check_default.txt`)、fuzz 一式 1T・4T 15 本ずつ bad 0 (`fuzz_t1.txt`・`fuzz_t4.txt`)、
  `fuzz_rootfail.py` 1000 問 + bigbound 1000 問 bad 0 (`fuzz_rootfail.txt`)、shiftreg2-7 1T 90 秒で既定は下界 206.7325・time_limit、`=0` は前の形
  (`shift_default_t1.txt`・`shift_off_t1.txt`)。
- rel240f (240 問の計測) は 6e171bfd53 (既定化の前) で走っているので、その shiftreg2-7 の結果は前の形 (not_solved)。

## 7. 案 A の当たりの調べ: 根の LP で時間切れになる問題のログ (150 秒、1T 種 1、`ENOMOTO_DEBUG_EXT_ITERS=1 ENOMOTO_DEBUG_PROGRESS=1`)

P58・rel240 の結果で、根の LP の値がなく 0 ノードで時間切れ・解けずに終わった問題は、根の LP の Error が shiftreg2-7 だけ、
根の LP が時間内に終わらないのが 13 問。その 13 問を 150 秒ずつ回し、双対単体法から主単体法への仕上げの引き継ぎ (案 A が触る所) を数えた
(ログ `analysis/v031cmp_20261221/slowrest/logs/cand_*.log`)。

| 問題 | 引き継ぎの回数 | 引き継ぎの時間 | 見立て |
|---|---|---|---|
| supportcase19・square47・highschool1-aigio・ns1644855・rail02・s100・neos-3988577-wolgan・ns1760995・neos-2075418-temuka | 0 | - | 150 秒では双対単体法の主ループ自体が終わらない (案 A は効かない) |
| neos-5104907-jarama | 2 | 5.4 + 4.4 秒 (1475 + 1101 反復、1 反復 3〜4 ms) | 根の LP 99 秒の 1 割。案 A で数秒 |
| neos-4976951-bunnoo | 2 | 0.67 + 0.20 秒 | 小さい |
| neos-3656078-kumeu | 16 | 計 1.8 秒 (3026 反復) | 根の LP は 2.8 秒で解ける。時間は根の後 |
| sing17 | 1 | 0.24 秒 (208 反復) | 小さい |

退化で止まる (見張りの打ち切り `broke down`) のは shiftreg2-7 だけだった。案 A がはっきり効くのは今のところ shiftreg2-7 (と過去の momentum1 の
かけ直しの後の根の LP) で、ほかは引き継ぎがあっても短い。

## 8. 案 A の試作と、見立ての改め (2026-12-23)

- 試作 `ENOMOTO_T_PRIMAL_BOUND_PERTURB=<倍率>` (既定 0 で切、`src/simplex.rs` の `bound_perturbed_copy`、`slope_intercept_dual.rs` の引き継ぎ):
  HiGHS `HEkk::initialiseBound` の式 (基準 5e-7 × 倍率、乱数 `perturb_random(j)`、|b| < 1 は r·base、それ以外は r·base·|b|、非基底の固定列は触らない)
  で上下限を外へ広げた写しの上で引き継ぎの主単体法を回す。写しで最適なら基底を戻して今までの snap → 真の費用の双対ループで外す。
  **shiftreg2-7 では効かない** (=1 でも毎回 2 万反復の見張りで打ち切り、`shift_bp1.log`)。
- 主単体法の 1 反復ずつ (`ENOMOTO_DEBUG_PRIMAL_TRACE`、`shift_ptrace.log` は大きいので入れない): 約 6000 反復で目的値は最適 (−51999880.943、定数を足して
  206.733) に届き、その後は入る列の被約費用が中央値 5e-8、θ ≈ 1e-8 の一歩を目的値を動かさずに続ける (θ = 0 の退化ピボットは 0)。
  **原因は退化でなく、費用の尺度 (罰則 1e6) に対して被約費用の許容が絶対 1e-9 のままなこと** (y = B^-T c_B の丸めの雑音が 1e-8〜1e-7)。
- 調べ用のノブ `ENOMOTO_T_PRIMAL_PRICE_TOL` (引き継ぎの主単体法の入る列の許容、既定 `TOL` = 1e-9 で前と同じ):
  - `=1e-7`: 引き継ぎは 5941 反復・1.2 秒で終わるが、polish の確かめ (1e-9) で雑音の 206 列が残り Error (`shift_pt7.log`)。
  - `=1e-7` + `ENOMOTO_POLISH_DUAL_TOL=1e-7`: MIP の根の LP が解ける (206.73305199、94057 反復・28 秒、`shift_pt7d.log`)。
- 次の案 A' (HEAD5 に諮り中): 主単体法の価格付けと polish の確かめの双対の許容を tol = max(TOL, κ·max|c_B|) (κ ≈ 1e-13) にする。
- 診断 `MIP: HANDOFF: ...` (`MIP_LOG` のとき MIP の終わりに 1 行): 引き継ぎの回数・時間・反復と、上下限の摂動の回数。
- check_default: この 3 つ (どれも既定では切・前と同じ) を入れた形で 6 問一致。

## 9. 案 A': 双対の許容を丸めの雑音から決める試作 `ENOMOTO_T_DUAL_TOL_NOISE=<倍数 k>` (既定 0 で切)

上下限の摂動 (`BOUND_PERTURB`、8 節) は効かなかったので外した (コードから消し、記録だけ残す)。

### 中身 (`src/simplex/slope_intercept_dual.rs` の仕上げ、`src/simplex.rs` の `run_phase2_incremental`、`src/simplex/mip_lp.rs`)

- 仕上げが真の費用で y を作った所で、基底の列の被約費用の残差 r = c_B − B^T y (真の値は 0) の最大を丸めの雑音とし、
  双対の許容を max(TOL, k·max|r|) にする。使う所は 3 つ: (1) 真の費用での双対の確かめ (`dual_tol`)、(2) 主単体法への引き継ぎの入る列の許容
  (引き継ぎの間だけ `PRIMAL_PRICE_TOL_NOISE`)、(3) 範囲の確かめの反転の雑音の線 (`range_gain` の `noise`。FMjE の指摘で足した)。
  雑音のない問題では r = 0 なので、式から TOL のまま。
- 受け入れの確かめ (HEAD5 の条件 1): 緩めた許容でだけ最適と受け入れる点は、c·x と乗数 (1 − θ) y のラグランジュの下界 L の差の上限 gap
  (`noise_accept_gap`: Σ_j (d'_j x_j − min_{[l,u]} d'_j x_j) + Σ_i |y'_i| |(Ax − b)_i| + 丸めの分。無限の境界の向きに掛かる列は行 (Ax = b) と
  ほかの列の有限の上下限からの含意の上下限を外へ広げて使い、θ = 0・1e-12・1e-10・1e-8・1e-6 の最小を採る) が有限で TOL·max(1, |c·x|)
  (範囲の確かめ =1 の range_rel と同じ尺度) 以下のときだけ受け入れる。そうでなければ緩めるのをやめて今までの道 (緩める前の許容) に戻す。
- 受け入れたときの下界: MIP の LP (`TwoStageLp::objective`) は c·x − gap を返す (受け入れのない求解では gap = 0 で前と同じ)。
  θ ≠ 0 を採ったら、記録する双対も (1 − θ) y にする (被約費用・双対の証明などが同じ乗数のラグランジュの形にそろう)。
  根の LP の同時実行 (内点法側)・G5SEQ (二段解法 → 内点法 + クロスオーバー)・根の LP の安全網の内点法では、クロスオーバーの仕上げの
  gap をそのスレッドから持ち帰る (`solve_race_both`・`seq_scale_cont`・`diag_both` は試作・診断の道なので持ち帰らない)。
- 診断: `MIP: HANDOFF: ...` (MIP_LOG のとき MIP の終わりに 1 行。引き継ぎの回数・時間、受け入れの回数・gap の最大・相対の最大、戻した回数)、
  `ENOMOTO_DEBUG_DUAL_TOL_NOISE` (仕上げごとの雑音・比・gap)。

### k の決め方 (shiftreg2-7 の根、`shift_noise0b.log`)

| 列 | \|d_j\| / max\|r\| |
|---|---|
| 引き継ぎの後に残る雑音の列 (206 列・318 列の 2 回) | 最小 0.15、中央値 0.53〜0.56、p90 1.3〜3.4、最大 2.1・7.3 |
| 本物の双対実行不能 (費用の摂動を外した直後、978 列・953 列) | 最小 0.2〜0.6 (雑音の列も混ざる)、p10 7.6e7〜8.4e8、中央値 3.7e8〜5.2e9 |

雑音の最大 7.3 の約 2 倍の k = 16 にした (本物の側の p10 とは 6 桁以上離れる)。

### 双対を使うほかの所 (HEAD5 の 2 点目)

| 使う所 | 形 | 扱い |
|---|---|---|
| 根・ノードの下界 (`objective()`) | c·x | c·x − gap にした |
| 被約費用の固定 (`store_root_redcost`・`local_redcost_fixing`) | `objective()` + 被約費用 (記録した y から) | objective が c·x − gap、y が (1 − θ) y になったので、ラグランジュの形にそろう |
| RCROW (`rc_row_build`) | `prune_limit − objective()` と被約費用 | 同上 |
| 双対の証明・衝突 (`add_dual_proof`) | 行の双対 y で行を足し合わせる | どの y でも正しい不等式なので変えない |
| 強分枝の打ち切りの下界 (SBCAPLB) | `std_lower_bound_safe` (自分で安全な値を計算) | 変えない |
| ROOTLP_SAFEBD | 同上 | 変えない |

### 結果

shiftreg2-7 (種 1、1T):

| 腕 | 根の LP | ノード | 暫定解 | 下界 | 秒 |
|---|---|---|---|---|---|
| 既定 (ROOTFAIL bh) | 解けない | 0 | 429〜482 | 206.7325 | 600 |
| k=16 (反転の線は前のまま、途中の形) | 27 秒 | 11 | 1000331 | 206.733 | 600 |
| k=16 + 反転の線をそろえる (gap の確かめの前) | 1.99 秒 | 2092 | **230.624** | 206.733 | 600 |
| 同 + RANGE_CHECK=5 | 1.98 秒 | 2269 | 230.624 | 206.733 | 600 |
| 最後の形 (gap の確かめ・L・(1 − θ) y) | 2.01 秒 (12817 反復、206.73305030) | 401 | 232.83 | 206.733 | 120 |
| HiGHS | – | 3847 | 231.03 | 230.05 | 300 |

最後の形の 120 秒: 受け入れ 499 回 (本当の許容で双対実行不能な列 延べ 28243、gap の最大 1.3e-2 = 相対 4.4e-10)、戻した回 47 (gap が大きすぎ 11、無限 36)。

P58 1T 種 1・60 秒 (反転の線をそろえた形、gap の確かめの前、`noise/p58_handoff_cmp.txt`): 引き継ぎは既定 2707 回・1.17 秒、k=16 2558 回・1.06 秒
(P58 には引き継ぎで時間を使う問題がない)。状態・ノード・目的値が既定と一致 39/58。(秒+10) の相乗平均の比 0.977 (どちらかが解けた 45 問)。

### 正しさの確かめ (`noise/`)

- Netlib 93 問 (変数 2 万以下、120 秒): 既定と k=16 (L の形) で状態・目的値が違うのは dfl001 (既定は 120 秒で時間切れ、k=16 は 5〜6 秒で最適、
  HiGHS との相対差 1.3e-12〜1.8e-15。2 回ずつ同じ) と boeing2 (最後の桁) だけ。ほかは目的値まで同じ (`netlib_def2.csv`・`netlib_n16L.csv`)。
- lp_fuzz (simplex・auto 各 3000 問、k=16): bad 0 (`lp_fuzz_n16L.txt`)。
- 最後の形 (72e28cc2f の上): check_default は既定・k=16 とも 6 問一致 (`check_default_final_*.txt`)。fuzz 一式 1T・4T (`fuzz_suite_noise.sh`、k=16 と ROOTFAIL bh):
  15 本ずつすべて rc 0・bad 0 (`fuzz_final_t1.txt`・`fuzz_final_t4.txt`)。THREADS-SEEN は渡したスレッド数と一致。
- Netlib・lp_fuzz は 4T の抜けを塞ぐ前の形で回した (塞いだ変更は MIP の LP の道だけで、単独の LP の道には触れない)。

### 次の計測 (HEAD5 の条件 3)

P58 × 300 秒 × 既定と k=16 を 4 分担 (`jobs_noise_p58_t1s1.json`・`t1s2`・`t4s1`・`t4s2`、各 116 本)。
回し方: `cd analysis/dynparam_20261223 && python3 run_dc.py ../shiftreg_20261223/jobs_noise_p58_t1s1.json ../shiftreg_20261223/res_noise_p58_t1s1_<名>.jsonl <作業木>`
(作業木は下の sha をビルドして lib_core.so を python/enomoto_solver/_core<EXT_SUFFIX> に写したもの)。

## 10. P58 1T 種 1 の結果と、10teams (整数目的で根で閉じなくなった) の直し

### 10.1 P58 1T 種 1 (fe6615601、300 秒、`res_noise_p58_t1s1_JJTM.jsonl`)

- (秒+10) の比 k=16/既定: 1.032、95% 区間 [0.987, 1.100]。節点数と目的値が同じ組を 1 と数えた比 1.029 (同じ組 58 中 50)。
- 解けた数: 既定 49、k=16 48 (mas74 が 266.0 秒 → 時間切れ)。目的値の食い違いはない。
- 速くなった: mzzv42z 0.72、roll3000 0.76、qiu 0.86、h80x6320d 0.91、physiciansched6-2 0.93、neos5 0.93。
- 遅くなった: 10teams 4.64 (2.3 → 46.9 秒、節点 0 → 16501)、mc11 1.31、pk1 1.26、timtab1 1.24、eil33-2 1.16、neos-911970 1.14、mas74 1.12。
  10teams を除くと比はおよそ 1.005。

### 10.2 10teams の原因

- 根の LP 値・最適値は既定と同じ (924)。分かれ目は根の最初のサブ MIP (root reduced cost、1065 列) で、既定は 239 節点で 924 を見つけ、
  k=16 は 250 節点 (上限) で解なし。その後は木に入って 16501 節点。
- そのサブ MIP の中で、節点の LP を 1 回だけ緩めた許容で受け入れていた (247 列、gap 5.0e-7、c·x 904)。節点の下界が 904 でなく
  904 − 5e-7 になる。サブ MIP にはまだ暫定解がないので刈りの判定は変わらないが、下界の同点が崩れて節点の選び方・擬似費用が変わる。
- 診断の knob `ENOMOTO_DEBUG_NOISE_NOGAP` (`g` で gap を記録しない、`t` で双対を (1 − θ) に縮めない。調べる用で、正しくない下界になりうる)
  で確かめた: `g`・`gt` は 0 節点・2.1 秒に戻り、`t` は 16501 節点のまま。gap を引くことそのものが原因。
- 格子の点への切り上げは、報告の下界 (`step_lb`)・閉じる判定 (`step_complete`)・刈りの上限 (`prune_limit_of`、暫定解の側) にだけあり、
  節点の LP の下界には掛かっていなかった。引く順 (先に切り上げてから引く) の誤りはない。既定では c·x そのものが格子の点なので、
  切り上げが要らなかっただけ。

### 10.3 直し (HEAD5 の判断: 証明に使う所は切り上げ前の安全な下界のまま)

- `TwoStageLp` に目的値の格子を持たせる (`set_objective_grid(Some(obj_step))`)。Solver が自分の LP を作った直後 (`solve_with`、
  主・サブ MIP・再スタート・4T の従で同じ道) に、刈りの刻み `obj_step` を渡す。格子は c·x (目的の定数項を含まない) の上で原点 0。
  費用を変えると (`set_costs`) 元の費用に戻すまで使わない。
- 口を 2 つに分けた。
  - `objective()`: 安全な下界 l = c·x − gap (直す前と同じ値)。証明に使う所はすべてこちら。
  - `objective_node()`: 整数解の下界 min(c·x, r)。r は l 以上の最小の格子の点。整数解の c·x は格子に乗り l 以上なので r 以上で、
    min(c·x, r) ≤ r は整数解の下界として安全。c·x が格子の点ちょうどなら c·x そのもの (gap のない求解と同じ値)。格子がなければ l。
    gap が 0 (既定) なら c·x で、値は 1 ビットも変わらない。
- 使い分け (HEAD5 の依頼は「証明に使う所を切り上げ前の口に替える」。見落としが危険側に残らないよう向きを逆にした):
  `lp.objective()` を読む所 (solver.rs の 122 箇所とほかのファイル) は全部そのまま l。`objective_node()` を使うのは、
  節点の LP の下界を決める 1 箇所 (`node_obj`、solver.rs の節点の LP を解いた直後) だけ。`node_obj` の使い先のうち証明に使う
  被約費用の固定 (`local_redcost_fixing`) と退化した双対による固定 (`degen_dual_fixing`) には、切り上げ前の `node_obj_lb` を渡す。
  `node_obj` のほかの使い先は刈り (`node_obj >= prune_limit`)・子の下界・擬似費用の観測・推定・分枝の選び・統計で、
  どれも整数解の下界であればよい。根の固定の記録、Lagrange・双対の証明行、衝突の行、節の右辺、強分岐の子の値は `objective()` (l) のまま。
- 単体テスト: `objective_grid_rounds_polished_bound` (mip_lp.rs: 切り上げ、c·x を越えない、費用を変えたら使わない、`objective` は切り上げない)、
  `objective_grid_origin_and_scale` (problem.rs: 乱数の小さな問題 300 個で、定数項 0・0.25・−7.3・1000.1 と費用の倍率 1・2.5・0.5・3 のとき、
  Solver が渡す刻みの格子は c·x の上で原点 0、整数の点の c·x が刻みの倍数、gap を置いたとき objective ≤ objective_node ≤ 整数の最適値)。
- 10teams k=16 (1T 種 1): 0 節点、2.2 秒、根の下界 924.0 (既定 2.3 秒)。
- 診断 `ENOMOTO_DEBUG_OBJ_GRID=1`: gap のある求解で `objective_node` を読むたびに c·x・gap・格子を印字する。
- 確かめ (73715c76a の上): check_default 既定・k=16 とも全部一致 (`noise/check_default_grid_*.txt`)。fuzz 一式 (`fuzz_suite_noise.sh`、k=16) は
  1T・4T とも 15 本すべて rc 0・bad 0 (`noise/fuzz_grid_t1.txt`・`fuzz_grid_t4.txt`)。10teams 種 1 は k=0・k=16 とも 0 節点 (`noise/tenteams_grid.txt`)。
