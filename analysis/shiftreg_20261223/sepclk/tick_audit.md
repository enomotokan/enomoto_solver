# 手間の差 (`crate::ticks::total()` の差) が並列の区間をまたぐ所の振り分け (HEAD5 の依頼、4dc9a1fa3 のソースを読んだだけ)

`crate::ticks::total()` はスレッドごとの数え。主のスレッドで差を取る区間に作業のスレッドの仕事があると、その手間は載らない
(足し戻すのは CUTPIPE の `add_raw` だけ。domain.rs・sblpp.rs の `add_raw` は診断の手間を差し引いて戻すためのもの)。
主が待つだけの fork-join は、主に載る分がいつも 0 なので走りごとには揺れない (1T と 4T で値が違うだけ)。
**4T で走りごとに揺れる**のは、主も仕事を取る次の 2 か所を区間に含むとき。

- 根の分離の表の行の集約 (separation.rs の `main_take`)。作業のスレッドの分は `SEP_PAR_TICKS` に入るが、主の取り分が時刻で変わる。
- PARSB の `q` の流し (solver.rs の 31426〜31476・32429〜32474、既定 `1q`、4T)。待ち行列に足す数が `pp.unstarted()` (作業のスレッドの進み)、
  木では `pl.idle` で決まり、主が逐次で解く強分枝の子の LP の数が走りごとに変わる。作業のスレッドの LP の手間は足し戻さない。

## 作業のスレッドを起こす所 (主が待つ形)

| ファイル:行 | 中身 | 既定 | 足し戻し |
|---|---|---|---|
| separation.rs:6783 | CUTPIPE | 入 | あり (`add_raw`) |
| separation.rs:11685 | 表の行の集約 (主も取る) | 根・4T | `SEP_PAR_TICKS` だけ。揺れる |
| separation.rs:12379 | `sep_parallel_parts` | 試作 `SEP_PARALLEL` | `SEP_PAR_TICKS` だけ |
| separation.rs:12659 | 経路集約の並列 | 根・4T | `SEP_PAR_TICKS` だけ |
| solver.rs:31457・31561 | PARSB (`q` の流し・塊) | `1q`・4T | なし。揺れる |
| solver.rs:32367 | PAR_SB | 試作 | なし |
| mod.rs:11283 | LP による固定の窓 (rayon) | PREPAR `ple` | `total()` にはなし (premarg の HELPER・`probe_ticks` には入る) |
| mod.rs:13877・14307 | プロービング・同値の組の窓 | `p`・`e` | HELPER だけ |
| prelcg.rs:2922 | PRBPAR | 入・4T | なし |
| mod.rs:5615・5747 | 早めの FJ・FJ + Local-MIP | `fl` | なし |
| solver.rs:8204 (heuristics.rs:2730) | 根の RENS を別のスレッドで (主は待つ) | `RENS_RESUME=1` | なし |
| solver.rs:42675 | 並列のサブ MIP (根では `join_submips` で待つ) | 4T の根 | なし |
| ほか (prelcg.rs:1602・4120、mod.rs:1958、solver.rs:13072・43517、compsplit.rs:713) | 試作か未確認 | – | なし |

非同期のもの (FJ・木のスレッド・lcgthread・sideflow・t1primal・tpre・prechain など) は主が区間の中で待たないので、区間の差には関わらない。

## (a) 判断に使い、4T で揺れうる・1T と値が違う所

| ファイル:行 | 判断 | またぐ区間 |
|---|---|---|
| solver.rs:12397・12430 (`ENOMOTO_MIP_TICKS` の `t`、既定) | 木の分離の手間の割合 (`node_cut_ticks < 0.1 × (total − ticks0)`) | ticks0 から根の表の行の集約 (揺れ)・並列のサブ MIP・RENS・PARSB (揺れ) |
| solver.rs:12422 (`k`、既定) | `node_cut_frac_ok` の予算 | 同上 |
| solver.rs:24566 (`n`、既定) | LNS に使える手間 | 同上 |
| heuristics.rs:2530 (`u`、既定) | サブ MIP の手間の予算 (4T では木で効く) | 同上 |
| solver.rs:21970 | 木の中の再スタートの仕事の条件 | 木の PARSB (揺れ)、根の並列の部分は `tr_tk0` に入らない |
| mod.rs:5348〜5361 → premarg | 前処理の限界の効率で段を打ち切る | PRBPAR (揺れないが 1T と違う) |
| mod.rs:5373 | FACTOR の効率 | 前処理の窓・PRBPAR (FACTOR の既定は未確認) |

既定・区間を確かめきれていない時計: solver.rs:30409・29489 (`det1t('k')`)、30258・30302・30324 (GAB)、11105 (QREPRUNE)、35093 (early_heurs)、heuristics.rs:1389。

## (b) 印字・統計だけ

solver.rs:23443・23808・25446 (TREEDEPTH_DIAG)・24642・24776 (DYNCOUNT)・35107、mod.rs:4749・5007・5177・5810・13216、prelcg.rs:1646・3253、lcg.rs:2825・3659・4145。

## (c) またがない・1T だけ・試作の切: 約 130 か所

作業のスレッドの中で測る差、ノードの LP・ノードの分離・統計 (木では表の行の集約は通らず、強分枝より前で終わる)、`rr2_det`・`det1t_*`・`heur_adapt` の 1T だけの所、
LCG・局所探索の中の区間など。
