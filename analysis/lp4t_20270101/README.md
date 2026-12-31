# LP の 4 スレッド: 当方の自動 対 HiGHS 1.16.1 (計測だけ、src は変えない)

## 手順 (測る前に書いた。2026-12-31 UTC)

- 版: 97e039e70c の src をそのままビルドした wheel。`Model.solve(threads=4)` の既定 (自動 = 二段解法 1 スレッドと、内点法 + クロスオーバー 3 スレッドの同時実行)。
- 相手: highspy 1.16.1、`threads=4`、ほかは既定 (solver=choose)。
- 台: 4 コア・16 GB。1 本ずつ直列、同じ問題の腕を続けて、問題ごとに順を入れ替える。`OPENBLAS_NUM_THREADS=1`。各 1 回。秒は求解の呼び出しだけ (読み込みを除く)。
- 問題
  - A: 1T の交互 (`ENOMOTO_LP_ALT1T`) を測ったときと同じ 236 問 (`probs236.txt`、MIPLIB 2017 の LP 緩和)。240 問のうち neos-3402454-bohle・s250r10・square47・supportcase19 は、その時も入っていない。
  - B: Mittelmann の LP。取れる 44 問から、非零 2,500 万以上の 4 問 (Dual2_5000・thk_48・L2CTA3D・dlr2、この台の記憶域に入らない見込み) と、A と重なる 8 問を除いた 32 問 (`probs_mitt.txt`)。
    表にある rail02 は A に入っている。shs1023・stp3d・stat96v2・degme は配られていない。
- 並び: 元の並びと、行・列の並べ替え 1 つ (`permute_mps.py` の種 1)。整数の印を外す書き直しと並べ替えは、測る前に済ませる (`prep.py`)。
- 上限: A は 300 秒、B と、A と重なる 8 問は 600 秒 (A の表では 300 秒で切って数える)。
- 参照の値: 前の記録 (1T の 240 問、Mittelmann の 4T) の値 (`ref.json`、裏付けの種類つき)。相対 1e-6。食い違い・終わらない・落ちたものは `ALARM.txt` に出て、見つけたら計測より先に HEAD5 へ知らせる。
- 解けた = 上限の中で、最適・実行不能・非有界のどれかを、参照と食い違わずに返した。解けなければ上限の秒で数える。
- 出す数: 秒の比 (当方 ÷ HiGHS) の (秒+1)・(秒+10) の幾何平均、95% の幅 (問題の取り直し 2000 回。並べ替えは同じ問題として一緒に取る)、解けた数、1T の記録との並び、2 倍以上の負け・勝ち。
  2 倍は (秒+1) の比で、2 つの並びのどちらかで超えたもの。
- 負けの段: 当方の節目の時刻 (`last_solve_events`) から、前処理 / 内点法 / 仕上げ (押し出しと後の単体) / 二段解法 (単体) に分ける。両側とも走るので、勝った側の道筋で最も長い段を主因とし、
  「負けた側に任せた方が速かった」は、それぞれを単独で測った秒がないと言えないので、そう書く。
- HiGHS の内点法: 元の並びで、当方か HiGHS の既定が 30 秒以上かかった問題だけ、`solver=ipx` と `solver=hipo` (highspy-extras 1.16.1) を同じ台で測る。
  いつも速い方を選べた HiGHS (choose・ipx・hipo の最小) との比も書く。この選び方では HiGHS の既定が遅い問題が多く入るので、全体の比には使わない。

## 流し方

```
python3 prep.py miplib <.miplib_cache> <LP> <並べ替え> 3 ; python3 prep.py mitt <取得物> <LP> <並べ替え> 1
python3 run.py res.jsonl <版> <LP> o our,hi probs_a.txt probs_mitt.txt      # 元の並び
python3 run.py res.jsonl <版> <並べ替え> q1 our,hi probs_a.txt probs_mitt.txt # 並べ替え
```
