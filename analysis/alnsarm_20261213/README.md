# ALNSARM: 以前の腕の近傍を ALNS-CP の近傍として並べる試作 (2026-12-13、GZRx)

HEAD5 の依頼 (利用者の承認済み)。既定の ALNS-CP (`src/mip/alns_cp.rs`) の近傍は 3 本 (rins・random・graph) で、以前の木の大近傍探索の
6 本の腕にあった近傍のうち、コードはあるが既定では使われていないもの (crossover・DINS・local branching・proximity search・mutation) を、
ALNS-CP の近傍として並べ、同じ UCB と難しさ d の仕組みで選ばせる。

## 1. 作ったもの (d235df485)

- 試作の変数 `ENOMOTO_MIP_ALNS_ARMS` (既定は切)。値の文字で近傍を足す (全部入りは `cdlpm`)。

  | 文字 | 番号 | 名前 | d の使い方 |
  |---|---|---|---|
  | `c` | 7 | crossover | 暫定解とプールの 2 解 (暫定解と整数部が違う解から乱数で) で値のそろわない整数列を先に外し、足りない分を乱数で埋める。外す数は ⌈d × 動ける整数列の数⌉ |
  | `d` | 8 | dins | 暫定解と LP 解の差 \|inc − x\| の大きい整数列から ⌈d × 動ける整数列の数⌉ 個を外す。外した列は DINS と同じく 暫定解 ± max(差, 1) に締める |
  | `l` | 9 | lbranch | 何も固定せず、暫定解からの 2 値列の Hamming 距離 ≤ k の行を足す。k = ⌈d × 動ける 2 値列の数⌉ (距離の上限) |
  | `p` | 10 | proximity | 目的を暫定解からの Hamming 距離にし、元の目的 ≤ z − θ の行を足す。θ = (1 − d) × (z − 大域の下界) (目的の改善の幅)。θ の下限は今の proximity search と同じ (目的の刻み、なければ相対 1e-4) |
  | `m` | 11 | mutation | 乱数で選んだ ⌈d × 動ける整数列の数⌉ 個を外す (形は `random` と同じだが、d と UCB の状態を別に持つ) |

  - 新しい決め打ちの閾値は置いていない。以前の実装にあった閾値 (crossover の固定率 0.5 未満なら使わない、DINS の固定率 0.3 未満なら使わない、
    mutation の固定率 0.7、local branching の k の初め 18 と 1.5 倍の上げ下げ) は使わず、外す量・距離・幅はすべて d から決める。
  - proximity の向き: d が大きいほど近傍が広い向き (d = 1 で「どれだけでも良くなる解」の全体、d → 0 で空) をほかと揃えた。
    解き切った (最適・実行不能) ら d を上げ (θ を小さく)、上限で止まったら d を下げる (θ を大きく)。
  - 作れない近傍 (`alns_cp_build` が None: lbranch・proximity で動ける 2 値列がない、dins で LP 解がない) は、その求解では UCB の候補から外す
    (回数・手間を付けない。FinV の近傍が LCG の探索役がないときに使う扱い。rins はいつも候補に残す)。
    crossover でプールに暫定解と違う解がなければ、乱数の近傍と同じになる (`xo` と同じ扱い)。
- 近傍を作る口 (FinV の「LCG の衝突を使う近傍」と合わせる形、FinV に提案済み): `Solver::alns_cp_build(k, d, free, x, inc, z0) -> Option<Nbhd>`。
  `Nbhd::Relax(外す整数列)` (残りは暫定解に固定、今の 7 本と crossover・mutation) か `Nbhd::Problem { sub, cutoff, size }` (行・目的・境界を変える近傍:
  dins・lbranch・proximity)。d の上げ下げ・利得 (相対改善 ÷ (1 + 手間))・UCB は `alns_cp_run` で全近傍に共通。番号 12 以降は FinV の近傍に空けてある。
- 記録: 近傍ごとの手間 (tick 秒) の和 `work` を足し、`ENOMOTO_MIP_ALNS_ARMS` が付いたときは求解の終わり (`ENOMOTO_MIP_LOG`) に
  `ALNS-CP arms (calls/improved/work): rins 29/2/6.14, random 29/0/5.53, ...` を 1 行出す (使う近傍だけ)。
- 既定の道筋: 近傍の番号を足しただけで、既定では足した近傍を選ばない (UCB は `arm_on` の近傍だけから選ぶ)。
  `ALNS-CP summary` の行は、試作の近傍を使わないときは今までと同じ 3 本の形。

### 1.1 動きの確かめ

- neos-5107597-kakapo 4T 400 秒 (`cdlpm`): 8 本が全部呼ばれた (各 28〜29 回)。改善は rins の 2 回だけ。d は lbranch・proximity が 0 に近づいた
  (0.3 秒ほどの 1 回の期限で解き切れない)。
- UCB は 10 回までは無限大 (CP-SAT と同じ) なので、近傍が 8 本だと 88 回呼ぶまでは順に回すだけになる。60 秒の求解ではここで終わることが多い
  (依頼のとおり本数は絞っていない)。

## 2. 計測の計画

- 問題: gapb (解の悪い問題 32 問、analysis/lcgprimal_20261211/shards_gapset.json) と P58 (analysis/scipslow_20261119/shards_P.json) の 90 問 (重なりなし)。
- 腕: `def` (既定) と `a` (`ENOMOTO_MIP_ALNS_ARMS=cdlpm`)、1T・4T、600 秒と 60 秒、種 1。
- 見るもの: 暫定解の値・primal integral (結果の `trace` から)・解く時間。
- 分担: `plan.py` で 8 分担 (11〜12 問、各約 8.3 時間)。同じ (問題, 種) の腕は同じ分担で続けて回す:
  `python analysis/alnsarm_20261213/run.py sK_600 def_t1,a_t1,def_t4,a_t4 1 shardK 600` と `... sK_60 ... 60`。計測中はビルドしない。

### 1.2 誤答の確かめ (2c4308774)

- `fuzz.sh cdlpm` (ENOMOTO_* を全部外して `ENOMOTO_MIP_ALNS_ARMS=cdlpm`、1T・4T、highspy 1.16.1): 14 種 × 2 の全部で誤答 0
  (tiny の REFBAD 1 は比べ先の HiGHS の誤り、seed 134。ほかの試作の fuzz と同じ)。cargo test 532 本が通った (20 本は ignored)。
- check_default (d235df485): 6 問とも基準と一致 (air03 0・neos8 0・exp-1-500-5-5 0・qnet1 28・mik-250-20-75-4 22831・markshare_4_0 342452)。
  2c4308774 の変更は試作の近傍の中だけ (`off` は既定の 3 本では立たない: rins・random・graph は None を返さない)。
- 分担 1〜7 の台には「f72b6a77f 以降のビルド」と伝わっている。f72b6a77f〜db4c9caf2 の前のビルドでは、作れない近傍 (2 値列のない問題の lbranch・proximity) を
  乱数の近傍で代える (2c4308774 の前の扱い)。腕 `a` の結果を読むときは台ごとのビルドを確かめる。
