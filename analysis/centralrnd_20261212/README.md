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

### 5.1 結果 (600 秒、seed 1)

| 問題 | 並列 | 既定 | B | 内点からの丸め (B) |
|---|---|---|---|---|
| irish-electricity | 1T | (3 節: なし) | 4.009e6 (最初の解 123 秒) | 解を出した |
| irish-electricity | 4T | 5.891e6 (最初 6.580e6、76 秒) | (4 節: 4.053e6) | 既定は門で回らない |
| neos-2746589-doon | 1T | なし | なし | 解なし |
| rd-rplusc-21 | 1T | なし | 1.656e5 (66 秒) | 解なし (別の道筋で見つかった) |
| map16715-04 | 1T | -95 | -95 | -24 を出した (最終は同じ) |
| splice1k1 | 1T | -154 | -154 | 解なし |
| supportcase10 | 1T | 10 | 10 | 解なし (既定は門で回らない) |
| nursesched-medium-hint03 | 1T | 721 | 722 | 解なし |
| neos-848589 | 4T | 3377.37 (memory_limit) | 3377.37 (memory_limit) | 解なし |
| map10 | 4T | -487 | -495 | 解なし |
| supportcase12 | 4T | -7429.03 (memory_limit、600 秒) | -7245.90 (memory_limit、104 秒) | 解なし |

- 内点からの丸めで効いたのは irish-electricity だけ。ほかの 9 問は丸めが解を出さず、違いは道筋が変わったことによる。
  - rd-rplusc-21 で B だけが解を得たのは、根の後の道筋の違い (ROOTRESTART2 の前に見つかった解) で、丸めの手柄ではない。
  - nursesched (721 → 722)、map10 (-487 → -495) も同じく道筋の揺れ。
- supportcase12 4T は両方とも MEMCAP の境 (約 6 GB) で memory_limit。B では 104 秒で境を越え、解が悪い。丸めの所要メモリではなく境の揺れと見るが、1 回だけなので確かではない。
- 1T の根の時間の負担: B は IPM を内点の解に使い直すぶん、doon・splice1k1 では丸めの所要時間がむしろ短い (1.7 対 2.6 秒、10.6 対 27.6 秒)。
- まとめ: B は irish-electricity の解を大きく良くし (4T で 5.89e6 → 4.05e6)、ほかでは目立った害は見えない。ただし supportcase12 の memory_limit が早まった件があり、既定にするかは利用者の判断に回す。

### 5.2 害の確かめ (HEAD5 の依頼、`plan2.sh`、要約は `summ2.py`)

supportcase12 4T 600 秒を 2 回ずつ (`res_sc12a.jsonl`・`res_sc12b.jsonl`):

| 回 | 既定 | B |
|---|---|---|
| a | memory_limit 137 秒、-7188.7 | memory_limit 106 秒、-7217.2 |
| b | memory_limit 111 秒、-7196.7 | memory_limit 97 秒、-7214.8 |

- ログは 2 回目 (b) のものだけ `logs/sc12b_*.log.gz` (a は同じ名に上書きされた)。
- 既定も 110〜140 秒で境を越えた (5.1 節の既定は 600 秒まで持った)。境を越える時刻は回ごとに揺れ、B のせいではない。止まった時の値は B の方がむしろ良い。

P58 (60 秒、`res_p58.jsonl`) と lcgproof の P58 に無い 11 問 (300 秒、`res_lcgp.jsonl`)、種 1、1 回ずつ:

| 集合 | 並列 | 解けた数 既定 / B | 時間の幾何平均比 B/既定 | 根の LP の秒の和 既定 / B |
|---|---|---|---|---|
| P58 | 1T | 44 / 43 | 1.012 | 12.36 / 12.52 |
| P58 | 4T | 48 / 48 | 0.979 | 2.41 / 2.48 |
| lcgproof 11 | 1T | 4 / 4 | 1.020 | 4.65 / 4.99 |
| lcgproof 11 | 4T | 6 / 5 | 1.040 | 7.93 / 7.19 |

- 根の LP の秒は変わらない (差は計り方の揺れの幅。最大は mzzv42z 1T 0.96 → 1.19 秒、turama 4T 3.32 → 2.82 秒)。`IPM_MODE=1` と `IPMRND_GRACE=1` は根の LP の後の IPM の発見法にだけ効き、根の LP そのものには触れない。
- 1T は決まった道筋なので、違いは B が発見法の結果を変えたことによる。
  - 落ちた 1 問: timtab1 1T (既定 56.2 秒で最適、B は 60 秒で打ち切り)。境の近くの問題。
  - ほかの差: misc07 47 → 35 秒、nw04 18 → 14 秒、neos-911970 38 → 55 秒、noswot 9 → 11 秒、markshare_4_0 10 → 8.5 秒。どちら向きもある。
- 4T で落ちた 1 問: wachplan (既定 172.7 秒で最適、B は 300 秒で打ち切り)。過去の既定でも 300 秒で打ち切りの回がある (`analysis/` の別の確かめで def_t4_300 が 2 回 time_limit)。揺れの範囲と見る。
- まとめ: 解けた数・時間とも揺れの幅で、目に見える害は無い。irish-electricity の解の改善 (4T で 5.89e6 → 4.05e6) と引き換えに損は小さい。

## 6. 判断: 保留 (利用者の判断、2026-12-13)

- B (`CENTRALRND=gl` + `IPMRND_GRACE=1` + `IPM_MODE=1`) を既定にすることは一旦保留。試作は既定切のまま残す。
- 根と並行に回す形は、スレッドが増えすぎるので採らない。
