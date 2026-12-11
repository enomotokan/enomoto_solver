# CLAUSELEN: LCG と木のあいだで渡す節の長さを、群ごとの成果と手間で自動で選ぶ (試作、既定は切)

HEAD5 の依頼 (利用者の承認)。LCGGIVE (analysis/lcggive_20261211) の続き。旗は `ENOMOTO_MIP_CLAUSELEN`、既定は切。
コードは [`src/mip/clauselen.rs`](../../src/mip/clauselen.rs) と、溜め ([`src/mip/conflict_pool.rs`](../../src/mip/conflict_pool.rs) の `grp`)・
木 ([`src/mip/solver.rs`](../../src/mip/solver.rs) の `cl_*`)・LCG のスレッド ([`src/mip/lcgthread.rs`](../../src/mip/lcgthread.rs) の `cl_in`・`cl_in_h`・`cl_grp`)。

## 1. 形

- 文字
  - `l` = LCG → 木 (LCG が学んで木へ渡す節を、木の溜めに入れる長さを選ぶ)。
  - `t` = 木 → LCG (木の 0 番のスレッドが学んだ節のうち、問題の境界と行だけの伝播で Global と確かめたものを、LCG の探索役へ送る長さを選ぶ。
    TREEGIVE の `g` (長さ 2 の組) の一般の長さ版)。
  - `h` = 出どころ「heur」(EwwjY・FK7C との共通の口 `give_heur_clauses`): 木の溜めへ入れる長さ (`heur->tree`) と、Global のものを LCG へ回す長さ
    (`heur->lcg`) を別々に選ぶ。
- 群 = (出どころ, 長さの区切り)。区切りは 2 の冪 (長さ 1 → 0、2 → 1、3〜4 → 2、5〜8 → 3、…、15 で頭打ち)。決め打ちの閾値は置かない。
  出どころは 自分で学んだ (物差し)・LCG・木・heur の 4 つ。
- 成果と手間は受け手の溜めで群ごとに数える ([入れた本数, 入れた文字, 伝播で調べられた回数, 矛盾・締めに使われた回数])。
  成果 = 使われた回数、手間 = 調べられた回数 + 入れた文字。成果は節を入れた群に帰属する (渡した時の上限の下で入った節の成果は、後で出てもその群のもの)。
- 選び方 (`Ctl::decide`): 受け手が自分で学んだ節の (成果 / 手間) を物差しにし、ガンマの事後分布からトンプソン抽出する。
  短い区切りから順に引き、物差しの抽出を下回った最初の区切りの手前までを渡す (接頭の規則)。差し出されたことのない区切りは飛ばす。長さ 1 はいつも渡す。
  - 初めの形 (物差しを上回る最大の区切りまで渡す) は、差し出しの少ない長い区切りが事前分布だけで半分ほど勝ち、成果の悪いと分かっている途中の区切りまで
    通した (noswot 4T: 区切り 4 で 2.5 万本入れて使われた 10 回)。そのため接頭の規則に替えた。
- 忘れ方: 前に半分にしてから見た手間が、覚えている手間の合計の半分に届いたら、覚えている成果と手間を全部半分にする (尺度によらない)。
- 決まった道筋: 乱数は木の種と選んだ回数だけから作る (splitmix64)。手間 (ticks) を混ぜた初めの形は、1T の bnatt500 で回ごとにノード数が変わった
  (69 と 77)。ticks の合計には 1T でも決まらない分がある。直した後は bnatt500 89/89、noswot 13929/13929 (`determinism.out`)。
- 出どころ「heur」の節の形 (HEAD5 の取り決め): 仮定の下で学んだ節は「仮定の否定 ∨ 節」の形で Global (`u` = +∞)、打ち切り値の下で学んだ節は
  Below(U)。木の溜めへはどちらも入れる (印の扱いは `give_heur_clauses` の knowscope)。LCG へ回すのは Global のものだけ。
  Below(U) は、U が木の今の刈りの上限以上でも、LCG の探索役がまだ古い (緩い) 打ち切り値で探しているあいだはそこで正しいと言えないので回さない (安全な側)。
  今の送り手 (LCGPRIMAL・RUINLM) の節はどれも Below なので、`heur->lcg` で回る節はまだ 0 (beasleyC3 の試しで確かめた)。
- 記録 (`ENOMOTO_MIP_LOG`): `MIP: CLAUSELEN <向き>: cap_now .. decisions .. caps [上限:回数] class(...) [区切り:渡した/落とした;受け手の 4 つの数|受け手自身の 3 つの数] hist [時刻:上限]`、
  `MIP: CLAUSELEN tree->lcg send: candidates .. global .. check ..s sent .. added_1T ..`、`MIP: CLAUSELEN heur: offered .. cut_tree .. fwd_ok .. sent_lcg .. added_1T ..`。
  `tree->lcg` の「渡した」は長さの関門を通った数で、その後の Global の確かめで落ちた分を含む (受け手の「入れた」が実際に入った数)。

## 2. 確かめ

- cargo test (clauselen の 3 本を含む) は通った。
- check_default (6 問): 既定 (`check_default.out`) と `lt` 2 回 (`check_default_lt1.out`・`_lt2.out`) がどれも基準と一致した (この 6 問では LCG がほとんど動かない)。
- fuzz 一式 (`fuzz.sh`、`lt`): 1T・4T とも 18/18 が rc=0、bad 0 (`fuzz_t1.out`・`fuzz_t4.out`)。refbad は highspy 1.16.1 の既知の誤り (こちらの解は元の問題に代入して違反なし)。
- `h` を足した後の fuzz (`lth` と `ENOMOTO_MIP_LCGPRIMAL=r`、heur の節が流れる形): `fuzz_h_t1.out`・`fuzz_h_t4.out` (下の 5 節)。
- 決まった道筋: 上の通り (`determinism.out`)。

## 3. 計測 (腕 def / lt、OPENBLAS_NUM_THREADS=1、`run.py`、集計は `summ.py`)

### P58 (60 秒、種 1–3) — `summ_p.txt`

| 組 | 解けた def / lt | lt / def (幾何平均、+1 秒) | 食い違い |
|---|---|---|---|
| 1T | 126 / 122 | 0.992 | なし |
| 4T | 143 / 143 | 0.986 | なし |

- 1T で片方だけ解けた 8 件は、どれも 50〜60 秒の境目 (def だけ 6、lt だけ 2)。比が 1.5 倍を超える問題はない。
- noswot: 1T は種 1–3 で def 17.8・10.1・56.4 秒、lt 15.3・14.6・14.2 秒。4T は def 9.2・17.7・15.9 秒、lt 8.8・14.8・5.4 秒。
  lcg->tree の上限はほぼ区切り 1〜2 (長さ 4 まで) に落ち着いた。
- 群ごとの数 (lt の回の和)
  - lcg->tree の受け手 (木の溜め) での 使われた / 万調べ (4T): 長さ 2 で 625、3〜4 で 83、5〜8 で 3.3、9 以上は 0.5 以下。
    木が自分で学んだ節は長さ 2 で 77、3〜4 で 42、5〜8 で 15。短い LCG の節は木自身の節より効き、長いものは効かない。上限はこの形に沿って区切り 1〜2 が多い。
  - tree->lcg の受け手 (LCG の溜め) (4T): 長さ 2 で 1095、3〜4 で 49。LCG が自分で学んだ節は 472・320。
  - 1T の tree->lcg の Global の確かめは 174 本の和で 14.9 秒 (候補 23 万、Global 2 万)。

### lp1・lp4 (lcgproof 19 問、300 秒、種 1–3)

FUGc (lp1)・Jcfj (lp4) に頼んだ。HEAD5 から、同時に動かせるセッションの数の上限で、二人ともまだ始められていないと知らせがあった。結果が来たら足す。

## 4. 読み

(lp1・lp4 が揃ってから書く)

## 5. `h` (出どころ「heur」)

- 試し (beasleyC3、60 秒、`lth` + `LCGPRIMAL=r`): 1T は heur の節 1 本 (長さ 129〜256、上限 7 で落とした)。4T は 40 本来て 4 本落とした。4T は最適 754 (14.9 秒)。
  LCG へ回せる Global の節は 0 (送り手の節がどれも Below のため)。
- fuzz: (回し中)
