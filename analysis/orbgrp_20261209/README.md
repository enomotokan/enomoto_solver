# ORBGRP: 群の構造から orbitope を見つける試作 (2026-12-09、既定は切)

HEAD5 の依頼 (利用者の承認済み)。`find_orbitopes` は「各生成元が 0-1 の 2-巡回だけで、行ごとにちょうど 2 列を入れ替える」形しか受け付けないので、
SYMKEEP=cx の下では noswot の orbitope が 1 → 0 に減り、4 回中 3 回遅くなった (analysis/symkeep_20261209 5 節)。
生成元の形ではなく、生成元が生む群の構造 (列の軌道と Schreier–Sims) から orbitope を見つける試作を、新しい旗 `ENOMOTO_MIP_ORBGRP` (既定は切) で入れた。
SCIP の orbitope の検出 (群の構造から見る方) は読むだけで参考にした。

## 1. 中身 (src/mip/symmetry.rs `find_orbitopes_grp`、src/mip/mod.rs)

- `find_orbitopes` の後に呼ぶ。`find_orbitopes` が使った生成元 (`used`) を含む成分は飛ばす。**既定の道筋 (ORBGRP を付けないとき) は変わらない。**
- 全生成元の union-find で成分を作り、2 値の列の軌道を「行」、2 値でない整数列の軌道を「整数の行」とする。
- 行の大きさ s がそろう成分で、行 0 から BFS で行どうしの等変な対応 φ を作り、列の番号 0..s-1 の上の置換群を Schreier–Sims (`ColGroup`、基点 0..s-1)
  で求める。群が S_s (基本軌道の大きさが s-i) のときだけ受け付ける。
- 隣の互換 (c, c+1) を横断の積で実際の置換に直し、それがすべての行の上で列 c と c+1 の入れ替えとして働くことを確かめて `swaps` にする
  (以後の orbitope の扱い (`Orbitope`、`transposition`) は今のものと同じ)。
- 却下する場合:
  - s < 2。
  - s = 2 で `ENOMOTO_MIP_NO_ORBITOPE_TWO_COL=0` でないとき (0.1.7 から既定で止めている 2 列の形。最初の版はこれを拾って mas74・mas76・nu25-pr12・sp150x300d に 2 列の orbitope を作ったので外した)。
  - s > `ENOMOTO_T_MIP_ORBGRP_MAXS` (256)。
  - s·s·n > `ENOMOTO_T_MIP_ORBGRP_MEM` (1e7)。
  - Schreier–Sims の手間が `ENOMOTO_T_MIP_ORBGRP_WORK` (5e7) を超えるとき。
  - S_s でないとき。
  - 互換が列の入れ替えとして働かないとき。
- `ENOMOTO_MIP_ORBGRP=m` (値に m を含む): 軌道の大きさがそろわない成分では、3 以上で列数の合計がいちばん多い大きさの行だけで部分の行列を作り、
  残りの列は「行の外」とする。
  - 互換が行の外の整数列を動かすと、それへの分枝で orbitope の動的な固定が閉じない (rout の注意と同じ) ので、列の上で恒等に働く元
    (Schreier 生成元のうち列の上で恒等にふるい落ちたもの、`kernel`、高々 32 本) を後ろから掛けて、行の外を動かさない元を幅優先 (高々 4096 状態) で探す (`fix_outside`)。
    見つからなければ却下する。
- 単体テスト `orbgrp_finds_orbitope_from_cycle_generators`: 2×4 の機械の問題。4-巡回と 3-巡回の生成元からは `find_orbitopes` は何も見つけず、
  ORBGRP は [[0,1,2,3],[4,5,6,7]] を見つける。各入れ替えは `verify_generators` を通り、canonicalize も働く。C4 だけなら却下、使用済みの生成元を含む成分は飛ばす。

## 2. noswot (SYMKEEP=cx で orbitope が戻るか)

SYMKEEP=cx + ORBGRP=m で **19 行 × 4 列の orbitope が 3 本の生成元から戻る** (行の大きさは {2, 4}。4 の方で部分の行列を作り、入れ替えが動かす行の外の整数列 2 本を `fix_outside` で消す)。
ORBGRP=1 (m なし) では行の大きさがそろわないので戻らない。60 秒・1T:

| 腕 | 種 1 | 種 2 | 種 3 |
|---|---|---|---|
| 既定 (def) | 6.72 秒 (275 ノード) | 12.85 (17603) | 11.05 (7167) |
| SYMKEEP=cx | 33.5 (49892) | 時間切れ (下界 -43) | 時間切れ (下界 -43) |
| cx + ORBGRP=m | 6.74 (217) | 12.34 (17603) | 11.29 (7043) |
| ORBGRP=m | 7.05 (215) | 11.77 (17603) | 10.55 (7187) |

cx で遅くなった分は ORBGRP=m で既定と同じところまで戻る。種 1 の繰り返し (noswot_rep.jsonl): 既定 5.3〜6.8 秒、cx+m 5.4〜6.1 秒で、
cx+m の 6 回中 1 回が時間切れ (7365 ノード、目的値 -41・下界 -43。誤答ではない)。既定もノード数が 217〜275 と揺れるので、同じ種でも決定的ではない揺れと見ている。

## 3. P58 ∪ 対称な 32 問 (probs.txt の 64 問、20 秒・1T・種 1、粗い)

| 腕 | ORBGRP で新しく見つけた orbitope | 備考 |
|---|---|---|
| grp (ORBGRP=1、2 列を外す前の版) | 2 列の形だけ (mas74・mas76・nu25-pr12・physiciansched6-2・sp150x300d) | 2 列は既定で止めている形なので外した |
| grpm (ORBGRP=m) | 0 | |
| cxg (cx + ORBGRP=1、32 問) | 0 | |
| cxgm (cx + ORBGRP=m、32 問) | noswot の 19×4 だけ | |

- 時間 (幾何平均、1 秒で下を切る): cx 10.82 秒 / cxg 10.77 (32 問)、cx 9.91 / cxgm 9.28 (crash の 4 問を除く 28 問)。
  - 差の大きいもの: noswot (cx 20.0 時間切れ → cxgm 5.5)、graph20-20-1rand (cx 7.8 → cxg 9.8、ORBGRP は何も見つけていないので揺れ)。
  - 検出にかかる時間は最大 0.22 秒 (ns1116954)。
- 却下の内訳 (grpm、64 問):
  - 2 列・s > 256・記憶の上限: 28 回 (7 問)。
  - S_s でない: 15 回。
  - Schreier–Sims の手間の上限: 3 回 (3 問。cvs16r128-89 など)。
  - 入れ替えが行の外の整数列を動かす: 6 問 (4 節)。
- 今の 64 問では、既定の道筋 (cx なし) で ORBGRP が新しく拾う orbitope はない。効くのは SYMKEEP=cx で `find_orbitopes` が取りこぼした noswot だけ。

## 4. 見つけた不具合 (直した)

20 秒の走査で grpm の 6 問・cxgm の 4 問が crash した。
- 対象: assign1-5-8・chromaticindex512-7・chromaticindex1024-7・ns1116954・ns1208400・qiu。
- 原因: `ENOMOTO_MIP_SYM_DEBUG` の却下の出力が、`fix_outside` が見つけられなかったときの空の置換を引いていた (範囲外の panic)。
  - デバッグの出力を付けないときは `f.is_empty()` で先に却下するので起きない。**解く道筋・答えには関係しない。**
- 直した (462189b18)。直した版 (e7590e869) で 10 回とも解き直して crash なし。どれも「入れ替えが行の外の整数列を動かす」で却下 (scan_grpm20_fix.jsonl・scan_cxgm20_fix.jsonl)。

## 5. 確かめ

- fuzz: ORBGRP=m と SYMKEEP=cx + ORBGRP=m のそれぞれで、1T・4T の一式 (fuzz_{m,cxm}_t{1,4}.out) と symrestart (300 問、1T・4T、fuzz_symrestart_{m,cxm}.out)。**誤答 0**。
  - 内容は fuzz_sym・symmetric・mcf ほか、fuzz_default_og.sh・fuzz_all.sh。
- check_default: 既定 (check_default.out)・ORBGRP=m (check_default_grpm.out) とも 6 問一致。
- cargo test: 495 件通過。

## 6. 提案 (既定の変更は保留中なので、提案だけ)

- ORBGRP は既定で切のまま置く。単独 (cx なし) では 64 問で新しい orbitope がなく、既定にしても得がない。
- SYMKEEP=cx を既定にする話が進むなら、ORBGRP=m を対にして入れるのがよい (noswot の後退を消す)。そのときは cx+m で P58 の 600 秒の比べ直しが要る。
