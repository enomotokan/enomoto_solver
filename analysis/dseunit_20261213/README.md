# 厳密な DSE 重みの計算の中の超疎の単位 BTRAN の手間の数えの直し (2026-12-13、HEAD5 の依頼)

## 1. 問い

impabs (FnawU 4b68ea3512) の後、1T の根の LP の中の LCG (ROOTLCG `l`) が伸びた
(analysis/rootlp_iter_20261211 の 16.1 節)。

| 問題 | 根の LP | LCG |
|---|---|---|
| ns1116954 | 11.1 → 21.8 秒 | 2.3 → 12.5 秒 |
| neos-3555904-turama | 6.2 → 12.2 秒 | 2.0 → 10.0 秒 |

ROOTLCG `l` の予算は手間の時計 (`ticks::total()`) で測る (`left = share*(el - spent) - spent`)。根の LP の手間が実際の秒より大きく数えられると、LCG の取り分も膨らむ。

## 2. 原因

- 根の LP は尺度を揃えた写しで解く (`solve_scaled`、mip_lp.rs)。その後、元の尺度で温めて解き直す (`dse_cache=None`)。
- この解き直しで、厳密な DSE 重み (`ENOMOTO_MIP_DSE_INIT` の `u`) を `DseState::from_basis_sparse` が作り直す。行数 m 回の超疎の単位 BTRAN (`dse_exact_row_sparse`) を使う。
- 超疎の経路でも、単位 BTRAN は 1 回ごとに長さ m の固定の分を足していた。足していたのは 2 か所:
  - `u_transpose_sweep_heap` の `tk = m`;
  - R-eta の後の `add_tick(m)`。
- ns1116954 (m = 118542) では、このため LU の生の手間が m² 規模 (約 2.8e10) になった。根の LP の手間は 74.5 tick-秒と数えられたが、実際は約 8 秒。

## 3. 直し

src/simplex/lu.rs と src/simplex.rs を直した。

- 厳密な DSE 重みの計算の中では (`DseTickGuard` が `UnitTickGuard` を持つ間)、超疎の経路の手間を走査した分だけ数える。対象は `from_basis_sparse`・`from_basis_stoppable` (疎)・`fill_missing` (疎)。
  - `U^T` 段は触れた位置の数を数える。全走査に落ちたら m を数える。
  - `L^T` 段も触れた位置の数を数える。全走査に落ちたら m を数える。
- 既定で入。`ENOMOTO_DSE_UNIT_TICK=0`・`off` で前の数え。
- 解く中身 (演算) は変えない。変わるのは手間の数えだけ。

## 4. 結果

### 4.1 3 問 1T 60 秒 種 1 (res3.jsonl)

| 問題 | 形 | 根の LP 秒 | 根の LP の手間 (tick-秒) | ROOTLCG `l` | 結果 |
|---|---|---|---|---|---|
| ns1116954 | 既定 | 9.35 | 11.08 | 6 回 2.43 秒 | 時間切れ (ノード 3) |
| ns1116954 | 前の形 | 15.10 | 80.45 | 28 回 12.53 秒 | 時間切れ (ノード 3) |
| neos-3555904-turama | 既定 | 3.60 | 5.09 | 2 回 2.02 秒 | 時間切れ -34.7 / -41.4 |
| neos-3555904-turama | 前の形 | 8.03 | 28.67 | 13 回 9.98 秒 | 時間切れ -34.7 / -41.4 |
| net12 | 既定 | 0.20 | 0.32 | 1 回 0.05 秒 | 最適 214 (ノード 91) |
| net12 | 前の形 | 0.18 | 0.99 | 0 回 | 最適 214 (ノード 21) |

- 根の LP の時間と LCG の時間は、impabs の前の水準 (11.1 秒 / 2.3 秒、6.2 秒 / 2.0 秒) に戻った。
- 根の LP の手間は、実際の秒に近くなった。

### 4.2 P58 1T 60 秒 種 1 (res_p58.jsonl)

既定 (def)・前の形 (old)・既定の 2 回目 (def2) を比べた。

- 解けた数: 既定 43 / 前の形 44 / 既定の 2 回目 43。
- 時間比 (既定 / 前の形、1 秒を下限とした幾何平均): 1.014。
- 根の LP の秒の和: 既定 13.3 / 前の形 21.3。
- 決定性: 既定と 2 回目は、解けた問題 (状態・目的値・ノード) が全部一致した。食い違った 14 問は、どれも時間切れの回のノード数 (壁時計の 60 秒の打ち切り) だけ。
- 前の形と分かれた問題:
  - neos-911970: 前の形は 38.5 秒で最適、既定は時間切れ。この問題の 1T は、過去の既定でも 15〜113 秒、120 秒で時間切れの回もあり、道筋次第で大きく揺れる。
  - mc11: 44.7 → 55.1 秒。
  - mik-250-20-75-4: 13.9 → 18.1 秒。
  - neos-827175: 4.9 → 4.1 秒。
- どれも手間の数えが変わり、手間で測る予算の配分 (1 スレッドの時計) が変わって道筋が分かれたもの。誤差の範囲 (中立) とみる。

### 4.3 正しさ

- check_default: mik-250-20-75-4 のノード数が 20449 → 22831 に変わった (目的値は同じ。2 回解いて同じ)。`ENOMOTO_DSE_UNIT_TICK=0` では全部一致した (check_default_old.out・check_default2.out)。基準 `ref_default.json` を書き直した。
- fuzz の一式 1T・4T (fuzz.out): smallcoef 以外は bad 0。smallcoef は 1T 128・4T 131 で、前からの分 (129/131 前後) と同じ水準。
- cargo test: 530 通過・0 失敗。

## 5. 同じ数えの洗い出しと直し (plan2、HEAD5 の依頼)

超疎の単位 BTRAN (`solve_transpose_unit_work_sparse`) の呼び手を洗った。続けて呼んで結果を非零の位置だけ使う所は、長さ m の固定の分を数えないようにした。`ENOMOTO_DSE_UNIT_TICK` の文字で場所を選ぶ (既定 `dbc`、`0`・`off` で前の数え、`d` で 4 節の版)。

| 文字 | 場所 | 呼ばれ方 |
|---|---|---|
| `d` | 厳密な DSE 重み (`DseTickGuard`) | 行ごとに m 回 (4 節) |
| `b` | `basis_inverse_row_sparse` (mip_lp.rs) | ノードの固定の候補ごと (solver.rs の 2 か所) |
| `c` | クロスオーバーの双対の押し出しの先読み (crossover.rs) | 候補の列ごと、並列の中 (見張りはスレッドごとに置く) |

そのままにした呼び手 (1 回ごとに長さ m の仕事が実際にあるので、m を数えるのが正しい):
- 主ループのピボット行の BTRAN。
- 密な `basis_inverse_row`: separation の Gomory など。長さ m の配列を作って返し、呼び手が全部を回す。
- 仕上げの `unit_btran_sparse_into`: 同じピボットで DSE 重みを m 行更新する。

結果 (P58 1T 60 秒 種 1、res2_p58.jsonl。n = 既定 `dbc`、d = `d` だけ、n2 = 既定の 2 回目):
- 解けた数: 43 / 43 / 43。
- 時間比 (n / d): 0.999。15% を超えて時間の変わった問題も、状態の変わった問題もない。
- 状態・目的値・ノードが n と d で同じ問題: 58 問中 46 問。
- 決定性: n と n2 で、解けた問題は全部一致。
- check_default: 全部一致 (check_default_p2.out)。
- fuzz の一式 1T・4T: smallcoef 以外は bad 0 (fuzz2.out)。smallcoef は 128 / 131 で、前と同じ。
- cargo test: 532 通過。

## ファイル

- run.py: centralrnd の run.py の写し。残す行に ROOTLCG `l`・root LP work・SIMPLEX_SCALE を足した。
- tags.json: 形の一覧。
- plan1.sh・plan2.sh: 確かめの台本。plan1.out・plan2.out はその出力。
- res3.jsonl・res_p58.jsonl・res2_p58.jsonl: 計測の結果。
- check_default*.out・fuzz.out・fuzz2.out: 正しさの確かめの出力。
- logs/: 各回のログ (gzip)。
