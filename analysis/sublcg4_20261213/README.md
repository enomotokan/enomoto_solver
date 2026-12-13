# SUBLCG の推論だけの形 (文字 `p`) の比べ (既定 / SUBLCG=1 / SUBLCG=rnap、12/13〜)

利用者の案 (HEAD5 経由、12/13): SUBLCG の前段を、推論だけの軽い形にする。
今の形 (slc) は前段が重い (RENS で 1 回約 13 秒、修理を重ねても解が出ない) ので、探索と修理をやめて、学んだ節の推論の得だけを取る。

## 形 (src/mip/sublcg.rs の文字 `p`)

- 仮定 (サブ MIP の固定・締めのうち、外側の大域の境界より締めた整数列の境界) を LCG の探索役の定義域に置き、伝播の固定点で止める
  ([`Engine::set_assume_only`]、RUINLM の印 `g` と同じ口)。決定 (探索) も core による修理もしない。
- 伝播に使うもの: 行・論理の制約と、木の衝突のプールの節。
  - 節は、前回の取り込みから増えた分を毎回足す (`LitConflictPool::since_with`、木の LCG が学んだ節も含む。`LCGSHARE` の `c` と同じ守り)。
  - 大域の境界が変わっていれば、探索役の始めを今の根の定義域に置き直す (`LCGSHARE` の `b` と同じ形)。
- 矛盾したら、その近傍を捨てる (サブ MIP を解かない)。core が空なら、打ち切り値より良い解がどこにもないので木を閉じる (`root_dead`)。
- 矛盾しなければ、伝播で締まった境界と、探索役の節のうち締めた境界でまだ満たされていない 0-1 列だけの節を行にしたものを持たせて、
  サブ MIP に渡す (前の手順 4 と同じ形)。
- 手間の枠は使わない (伝播の固定点で止まる。安全網はサブ MIP の時間の上限)。
- 数え (腕 RINS・RENS・ALNS ごと、`SUBLCG summary` の行): calls、dropped (矛盾で捨てた)、empty (木を閉じた)、tightened (締めた列)、
  rows (足した行)、imported (取り込んだ節)、ms (前段の秒)、passed・sub-found (渡したサブ MIP が解を出した)。
- 診断 `ENOMOTO_MIP_SUBLCG_CHECK=1`: 捨てた近傍もサブ MIP で解き、打ち切り値より良い解が出たら `SUBLCG_BAD` を出す。

## 正しさの確かめ

(下に書く)

## 比べ

- 組:
  - def: 今の既定。
  - slc: `ENOMOTO_MIP_SUBLCG=1` (探索と修理つきの今の形)。
  - slp: `ENOMOTO_MIP_SUBLCG=rnap` (推論だけの形)。
- 集合: 解探しの 56 問 (4T、600 秒) と P58 (1T・4T、60 秒)、種 1・2。
- 分担表 `shards.json` は `plan.py` が作り、`run.py K` で回す。同じ (問題, スレッド数, 種) の 3 つの組は、同じ分担の中で同じ台が続けて解く。
  - 分担 0〜17 が種 1 (ps 0〜13、p58 14〜17)、18〜35 が種 2。
- 集計: `python analysis/sublcg4_20261213/agg.py` と `python analysis/primalset_20261211/summ.py analysis/sublcg4_20261213/res_s*.jsonl --base def_t4`。
- turia (neos-4413714-turia) で学んだ節を持ち続けてメモリが増えた件も、最大 RSS で見る (agg.py の「最大 RSS」)。
