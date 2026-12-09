# CMIRABS: c-MIR の f0 の幅を元の行の単位でも見る (beavma の誤答の直し、2026-12-09)

## 起きていたこと

- 見つけたのは H7if (analysis/prelcgn_20261209 の 8 節)。beavma の 4T・PRELCG=AN・種 2 で、まれに optimal 383327.4 を返した (最適値は 383285)。
- 誤答の流れ:
  1. 前処理の係数の締めの丸めで、行 58 が `-x136 - 314.9999999969996 x330 <= -314.99999999699975` になった。最適解 (x136 = 0、x330 = 1) は、この行を 1.5e-13 だけ破る。
  2. 行からの c-MIR が、x136 を変数上限 `x136 <= 315.000000317 (1 - x330)` で置き換えた。すると x330 の係数と右辺は、どちらも 3.2e-7 ほどに桁落ちした。
  3. δ も 1e-7 ほどになり、1.5e-13 のずれが f0 では 1e-6 ほどの差になった。
  4. 既定の `ENOMOTO_MIP_CMIRGEN=u` は f0 の上限を `1 − f0 ≥ 1e-6` で見ていたので、このずれが通り、`x330 <= 0` が最適解を切った。
- 道筋は N (PRELCG) によらない。同じ形の行と LP の点がそろえば、既定の道でも起こりうる。

## 直し (src/mip/cuts.rs の `f0_ok`)

- f0 の幅 (`MIN_FRAC`〜`max_frac()`) に加えて、丸めで捨てる右辺の端 `δ (1 − f0)` が許容誤差 `FEASTOL` (1e-6) 以上であることを求める。`δ (1 − f0)` は元の行の単位で測った量。
  - 意味: 元の行を許容誤差の内で破る点 (右辺が ε ずれた行の解) は、ε < δ(1 − f0) なら ⌊β/δ⌋ が変わらないので、カットに切られない。
  - 効く場所: f0 を見る 4 か所 (`MirEval::efficacy`・`efficacy_pre`・`mir_coefs`・`mir_efficacy`)。
- 新しい閾値は置いていない。δ ≥ 1 なら `u` の判定 (1 − f0 ≥ FEASTOL) と同じで、δ < 1 のときだけ厳しくなる。
- 既定は入。`ENOMOTO_MIP_CMIRABS=0` で前の形に戻る。

## 確かめ (本の作業場、直しを入れたビルド)

| 確かめ | 結果 |
|---|---|
| beavma AN・種 2・4T (`rep_beavma.py`、ログつき)、`CMIRABS=0` | 誤答 20 / 100 (383327.4 が 19 回、383290.2 が 1 回) |
| 同、既定 (入) | 誤答 0 / 300 (再スタートした回 225) |
| check_default (`check_default.out`) | 全部一致 (答えは変わらない) |
| fuzz 19 本 × 本当の 1T・4T (`fuzz.sh`、`fuzz_t1.out`・`fuzz_t4.out`) | bad 0・mismatches 0 |
| P58 × 1T × 種 1 × 60 秒、on/off (`pcmp.py`、`res_p.jsonl`、`pcmp_sum.out`) | 両方最適 42 問、on/off 1.001、解けた数 42 / 42、食い違い 0 |
| cargo test | push_checked.sh で通過 |

- fuzz の内訳: 既定の道の 16 本 (bigbound・rcbig を含む)、EQLIT、PRELCG=AN の bigbound・HiGHS 比べ。
- P58 でノード数の変わった問題は 17 問。どれも、この判定で外れる δ が δ < 1 の行で選ばれていた問題と読む。目的値はすべて同じ。

## ファイル

- `rep_beavma.py`: 再現の繰り返し。`rep_off.jsonl`・`rep_on.jsonl` が結果。
- `fuzz.sh`: fuzz 一式。ログの fuzz_logs/ はコミットしない。
- `pcmp.py`・`pcmp_sum.py`: P58 の比べ (analysis/finclean_20261209 の写し)。
