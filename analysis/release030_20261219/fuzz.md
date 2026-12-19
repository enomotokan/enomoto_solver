# 0.3.0 に向けた誤答の確かめ (2026-12-19)

- 確かめた版: f7e60cb44 (fuzz_head.txt)。`bash analysis/release030_20261219/fuzz.sh` (ENOMOTO_* を全部外した既定、本当の 1T・4T、比べ先は highspy 1.16.1)。
- その後に src へ入ったのは 7b48bac50 (mzzv42z 4T の暫定解の記録の直し、求解の道筋は変えない) だけ。
  これは FMc3 が先端 + 直しで check_default 一致・fuzz 1T/4T (TAGS=d、各 16 本) bad 0・cargo test 通過を確かめた (analysis/mzzv42z_inc_20261219/README.md)。
- 0.3.0 はこの直しを含む先端に版を上げたもの。版の上げの commit で cargo test を push_checked で通す。

| 確かめ | 1T | 4T |
|---|---|---|
| check_default (6 問) | 全部一致 | — |
| fuzz_tiny 400 0 / 400 1000 | bad 0 / bad 0 | bad 0 / bad 0 |
| mip_fuzz_vs_highs 300 | bad 0 | bad 0 |
| fuzz_objint 1000 0 / 1000 5000 | bad 0 / bad 0 | bad 0 / bad 0 |
| fuzz_slack 1000 0 / 1000 5000 | mismatches 0 / 0 | mismatches 0 / 0 |
| fuzz_domcol 2000 | bad 0 | bad 0 |
| fuzz_eqlit 300 | bad 0 | bad 0 |
| fixed_charge 300 | bad 0 | bad 0 |
| bigbound 300 (600 問) | bad 0 | bad 0 |
| bigm 300 | bad 0 | bad 0 |
| symmetric 300 | bad 0 | bad 0 |
| symrestart 200 | bad 0 | bad 0 |

- REFBAD (比べ先の HiGHS の側の誤り) は fuzz_tiny の種 134 と 1103 の 2 件 (1T・4T とも同じ)。どちらも HiGHS が実行不能と言い、
  当方は最適を返し、その点が元の問題で許容誤差 1e-6 の内で実行可能で目的値も一致する (fuzz_tiny の point_ok)。
  種 134 は highspy 1.16.1 の既知の誤り (analysis/highsfix_20261211)。種 1103 も同じ判定で当方の誤りではない。
- 計測の比較 (0.2.1 との 240 問、HJZ2 の集計): analysis/rel240e_20261218/README.md 3 節。X 向けの画像は compare_v030_v021.png。
