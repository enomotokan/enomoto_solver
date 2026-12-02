# FJ・Local-MIP・FP の中身の強化 (試作 `ENOMOTO_MIP_LSBOOST`、既定オフ、2026-12-02)

根拠: cuOpt の調べ (analysis/cuopt_20261202/README.md の 3 節の案 3〜6) と、CP-SAT の部品の寄与 (analysis/cpsatab_20261202/README.md の 1 節:
最初の解はほとんど FJ (`fj_restart*`) が前処理の直後に出す)。いつ・どれだけ回すかの配分 (HYBRID・heur_role) は GU3W の受け持ちで、ここでは触らない。

## 1. 試作 (値の文字で部品を選ぶ。`1` = `rbdqfj`、`e` は定数を持ち込むので含めない)
新しい閾値は置かない。どれもスレッドごとの乱数・手数・手間だけで決まり、スレッドの数に依らない。

| 文字 | 場所 | 中身 | 出どころ |
|---|---|---|---|
| `r` | Local-MIP の再出発 (`localmip.rs`) | 再出発の奇数回目は、重みを残したまま、この回の違反の最良点 (チェックポイント) へ戻す。偶数回目は今の全部やり直し (暫定解から、重みを 1 に)。チェックポイントは手の記録 (列, 前の値) を逆に戻して作る (点を写さない) | cuOpt の escape (案 3) |
| `b` | Local-MIP の手の比べ | (スコア, breakthrough) が同じ手の間で、robust bonus (行の余裕が許容誤差を超えて満たされる状態に入れば +w、出れば −w の和) の大きい方を採る | cuOpt の robust bonus (案 4) |
| `d` | Local-MIP の重みの更新 | 違反行の重みを 1 上げるとき、その行の列を乱数で 1 つ選び、その列でつながる満たされた行のうち重み最大 (> 1) の 1 本から 1 引く | DDFW の寄付 (案 5) |
| `q` | Local-MIP の全部やり直し | 暫定解から始めるときも、暫定解がないときと同じく整数列を 1 割 (今のやり直しの割合) 乱数で崩す | CP-SAT の fj_restart の perturb |
| `f` | Feasibility Pump (`heuristics.rs`) | 循環で終わらず、その丸めの点から FJ2・Local-MIP を回し (第 3 段と同じ秒の上限、Local-MIP のやり直しの判断まで)、解がなければ整数列を 1 割崩してポンプを続ける (回数・反復の予算は今のまま) | cuOpt の FP (案 6) |
| `j` | FJ2 (`fj.rs`) | 最後の改善からの手間の上限 (非零 × 256) で止めず、全体の手間の上限 (非零 × 1024) までは、最良の解 (なければ最初の点) の整数列を 1 割崩した点から重みを 1 に戻して再出発する | CP-SAT の fj_restart |
| `e` | FJ2 の重み | 重みを上げるたびに増分を 1/0.95 倍にする (古い違反ほど軽くなる)。0.95 は CP-SAT の `feasibility_jump_decay` の既定 (持ち込む定数) | CP-SAT の fj の decay |

## 2. CP-SAT の FJ との違い (依頼の 5)
CP-SAT (ortools の `feasibility_jump.cc`・`constraint_violation.cc`。作業者は `fj_*` (FJ) と `ls_*` (違反の局所探索) で、名前の `restart`・`decay`・`compound`・`perturb` は下の選択肢の組み合わせ。ソースは手元になく、ortools の公開の実装の記憶による):

| CP-SAT | 当方 | 扱い |
|---|---|---|
| 再出発 (`restart`): 手間の区切りで、最初の点 (や乱数の点) から重みを戻してやり直す。FJ の作業者は何度も回る | FJ2 は HiGHS の写しで、改善が止まれば終わり (再出発なし)。Local-MIP は 30 万手ごとにやり直す | FJ2 に `j` を足した |
| 摂動 (`perturb`): やり直しの点を、最良の解から一部の変数を乱数で動かした点にする | Local-MIP は暫定解がないときだけ出発点を 1 割崩す | `q` (Local-MIP)・`j` (FJ2) で暫定解からも崩す |
| 減衰 (`decay`、既定 0.95): 重みの増分を毎回 1/decay 倍にする (新しい違反ほど重い) | FJ2 は増分 1 のまま (HiGHS と同じ) | `e` を足した (0.95 は CP-SAT の定数) |
| 複合の手 (`compound`、主に `ls_*`): 悪くなる手も積んで、行を 1 本ずつ満たす手の列を探し、だめなら戻す (深さと戻りの数に上限) | Local-MIP は既定で連鎖の手 (`chain_move`)、FJ2 は試作 `ENOMOTO_MIP_FJ_CHAIN` | 既にある (足さない) |
| 跳び先 (`jump`): 1 変数を動かしたときの重み付きの違反の和を最小にする値 | FJ2 は同じ (FJ の本来の形)。Local-MIP は tight move | 同じ |
| 線形化の段 (`linearization_level`) と、LP の解・ヒントからの出発 | FJ2 の出発点は下限、`lpbox` などで LP の点からも回す | 同等 |
| 作業者の数と組み合わせ: ワーカーの数に応じて上の選択肢を組み合わせた FJ を並べる | `fj_lmip_mix` で FJ2・Local-MIP を種を変えて並べる | 配分は GU3W の受け持ち |

## 3. 前後比べ
問題: CP-SAT で FJ が最初の解を早く出した comp07-2idx・comp21-2idx・mzzv11・bnatt400・ex9・ex10・neos-3555904-turama・chromaticindex1024-7 と、
heurcont の 8 問 (supportcase12・map16715-04・neos-848589・neos-5114902-kasavu・neos-5049753-cuanza・net12・rmatr200-p5・buildingenergy)。
{1T, 4T} × 種 1 × 腕 9 (既定、文字 1 つずつ 7、`all` = `1`)、60 秒、288 回、4 分担 (同じ問題は同じ分担)。全分担 bede3aa67 でビルド。
`run.py` → `res_s*.jsonl`、`summ.py` → `summ.txt`。
