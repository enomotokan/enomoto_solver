# 4 スレッドの `not_solved`: LCG の役で待つスレッドが、ノードを残したまま木の探索の終わりの印を立てる

親 HEAD5 の依頼。「not_solved (ソルバーが諦めた)」で終わる件の原因を、コードとログで突き止める。

- 例: 30n20b8 4T (ticksdl_20261208 の P58、53.6 秒、目的 302、下界 202)、EwwjY の PRELCG AGI の fuzz_objint 4T 種 5194 (800 回に 1 回)。
  過去の ab72-40-100・neos17・binkar10_1 の同じ形。
- ビルド: 取り込み abc6ea344 (作業木 /home/user/es_ns、`PYTHONPATH` で選ぶ) + この記録の変更。

## 1. まとめ

- 原因: 共有の待ち行列からノードを取る所 (`Solver::pool_acquire`) で、LCG の役で待っているスレッド (LCGTHREAD の `e` の入れ替わりのスレッド) が、
  共有の待ち行列にノードが残っているのに「探索の終わり」の印を立てる。
- 主は木の終わりの確かめ (既存の守り) で「打ち切り値より下のノードが残った」として最適と言わず、`not_solved` で返す。答えは正しいまま (誤答ではない)。
- 直し `ENOMOTO_MIP_PARKWAIT` (既定。`0`・`off` で前の形): 待っているスレッドがその役でノードを取らないときは、共有の待ち行列が空のときだけ終わりの印を立てる。
- 種 5194 の 4T: 前の形 2000 回に 6 回・1500 回に 2 回 → 直した形 2000 回に 0 回。
- 診断 `ENOMOTO_MIP_END_DIAG` (既定は切) で、この形になった回を 1 行出す。

## 2. 木の終わりの「既存の守り」 (src/mip/solver.rs)

木を分け合う 4T の求解で、主が `not_solved` を返す所 (木の探索を終えた後):

| 守り | 条件 | 返す下界 | ログの行 |
|---|---|---|---|
| 残ったノード | 従を止めた後、止めた従が返したノード・共有の待ち行列に残ったノードの下界 `wlb` が打ち切り値より小さい | `wlb` と暫定解の小さい方 | `nodes with lower bound … below the prune limit … remained when the tree search threads were stopped` |
| 共有の最良値 | 共有の最良値が主の暫定解より良い (解が主に届いていない) | `wlb` と打ち切り値の小さい方 | `the shared best value … is better than the main thread's incumbent …` |
| 未解決 | 葉の LP の結論なし・従の異常終了 (notsolved_20261122) | 暫定解の値 | `a leaf with all integer columns fixed has no LP result`・`ended abnormally` |
| 最後の守り | 返す解より共有の最良値が良い | 共有の最良値 | `… better than the returned solution … at the end` |

木の探索の終わりは、共有の待ち行列の `done` の印で決まる。主も従も、自分の待ち行列が空になると `pool_acquire` で共有の待ち行列から取り、
取れなければ「待っている」側に回る (`busy` を 1 減らす)。`busy` が 0 (全員が待っている) で共有の待ち行列が空なら、探索は終わり。

## 3. 原因 (コード)

`pool_acquire` (solver.rs、2026-12-06 の LCGTHREAD の既定化の後):

```rust
let parked = pool.lcgt_swing.get().is_some_and(|(sh, t)| *t == self.pool_tid && sh.role_lcg() && !sh.closed...);
let got = if parked { None } else { g.nodes.pop_best() };
...                       // got が None: 待っている側に回る (busy -= 1)
if g.busy == 0 {          // 共有の待ち行列が空かは見ない
    g.done = true;
```

- 入れ替わりのスレッド (番号の最後) は、役が LCG になると手元のノードを全部共有の待ち行列に出し (`pool_donate_n`)、ノードを取らずに待つ (`parked`)。
- `parked` でないスレッドで `got` が `None` なら共有の待ち行列は空なので、`busy == 0` だけで終わりと決めてよい。
  `parked` のスレッドでは、共有の待ち行列にノードがあっても `got` は `None` になる。
- ほかのスレッドがみな待っていて (`busy` はこのスレッドの 1 だけ)、このスレッドが手元のノードを出してから待つと、`busy` が 0 になり、
  出したばかりのノードを残して終わりの印を立てる。主は終わりと見て従を止め、残ったノードの下界が打ち切り値より下なので最適と言わない。
- ほかの終わりの印を立てる所 (ヒューリスティクスの役・下界の役に就くとき、スレッドの終わり) は `busy == 0 && nodes.is_empty()` を見ている。
  ここだけ空の確かめがなかった。

## 4. 再現とログ (`rep_objint.py`・`res_objint.jsonl`、logs/ はコミットしない)

fuzz_objint の種 5194 (整数列の小さな MIP、1 回 1 秒ほど) を、本当の 4T で何回も解いた。

| ビルド・設定 | 回数 | not_solved | 「parked thread」の行 (END_DIAG) |
|---|---|---|---|
| abc6ea344 (既定) | 2000 | 6 (223・831・1061・1175・1378・1408 回目) | (診断なし) |
| 診断を足したビルド、PARKWAIT なし | 1500 | 2 | not_solved の 2 回とも、ほかに最適の 2 回 |
| 診断を足したビルド、`ENOMOTO_MIP_PARKWAIT=1` | 2000 | **0** | 8 回 (待って、8 回とも最適) |

- not_solved の 8 回は、どれも同じ守り (「残ったノード」) で、目的値は HiGHS と同じ 201.71。
- どれも再スタートの後の 2 回目の求解で、木の探索の始め (0.01 秒) に起きた。再スタートの直後は LCG のスレッドがすぐ役を取り、ほかのスレッドがまだノードを持っていない。
- 診断の行の下界と、守りの行の下界は同じ値 (例: `parked thread 3 saw no busy thread with 2 nodes left in the shared queue (min bound 2.0023112756e2)` と
  `nodes with lower bound 2.0023112756e2 below the prune limit 2.0170999980e2 remained …`)。
- 「parked thread」の行が出ても最適で終わる回は、残ったノードの下界がどれも打ち切り値以上だった回 (守りは働かない)。

## 5. 30n20b8・binkar10_1 (`scan.py`、res_scan_*.jsonl)

- 30n20b8 4T: 120 秒で種 1〜10、60 秒で種 11〜30。not_solved 0 (最適 22、時間切れ 8)、「parked thread」の行も 0。
- binkar10_1 4T: 120 秒で種 1〜10。すべて最適 (6〜8 秒)。
- 30n20b8 は 4T で再スタートを 1 回して、LCG のスレッドが 2 度始まる (種 5194 と同じ形)。根の下界は 202 で、P58 の not_solved の下界 202 と同じ。
  「残ったノード」の守りが根に近いノードの下界を返した形と合う。ただしログのある回で再現していないので、同じ原因とは確かめられていない。
- ab72-40-100 は別の原因 (再スタートの後の根の LP の誤り、analysis/ab72_20261121)。neos17 の過去の回は葉の LP の結論なし (notsolved_20261122・wrong_widden_20261117 の 10 節)。

## 6. 直し (src/mip/solver.rs)

- `pool_acquire` で、`parked` のスレッドが `busy == 0` を見たとき、共有の待ち行列にノードがあれば終わりの印を立てずに待つ (`parkwait_on`)。
- 残ったノードは主か、役に就いていない従が取る。主 (番号 0) は役に就かない (`heur_role_mine` は従だけ) ので、待ち続けて止まることはない。
- 新しい閾値はない。`parked` でないスレッドの動き・1T の動きは変わらない。

## 7. 確かめ

- check_default (1T、6 問): 全部一致 (1T には共有の待ち行列がない)。
- 種 5194 の 4T 2000 回: not_solved 0 (4 節)。
- fuzz 15 本 (本当の 1T・4T、`fuzz_t1.out`・`fuzz_t4.out`): どれも rc=0・bad 0 (fuzz_slack は mismatches 0)。
- cargo test (取り込み 24d5e574c の後に直しを当てた本体): 475 通過・0 失敗。
- P58 (1T・4T、種 1、60 秒、同じビルドで `ENOMOTO_MIP_PARKWAIT=0` と既定、`pcmp.py`・`res_p.jsonl`):

| | PARKWAIT=0 | 既定 |
|---|---|---|
| 1T 解けた | 40 (sgm 5.20 秒) | 40 (sgm 5.37 秒) |
| 4T 解けた | 47 (sgm 4.83 秒、47 問) | 48 (sgm 4.85 秒、同じ 47 問) |
| 時間の超過の最大 | 1T +0.06・4T +0.12 | 1T +0.06・4T +0.09 |

  - 4T の違いは 30n20b8 だけ (時間切れ 60.1 秒 → 最適 52.1 秒)。not_solved は両方 0。
  - 1T は共有の待ち行列を使わないので道は同じ (check_default 一致)。sgm の差は時間の揺れ
    (neos-960392・markshare_4_0・binkar10_1 はノード数が同じで時間だけ違う。misc07 はノード数も 35609 → 46625 と違い、時間で決まる所の揺れ)。
  - 中立と見る。
- 計測は abc6ea344 の上で行った。その後の取り込み (RCROW の計測、src の 9 ファイル) とは cargo test で合わせて確かめた。

## 8. ファイル

- `rep_objint.py`: fuzz_objint の 1 問を何回も解き、状態と診断の行を数える (res_objint.jsonl)。
- `scan.py`: MIPLIB の問題を種を振って解く (res_scan_<札>.jsonl)。
- `pcmp.py`・`pcmp_sum.py`: P58 の比べ (res_p.jsonl)。
