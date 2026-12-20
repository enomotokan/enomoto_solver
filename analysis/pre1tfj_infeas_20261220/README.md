# 1 スレッドで小さい実行不能な問題に約 1〜4 秒かかる理由 (2026-12-20、HsTC)

HEAD5 の依頼 (2026-12-20)。analysis/stein15inf_crash_20261220 の新しい fuzz (`scripts/mip_fuzz_sym_infeas.py`) で、1T が 1 問に約 1 秒、
4T の約 30 倍かかった (600 問で 652 秒と 23.5 秒)。調べたのは先端 (8ab744e9d 以降、直し da6d29486 の入った src)。コードは変えていない。

## 1. どこで使っているか

- 種 47 (15 列・72 行・非零 240、実行不能): 1T は 4.17 秒、4T は 0.03 秒。どちらも「Presolve: the problem is infeasible」で終わる。
  1T は前処理だけで 4.14 秒。
- 1T の求解の途中を gdb で 3 回止めると、3 回とも次の所にいた:
  `presolve_mip` → `prelcg::round` → `prelcg::round_inner` → `prechain::lcg_take_incumbent` → `heuristics::fj_lmip_mix` (FJ と Local-MIP)。
- これは `prechain::pre1t_fj` (1 スレッドのときだけ、前処理の最初の LCG の回の前に FJ + Local-MIP を回す) である。
  - 上限: 時間の上限 tl があれば `min(0.05 × tl, ENOMOTO_T_MIP_PRE1T_FJ_MAX = 5)`、なければ 5。時計は手間の時計 (vclock)。
    tl = 600 の計測でも 5 になる。
  - 解が見つかれば止まる (`on_sol` で `stop`)。解がなければ上限まで回る。`MIX_STALL` (改善がないときの打ち切り) はここでは 0 (切) にしている。
  - 2 スレッド以上では回らない (FJ は手伝いのスレッドで並べて回るので、主の前処理は待たない)。
- 確かめ (診断の環境変数、種 47 の 1T): `ENOMOTO_T_MIP_PRE1T_FJ_MAX` が 5 で 3.95 秒、1 で 0.95 秒、0.1 で 0.11 秒。答えはどれも infeasible。
  1T の時間はほぼこの上限で決まる。

つまり、待ち (時間の下限・区切りの待ち・スレッドの合流) ではなく、**実行不能で解のない問題で、1T の前処理の FJ + Local-MIP が上限
(手間の時計で 5 秒) まで解を探し続ける**のが原因。前処理はその後の LCG の回ですぐに実行不能を示す。

## 2. どのくらいの問題で起きるか

- 新しい fuzz の 40 種 (`t1t4_syminfeas.txt`: 種・状態・1T 秒・4T 秒、`one.py` で 1 問ずつ):
  - 実行不能 21 種: 20 種が 0.5 秒を超える。1T 平均 2.20 秒、4T 平均 0.046 秒。
  - 最適 19 種: 0.5 秒を超えるものはない。1T 平均 0.05 秒、4T 平均 0.051 秒 (FJ がすぐ解を見つけて止まる)。
- MIPLIB 2017 collection (coll2017 の res_s*.jsonl、def_t1 と def_t4 で両方 infeasible の問題): 小さい問題で同じ形が出ている。
  enlight4 1.56 / 0.01 秒、enlight9 1.55 / 0.01、enlight11 1.65 / 0.02、flugplinf 1.74 / 0.03、stein9inf 0.98 / 0.01 (1T / 4T)。
  大きい・難しい問題 (misc04inf・no-ip など) では差は他の段に埋もれる。
- 時間の上限 600 秒の計測では 1 問に高々約 5 秒なので順位にはほぼ効かない。小さい問題を 1T で多く解く使い方 (fuzz・利用者の小さいモデル)
  では目立つ。

## 3. 直し方の案 (どれも 1T の道筋を変えうるので、check_default と 1T の計測が要る)

1. **問題の大きさで上限を縮める** (推奨、変更が小さい): `cap = min(PRE1T_FJ_MAX, max(c_min, κ × (nnz + n + m)))` のように、
   手間の時計の上限を問題の大きさに比例させる。非零 240 の問題に 5 秒 (FJ の手で数百万) は多すぎる。解が上限の中で見つかる問題では
   道筋は変わらない。変わるのは「縮めた上限の中では解が見つからず、5 秒の中では見つかる」問題だけ。κ・c_min は coll2017 の 1T で
   pre1t が解を見つけた時刻 (verbose の `MIP: PRECHAIN L: 1-thread FJ + Local-MIP before the first presolve LCG round` の行) の
   分布から決める。
2. **解がないまま進みが止まったら打ち切る**: FJ の違反の最小 (満たされない行の数・重み) が一定の手間の間よくならなければやめる
   (`MIX_STALL` を違反の形にしてここで使う)。大きさに頼らず効くが、手を入れる所が多い。
3. **安い実行不能の判定を先に回す**: 最初の LCG の回 (またはその軽い形) を pre1t の前に回し、実行不能が示せれば FJ を回さない。
   実行可能な問題でも LCG の入力 (暫定解の手がかり) の順が変わるので、道筋の変わる範囲が一番広い。

案 1 なら、まず計測なしで coll2017 の 1T の def の pre1t の時刻を集め (verbose の行)、上限を決めてから check_default・fuzz・1T の計測を回す。

## 4. 試作 `ENOMOTO_MIP_PRE1T_INFFIRST` (案 3、HEAD5 の依頼 2026-12-20、既定は切)

- `=1`: 1 スレッドの FJ + Local-MIP を、前処理の最初の LCG の回の後に回す (回が実行不能を示せば回さない)。`src/mip/prechain.rs` の
  `inffirst_begin`・`inffirst_end` と、`prelcg::round` の始めと終わり。
- `=p`: 前処理を全部終えた後 (前処理の後の問題、HNFPRE の置き換えがないとき) に回す (`pre1t_at_presolve_end`、`mod.rs` の
  `take_presolve_solution` の前)。前処理の中の LCG の回と LP による固定は FJ の解なしで回る。
- 1T の時間 (先端の版、台は同じ):
  - fuzz の実行不能 21 種 (`fuzz_inf21_t1.txt`: 種・切の状態と秒・`=1`・`=p`): 平均 切 1.87 秒、`=1` 1.17 秒、`=p` 0.52 秒。
    `=1` で速くなったのは 7 種だけ (多くは 2 回目の LCG の回で実行不能を示す)。`=p` で 0.5 秒を超えるのは 6 種で、どれも前処理の後
    (根・木) で示す問題。状態の違いはない。
  - MIPLIB (`miplib_inf_t1.txt`、600 秒の上限): enlight4/9/11・stein9inf は 切 1.3〜1.6 秒、`=1` も同じ、`=p` 0.01 秒。
    stein15inf 2.58 / 2.66 / 1.54 秒、flugplinf 1.87 / 1.84 / 1.68 秒 (前処理の後で示す)。enlight は LCG ではなく後の HNFPRE が示す。
- check_default: `=1`・`=p` とも 6 問一致 (`check_default_inff.out`・`check_default_inffp.out`)。mik-250-20-75-4 のログで FJ の位置が
  動いたことを確かめた (最初の LCG の回の枠と結果は同じ)。
- fuzz・P58 1T: 回している途中。
