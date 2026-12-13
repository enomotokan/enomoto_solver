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
