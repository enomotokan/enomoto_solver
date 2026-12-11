# 根の周りの既定化の確かめ (2026-12-10〜11、FcsJ)

親の依頼・利用者の承認。記録の本体は docs/improvement_history.md の「2026-12-10: 根の周りを既定にする」。

- 既定にした: `ENOMOTO_MIP_PRELCG=APQJUK`・`ENOMOTO_MIP_ROOTLCG=lo` (どちらも `=0` で前の形)。
- 保留: `ENOMOTO_MIP_ROOTRESTART2=me` (判定が壁時計の秒で 1T の決定性がずれる。手間に直してから)、`ENOMOTO_MIP_ROOTLPP=twx`
  (H7if の x の直し 7dd630db5 の後に別コミットで既定にする)。

## ファイル

- fuzz.sh: 確かめの fuzz (fuzzthreads の一式・大 M・支配列・既知の解・EQLIT、`sym` で symrestart)。
- fuzz_t1.out: 2 つの既定 (最終の版 e1af5714f) の 1T。全部 bad 0。
- fuzz_t4_3def.out・fuzz_sym_3def.out: 3 つ (RR2 を含む) の形の 4T と symrestart (1T・4T)。全部 bad 0。
  RR2 を外す変更と PRECHAIN L の窓の直しは 4T の道を変えない (前者は既定の切、後者は 1 スレッドだけの通り道)。
- res_det_a/b.jsonl: 2 つの既定 (e1af5714f) で P58 1T (種 1、60 秒) を 2 回。58 問とも一致 (解けた 42 問はノード数・目的値、
  時間切れの 16 問は打ち切りの手前までの暫定解の流れ)。
- res_detsplit_a/b.jsonl: 3 つの形でずれた 3 問 (p200x1188c・swath1・neos-1456979) を、新しい既定・前の既定・1 つずつ外した形で 2 回ずつ。
  p200x1188c は RR2 を残した形だけずれる。swath1 は PRELCG の PRECHAIN L の窓 (壁時計 3 秒) が原因で、手間の秒に直して 4 回とも 2350 ノード。
  neos-1456979 は時間切れで、前の既定でもずれる (道筋の外)。

## 途中で見つけて直したもの

- PRELCG P: 片側が無限のまま残る列の締めを成果に数えない (d27a7cac2)。ROOTLPP の x と組むと fuzz_slack の種 5363・5450 で
  前処理のかけ直しが終わらずスタックがあふれていた (SIGSEGV)。
- PRECHAIN L の 1 スレッドの FJ・Local-MIP の窓を手間の秒に (e1af5714f)。
