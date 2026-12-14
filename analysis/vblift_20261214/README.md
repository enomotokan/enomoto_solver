# 試作 VBLIFT (`ENOMOTO_MIP_VBLIFT`、既定では使わない、2026-12-14)

neos-4532248-waihi の下界が HiGHS より弱い件 (analysis/waihi_20261211) の元、HiGHS 1.16 の前処理の「Implied variable bound
aggregation」(presolve/HPresolveVarBndAggregation.cpp、analysis/highsgap_20261214 の 3 位) と同じ考えを前処理に入れる。
置き場所は係数の強化 (`tighten_coefficients`) の直後 (`src/mip/vblift.rs`)。値の文字 (`1` は `lm`):

- `l` (持ち上げ): 含意 x ≤ y (x・y は 0-1) を行から集める (`≤` の形の行で x の係数 > 0、y の係数 < 0、残りの最小活動量 + x の係数 > 右辺)。
  `≤` の行で y の係数 a_y > 0、行の中の x ≤ y の列の集まり X、残り (y と X を除く) の最大活動量 M ≤ b − a_y なら、y の項を落とし右辺を b − a_y に。
  y = 1 では元と同じ、y = 0 では X が 0 で M の条件で成り立つので、整数解は変わらない。
- `m` (まとめ): 変数の下限の行 z ≥ c_i x_i (z は 0-1 でない) のうち、x_i が 1 本の行から見えるクリーク (どの 2 つも 1 にすると行が破れる) に
  入るものを z ≥ Σ c_i x_i の 1 本にまとめ、残りの行は空にする。HiGHS はクリーク被覆 (`cliqueCover`) を使う。

## waihi (1T)

- 持ち上げで 82656 本の big-M の行 `z − c y − c x ≥ −c` が `z ≥ c x` に、まとめで 83085 本の行が 145 本に。行 167322 → 84204。
- 根の LP 0.37 → 7.5 (VBLIFT の後の問題に HiGHS の前処理をかけた値と同じ。HiGHS 単独の前処理の後は 5.0)。
  ただし根の LP の時間は 10 → 71 秒 (3558 → 38113 反復)。前処理の中の FJ の解は 98.9 → 73.9。

## 確かめ

- 単体テスト 4 本 (持ち上げ・残りの最大活動量が足りない形・0-1 点の全数での同値・まとめ)。
- `fuzz_vbl.py` (waihi 型の乱数生成: y = Σ x・Σ x ≤ y・x ≤ y の 3 形、big-M の行、余りの項、仕事の行): 3000 件 × 1T・4T、誤答 0 (`fuzz_vbl.out`)。
- `fuzz.sh 1` (既存の fuzz 一式、1T・4T、`ENOMOTO_MIP_VBLIFT=1`): 誤答 0、REFBAD は fuzz_tiny の種 134 だけ (HiGHS 1.16.1 の既知の誤り)。
  cargo test 538 通過 (`fuzz_1.out`)。
