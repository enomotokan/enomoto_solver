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

## 2 段の形 (`PATHTIGHT=2`) と「パスだけ」の比べ

- `PATHTIGHT=2`: 分離 1 回ごとに、まず締まった行だけで回し、カットが 1 本も出ないときだけすき間のある行も使う。kakapo は種 1〜8 とも `PATHH_SLACK=0` と同じ値 (平均 218)。
  `PATHMIX=1` と一緒で平均 233。`PATHTIGHT=1` の 242・284 (種 1〜7) との差は、種の揺れの中で決められない。
- 当方も「パスだけ」(種 1): kakapo は既定で 0 のまま、締まった行だけだと 328 (HiGHS は 687)。5 ラウンド目では 0 / 144 / HiGHS 315。
  ほかの 18 問では、下界が動く問題の多くで当方が HiGHS と同じか上で、既定の弱さがはっきり出たのは kakapo と swath3 (338.7 / 344.2 / HiGHS 343.1) と nidda。
  逆に neos-911970 は既定 46.5、締まった行だけ 23.3 (HiGHS も 23.3)。すき間のある行は、効く問題では効いている。
- 9 問 × 種 1〜3 (`res/m3.jsonl`、全部の族): istanbul は 3 種とも既定より上 (`PATHTIGHT=1` 68.7〜69.3、`2` 68.4、既定 66.3〜67.8)。neos-1456979 は 3 種中 2 種で上。
  lotsize は 3 種とも下 (`1`・`2`)、milo・dws008-01・supportcase26 は種で向きが変わる。

## 測り方の注意

- 最初の根のカットのループだけ、1 スレッド。ほかの走り・ビルドと並行なので、秒と time_cap で止まった行は目安。
- `res/m2.jsonl` の 27 問は、選んだ 18 問 (`problems.json`) の結果を見た後に足した組。
- m1 は当方を全部の族で回したもの、po は当方も「パスだけ」(診断 `SEP_ONLY`、生成の後で捨てる) で回したもの。

## 置いてあるもの

`root.py`・`hroot.py`・`habl.sh` (根の比べ)、`run_tree.py` (木の比べ、未使用)、`pick.py`・`scan.py` (問題の選び)、`tab_root.py` (表)、
`highs_path.patch` (HiGHS 1.16.1 の印)、試作は src に入れた (`PATHTIGHT`・`PATHMIX`・診断 `SEP_ONLY`、どれも既定は切。fuzz はこれから)、`res/` (結果。k = kakapo、m = ほか、h = HiGHS)。
