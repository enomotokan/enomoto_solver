# 経路のカット (path aggregation) の強さの差の原因 (PATHCUT、途中の記録)

HEAD5 の依頼。kakapo (neos-5107597-kakapo) の根の下界の差が、HiGHS の path separator とのどの違いから来るかを分ける。
**途中の記録。確かめ一式 (最適解を切らないこと・fuzz・check_default・決定性・cargo test) と木の比べはまだ。**

## 今の結論

- カットの式の作り方は HiGHS と同等。同じ集約行・同じ LP 点で HiGHS の変数下限を渡すと HiGHS のカットを全部作れる (渡さないと 894 本中 303 本・924 本中 278 本を作れない)。差は入力にある。
- 差 1: 相手の行の選び方。当方は `PATHH_SLACK=1` (既定) で LP にすき間のある行も一様に引く。kakapo の根の下界の平均は、
  既定 123 (8 種)、`PATHH_SLACK=0` 218 (8 種)、`PATHTIGHT=1` 242 (7 種)、`PATHTIGHT=1`+`PATHMIX=1` 284 (7 種)、HiGHS のパスだけ 684 (5 種)。種ごとの揺れは大きい。
- 差 2: 変数上下限の元。ただし kakapo の根で `VB_ROWIMPL`・`VB_IMPL` を掛け合わせても、種 1〜3 では得が見えない (gapnow_20261223 の担当と重なるので広げない)。
- path mixing は主因ではない (HiGHS で切っても 784 → 730)。
- ほかの問題 (種 1 の 1 回だけ) では締まった行の優先は概ね中立。`PATHH_SLACK=0` は dws008-01 で 10372 → 6714 に下がる。

## 測り方の注意

- 最初の根のカットのループだけ、1 スレッド。ほかの走り・ビルドと並行なので、秒と time_cap で止まった行は目安。
- `res/m2.jsonl` の 27 問は、選んだ 18 問 (`problems.json`) の結果を見た後に足した組で、コミットの時点で走行中。
- 当方の 5 ラウンドの比べは全部の族で回したもの。「パスだけ」の比べはまだ。

## 置いてあるもの

`root.py`・`hroot.py`・`habl.sh` (根の比べ)、`run_tree.py` (木の比べ、未使用)、`pick.py`・`scan.py` (問題の選び)、`tab_root.py` (表)、
`highs_path.patch` (HiGHS 1.16.1 の印)、`proto_wip.patch` (試作の src の差分、確かめの前なので src には入れていない)、`res/` (結果。k = kakapo、m = ほか、h = HiGHS)。
