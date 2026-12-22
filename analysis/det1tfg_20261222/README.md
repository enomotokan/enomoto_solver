# 1T の判断を壁時計でなく手間で数える試作 `ENOMOTO_MIP_DET1T` の `F`・`G` (2026-12-22、HJZ2、HEAD5 の依頼)

経緯は analysis/v031cmp_20261221/neos6_sp98ir.md の 4〜6 節。sp98ir 1T は、同じ種・同じ版でも、ログの有無や台の負荷で道筋が分かれた
(9171 / 19946 ノード)。最初に分かれた所は、根のカットのループの止め方 CUTFLAT `f` の壁時計の秒だった。

## 1. 試作 (どちらも既定は切。`ENOMOTO_MIP_DET1T=onilkWPF`・`=onilkWPFG` で入れる。1 スレッドのときだけ効く)

- `F` (`det1t_cutflat`、5445e41e1): CUTFLAT の速さの秒 (ラウンドの秒・ループの秒・根の LP の秒) を、このスレッドの手間の秒
  (`ticks::total()` × 1e-9、根の LP は `root_lp_ticks`) で数える。区間の時計の部品 `LapClock` (solver.rs) を共有用に足した。
- `G` (`det1t_guard`): 木の中の再スタートのガード KR (`tree_restart_guard_ok`、既定の TREEEFF `r` の `KR`) の木の秒を
  (今の手間 − 木に入った時点の手間 `tr_tk0`) × 1e-9、根のやり直しの見込みを (`tr_tk0` − この求解の始めの手間 `ticks0`) × 1e-9 で数える。
  `l` の残りの秒は `det1t_left`。判定の式は変えていない。`TRSTAT` の行の `root` も同じ手間の秒を出す。
  neos6_sp98ir.md の 5 節の一覧の 1 位 (GU3W に知らせ済み)。
- 換算の決め打ちの値は足していない (どの比べも同じ単位の秒どうし)。

## 2. 確かめ

- sp98ir 1T・種 1・600 秒 (analysis/v031cmp_20261221/ns/detF/): `F` で 4 本 (ログ・負荷の有無)、`F`+`G` で 3 本 (ログなし、ログあり、
  ログあり+負荷) が、全部 8589 ノードでそろった。`G` の木の秒・残りの見込みは負荷の有無で同じ値 (26.99 秒・324.65 秒) だった。
- check_default (`check_default_FG.out`、`DET1T=onilkWPFG`): 6 問とも基準と一致。
- fuzz 1T (`fuzz_FG_t1.out`、analysis/orbgrp_20261209/fuzz_default_og.sh 1 に `DET1T=onilkWPFG`): 15 本すべて bad 0。
  REFBAD は既知の HiGHS の誤りの 1 件。

## 3. P58 1T (`run_p58.py`、これから)

- 腕: def・F・FG と、FG が解けた問題だけ FG_log (FG にログを付けたもの。ログの有無でノード数がそろうかを見る)。600 秒。
- 種 1 は HJZ2 の台。種 2 は、HwBw と FMc3 が半分ずつ回す (HEAD5 の手配)。同じ (問題, 種) の腕は同じ台で続けて回す。
