# rootrins: 根の被約費用のサブ MIP は、なぜ HiGHS では解を出し、当方では出さないか (2026-12-29、HEAD5 の依頼)

**途中の記録。まだ何も測っていない** (下の 2 つはコードと既存のログを読んだもの)。

## 0. もう分かっていること (繰り返さない)

- `rootsubmip_20261227`: doon・cmflsp50・irish で部分問題を入れ替え済み。主な差は固定の選び方でなく、サブ MIP の中の入れ子の深さと枠。
- 直しの試作 `NESTHS=nrpek` は `nestperm_20261228` で「効くのは doon だけ」と判定され、既定オフで閉じた。
- `submipdiff_20261224`・`subrootcmp_20261221`: 差はサブ MIP を解く力。ノード上限・打ち切りの規則・固定率を 1 つ変えても縮まない。
- `LMBOOST_ASYNC` (LMBOOST の間に主を待たせない): `treeclose_20261114.md` 9.73 節で中立として閉じた。

## 1. 残っていた隙間 (推測。これから測る)

1. サブ MIP の中の暫定解なしの RENS と `NESTHS` の `n`・`c`・`p` は、打ち切り値が無限大のときだけ動く (コードで確認)。
   外側に Local-MIP の粗い解 (doon で 3220 など) が先に入ると、入れ子が全部切れるはず。
2. 始まりの遅さ (`../balcut_20261229/doon/o_base_s1.log.gz`、1 走): カットは 14.1 秒で終わり、LMBOOST が 54.5 秒まで主を約 40 秒待たせる。

## 2. 台本

- `dump.py`: 根の終わりまで解き、深さ 1 のサブ MIP を書き出す。`cross.py`: それを双方で解く。`hdrv.cpp`: HiGHS の側の入口
  (`../submipdiff_20261224/highs_subdiag/as_submip.patch` と `../rootsubmip_20261227/subdiag.patch` を当てた 1.16.1)。
