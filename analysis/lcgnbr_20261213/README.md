# LCGNBR: LCG が学んだ衝突の情報を、ALNS-CP の近傍に使う (2026-12-13、利用者の承認・HEAD5 の依頼)

試作の印は `ENOMOTO_MIP_ALNS_ARMS` の文字 `k` (既定は切)。GZRx の ALNSARM (同じ変数の `c` `d` `l` `p` `m`) と合わせて、ALNS-CP の 12 番の近傍 `lcgnbr` にした。

## 形

- 外す整数列: 動ける整数列を乱数で並べてから、主の LCG の探索役の活動度 (VSIDS。衝突の節に出た列ほど高い) の高い順に安定に並べ替え、
  上から ⌈d × 動ける整数列⌉ 個 (d は ALNS-CP の難しさ、近傍ごとに解き切りで上げ・上限で止まりで下げる)。
  - 残りの整数列は暫定解の値に固定し、サブ MIP で解き直す (`Nbhd::Relax`、`src/mip/lcgnbr.rs` の `relax`)。
  - 活動度が正の列が足りなければ、残りは乱数で埋まる。新しい決め打ちの閾値は置いていない。
- 情報の出どころ (`Solver::lcgnbr_act`、読むだけで探索役の状態は変えない):
  - 1T: LCGBANK の探索役 `hy_lcg` (PRELCG から持ち越したものを含む)。
  - 4T: LCGTHREAD の専用のスレッドが区切りごとに置く活動度の写し (`Shared::act`。LCGACT のときだけ置いていたのを、LCGNBR のときにも置く)。
  - tainted な探索役、衝突が 0 の探索役の情報は使わない。写しも置かない。
- 選び方:
  - 情報のない回は 12 番を UCB の候補から外す (`alns_cp::pick_with`)。
  - 選んだ後に情報が消えるまれな回は、乱数の近傍で代える。None を返すと GZRx の `off[k]` でこの求解の候補から外れるが、
    情報は求解の始めにはなく後で使えるようになるので、外したままにしない。
  - LCGNBR を入れないときは今までと同じ選び方で、既定の道筋は変わらない (check_default 全部一致、`check_default.out`)。
- 記録 (`ENOMOTO_MIP_ALNS_ARMS` を付けたとき、求解の終わりに `ENOMOTO_MIP_LOG`):
  - `ALNS-CP arms` の行に `lcgnbr 呼んだ回数/改善した回数/手間 (tick 秒)`。
  - `MIP: LCGNBR:` の行に、情報を見に行った回の分け (1T の探索役なし・tainted・衝突 0、4T の写しなし、使えた)。

## 試しに解いて分かったこと

- ALNS-CP の UCB は、呼んだ回数が 10 回以下の腕を ∞ とし、同点なら番号の小さい腕を選ぶ。そのため腕は番号順に 11 回ずつ試され、
  12 番の lcgnbr は、ほかの使える腕が全部 11 回に達するまで選ばれない (GZRx の README 1.1 節にもある)。
  - neos-911970・mas74・rocI-4-11 の 30 秒、rocI-4-11 の 4T 120 秒では、ALNS-CP の呼び出しが 13〜45 回で、lcgnbr まで届かなかった。
  - 直した (HEAD5 の指示、GZRx と同じ形): `ENOMOTO_MIP_ALNS_ARMS` が付いているときだけ、10 回以下の腕のうち呼んだ回数の
    一番少ない腕 (同じなら番号の小さい腕) を選ぶ。腕は 1 回ずつ巡回で試される。付いていないときは今までどおり (既定の道筋は不変、
    `check_default_rr.out`)。GZRx の ALNSARM の腕 7〜11 にも同じく効く。
  - 直した後、neos-911970 60 秒で lcgnbr が選ばれた (1T 1 回、4T 1 回。1T は情報が使える回が 45 回中 5 回だけ)。
  - 直す前の版 (02075b422) で始めた分担 0 の 600 秒は止めて捨てた。計測は直した版で始め直す。
- 1T では、ALNS-CP が呼ばれる時点で LCGBANK の探索役の衝突がまだ 0 のことが多い (neos-911970 30 秒で 22 回中 20 回、
  60 秒で 45 回中 20 回が衝突 0・20 回が探索役なし)。そのため 1T の lcgnbr は候補に入る回が少ない。
  4T は、LCGTHREAD の写しがほぼいつも使える (rocI-4-11 で 20 回とも)。

## 確かめ

- check_default: 全部一致 (既定の道筋は不変)。
- fuzz (本当の 1T・4T、14 本ずつ、`ENOMOTO_MIP_ALNS_ARMS=k`、highspy 1.16.1、`fuzz.sh` → `fuzz_k.out`): 誤答 0。
  REFBAD は fuzz_tiny の種 134 だけで、HiGHS 1.16.1 の既知の誤り。
- cargo test (`ALNS_ARMS=k`): 533 通過。
- UCB の巡回を直した後も同じく確かめた: check_default 全部一致 (`check_default_rr.out`)、fuzz 1T・4T 誤答 0
  (REFBAD は種 134 だけ、`fuzz_k_rr.out`)、cargo test (`ALNS_ARMS=k`) 533 通過。

## 計測 (計画)

`plan.py` → `shards.json` (8 分担、gapb 32 問 + P58 58 問 + lcgproof の残り 11 問 = 101 問)。分担 K は:
- `python analysis/lcgnbr_20261213/run.py sK_600 def_t1,k_t1,def_t4,k_t4 1 shardK 600`
- `python analysis/lcgnbr_20261213/run.py sK_60 def_t1,k_t1,def_t4,k_t4 1 shardK 60`

同じ (問題, 種) の腕は同じ台で続けて回す。1 分担 約 9.5 時間。

## 計測の結果 (分担 0〜7、種 1、b4fa69701 / 93625d521 以降、`analyze.py` → `analyze.out`)

101 問 × def_t1・k_t1・def_t4・k_t4、600 秒と 60 秒。crash 0、最適と言った値の食い違いなし (bnatt500 は 1T・4T とも実行不能)。
各台は作り直された後で highspy が消えていて、最初の回が全行 crash した。highspy 1.16.1 を入れて回し直した結果だけを入れた
(分担 4 の最初の 11 行は highspy 1.15.1。ours だけの計測なので結果には効かない)。

| 秒 | スレッド | 解けた def / k | 両方解けた問題の時間の幾何平均 def / k | primal integral の平均 def / k (k が良い・悪い) | 時間切れの暫定解 k の勝ち・負け |
|---|---|---|---|---|---|
| 600 | 1T | 57 / 57 | 9.5 / 9.2 秒 | 0.1888 / 0.1848 (17・10) | 10・7 |
| 600 | 4T | 64 / 65 | 8.9 / 8.9 秒 | 0.1170 / 0.1056 (19・13) | 12・13 |
| 60 | 1T | 47 / 48 | 5.1 / 5.1 秒 | 0.2621 / 0.2610 (22・21) | 9・3 |
| 60 | 4T | 56 / 56 | 4.7 / 4.9 秒 | 0.2094 / 0.2043 (23・28) | 16・12 |

- 平均は k が少し良く見えるが、primal integral の差が 0.02 以上の問題の多く (600 秒 4T の 14 問のうち 10 問、cryptanalysiskb128n5obj16・
  trento1・rail01・irish-electricity など) は、k の lcgnbr が一度も呼ばれていない。差は 4T の揺れと、`ENOMOTO_MIP_ALNS_ARMS` を付けたときだけ
  変わる UCB の試しの段 (巡回) から来ていて、LCGNBR の近傍の効き目ではない。この組み立てでは、この 2 つを分けられない。
- lcgnbr の近傍そのものは弱い。k の行の ALNS-CP の腕ごとの 改善した回数/呼んだ回数 (手間 tick 秒):

  | 秒・スレッド | rins | random | graph | lcgnbr |
  |---|---|---|---|---|
  | 600・1T | 53/2929 (397) | 59/2925 (370) | 73/2909 (342) | 10/1190 (84) |
  | 600・4T | 63/1489 (368) | 69/1472 (431) | 64/1459 (438) | 9/895 (133) |
  | 60・1T | 20/502 (54) | 12/490 (38) | 19/474 (37) | 3/300 (10) |
  | 60・4T | 15/344 (57) | 18/330 (56) | 17/319 (62) | 1/207 (24) |

  改善の割合は 0.5〜1.0% で、ほかの腕 (1.8〜5.5%) より低い。手間あたりの改善も 600 秒 4T で約半分 (lcgnbr 0.07 回/秒、ほか 0.15〜0.17)。
- lcgnbr が暫定解を出したのは 8 行だけ (academictimetablesmall 1T・4T、traininstance2 1T・4T、neos-5107597-kakapo 4T、brazil3 1T・4T、
  atlanta-ip 1T、60 秒で traininstance2 1T・gen-ip054 4T)。brazil3 4T (163 → 93) は lcgnbr が 4 回改善したが、1T の brazil3 と
  traininstance2・kakapo は k の方が悪い。academictimetablesmall 1T (244 → 40) の大きな差は 180 秒までに付いていて、lcgnbr の改善は 522 秒以降の
  42 → 40 だけ。
- lcgnbr が呼ばれた問題は 600 秒で 22〜24 問。1T では情報を見に行った回の約半分が使えない (tainted 2713・衝突 0 2470・使えた 5960)。

まとめ: LCGNBR (LCG の探索役の活動値の高い列から外す近傍) は、ほかの近傍より改善の割合が低く、全体の差も試しの段の変更と揺れで説明できる。
既定にする根拠はない。試作 (`ENOMOTO_MIP_ALNS_ARMS` の `k`) のまま残す。
