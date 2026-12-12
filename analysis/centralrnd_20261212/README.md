# irish-electricity の解の側: 内点からの丸めを HiGHS の central rounding に寄せる (2026-12-12、HEAD5 の依頼。Gzxc から引き継ぎ)

HEAD5 の依頼: 当方は irish-electricity で、4T が 6.58e6、1T が解なし。HiGHS は central rounding (内点の解の丸め) で、43〜60 秒に 3.75e6 前後を出す。
当方に同じ働きのものがあるかを調べ、なければ HiGHS の `HighsPrimalHeuristics::centralRounding` に当たるものを試作する (印つき、既定は切)。
確かめは irish-electricity と、解の悪い問題 (rel240d の worse_primal の一覧)。

## 1. 当方に同じ働きのものはある

- `src/mip/heur_ipm.rs` の `interior_rounding` (根のヒューリスティクス「interior rounding」) が、同じ働きのもの。
  - 内点法の点 `x_c` と根の LP の頂点 `x_lp` を結ぶ線上の点を丸めて固定・伝播し、連続部分を LP で解く。
- irish-electricity 1T で解が出ない理由 (analysis/worse_primal_20261211 の 8.3 節の C 型):
  1. 門: 根の LP の秒 (69 秒) が予算 (時間の上限の 5% = 30 秒) を超えるので、内点法を始めない (`ROOTCAP` の `k`)。
  2. 門を外しても、内点法が予算を使い切り、丸めた点を 1 つも試さない (`logs/irish_gate.log.gz`)。
     Gzxc の試作 `ENOMOTO_MIP_IPMRND_GRACE=1` (予算をもう 1 つ分) で 3〜5 点を試すが、通らない (`irish_grace`・`irish_m1`)。
  3. 通らない理由 (`ENOMOTO_MIP_DEBUG_RR`、`irish_rr`・`irish_A`):
     - 費用つきの内点 (既定の `ENOMOTO_T_MIP_IPM_MODE=0`、最適面の中心) では、3 点とも 94% 固定したところで同じ列の伝播が矛盾する。
     - 費用 0 の内点 (`=1`、実行可能領域の中心) では、5 点のうち 3 点が整数を全部固定できる。
       ところが、連続部分の LP が反復の上限 max(2 × ノードの平均反復, 1000) = 1000 で止まって落ちていた。
       HiGHS の `tryRoundedPoint` の上限は max(10000, 2 × 最初の根の LP の反復) で、irish なら約 9 万。

## 2. 試作 `ENOMOTO_MIP_CENTRALRND` (既定は空 = 前の形)

- `g`: 根の LP の秒で内点法を始めない門を使わない (HiGHS の central rounding は根の LP の重さで止めない)。
- `l`: 丸めた点の連続部分の LP の反復上限を、max(10000, 2 × 最初の根の LP の反復) 以上にする (HiGHS と同じ数)。

## 3. irish-electricity 1T 300 秒

| 設定 | 内点からの丸め | 最初の解 |
|---|---|---|
| 既定 | 回らない (門) | なし |
| `IPM_HEUR_LPGATE_MULT=10` (門を外す) | 0 点 | なし |
| + `IPMRND_GRACE=1` | 3 点、伝播の矛盾 | なし |
| + `IPM_MODE=1` | 5 点、3 点が LP の上限で止まる | なし |
| A: `CENTRALRND=gl` + `IPMRND_GRACE=1` | 3 点、伝播の矛盾 | なし |
| B: `CENTRALRND=gl` + `IPMRND_GRACE=1` + `IPM_MODE=1` | 4 点目で連続部分の LP が最適 | **4.040e6 (107 秒)** |

- HiGHS は 1T で、59.5 秒に central rounding で 3.81e6 を出す。当方の B は、根の LP が 67 秒かかるぶん遅い。
- 4T と、解の悪い問題での確かめは続けて行う。

## 4. irish-electricity 4T 600 秒 (B の設定、`logs/irish_B_t4.log.gz`)

- 内点からの丸めが 3 点目で解を出した (根、27 秒の丸め)。
- 暫定解の推移: 6.580e6 (75 秒) → 4.064e6 (114 秒) → 4.053e6 (309 秒)。
- 前の既定は 6.580e6 (LCG スレッドの解だけ)、HiGHS は 3.745e6。

## 5. 確かめ (`plan1.sh`、結果は `res.jsonl`)

- irish-electricity 1T (B)、4T (既定)。
- worse_primal で先端でも悪いままの問題で、既定と B を並べる。
  - 1T: neos-2746589-doon・rd-rplusc-21・map16715-04・splice1k1・supportcase10・nursesched-medium-hint03。
  - 4T: neos-848589・map10・supportcase12。
  - bab2 は前処理が終わらない別の件なので外した。
