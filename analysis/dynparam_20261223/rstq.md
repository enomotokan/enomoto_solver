# 候補 Q: 根の再スタートの閾値 (GcYE、2026-12-23、HEAD5 の割り振り)

対象: `maybe_restart` の `ENOMOTO_T_MIP_RESTART_FIRST_FAC` 0.01・`RESTART_FAC` 0.025、早めの再スタートの `EARLY_RESTART_FRAC` 0.025、
`ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC` 0.01 (stage2_HNG2.md の root 9)。版は 48c820c887 (RR2FIX=WS の既定化の後)。

## 1. 既定で効いている値 (コードから)

- `RESTART_FAC` 0.025・`EARLY_RESTART_FRAC` 0.025 は、既定の `ENOMOTO_MIP_RSTLOOSE` の `t` (`rst_fac`) で `RESTART_FIRST_FAC` の 0.01 に置き換わる。
  既定では値として効いていない。
- 根の終わりは 0.01 を見ない。`ENOMOTO_MIP_ROOTRESTART2` の `e` (既定 mew) が決める。
  - maybe_restart の閾値の分岐に戻るのは、OBJCLQ の覆いがあるときと force のときだけ。
  - ROOTRESTART2 の式は「縮む割合 × 次の段 (木) の手間 ≥ 再スタートの手間 (前処理 + 根の LP + カット)」。これは HEAD5 の物差し案と同じ形で、
    今日 RR2FIX=WS で見積もりを直した (analysis/rr2_20261223 の 7 節)。
- 0.01 が残るのは、前の関門だけ。
  - (i) 根の発見法の後の早めの再スタート (`proto_restart_ok`)。0.01 を通ったときだけ ROOTRESTART2 の heur resume check に進む。1T・4T とも。
  - (ii) `restart_expected`。ROOTSTOP b・w で、裏のカットを起こすか・待つかを決める。4T だけ (1T では裏のカットがない)。
- `GR_AUTO_MIN_FRAC` は再スタートの値ではない。一般整数の implied bound カットを、問題の形 (一般整数 ÷ 自由な列) で入れるか切るかの、一度きりの門。

## 2. 当たる頻度 (P58 種 1)

- 根の終わり (1T、`analysis/rr2_20261223/logs/p58_WS_t1_*`、今の既定と同じ道筋、42 問で 68 回):

  | 固定の数 ÷ 閾値 | ROOTRESTART2 false | true |
  |---|---|---|
  | 0 | 18 (判定なし) | 0 |
  | 0.5 未満 | 8 | 0 |
  | 0.5〜1 | 3 | 0 |
  | 1〜2 | 2 | 1 |
  | 2 以上 | 20 | 16 |

  - 閾値に届かない 11 回は、どれも ROOTRESTART2 も false。0.01 があってもなくても、根の終わりの判定は変わらない。
  - 閾値の近く (0.5〜2 倍) は 6 回: blp-ar98・mas76・neos-1456979・nubu (true)・neos17・roll3000。
- ROOTSTOP b (4T、`p58_WS_t4_*`、69 回): 閾値の近くは 8 回 (binkar10_1・dcmulti・drayage-25-23・mas76・nubu × 2・neos-911970・swath1)。
- (i) 早めの再スタートの関門で止められた回数は、ログに出ない (通った回だけ出る)。数えるには dyncount に足す。
- `GR_AUTO_MIN_FRAC` (元の模型で、一般整数 ÷ 自由な列、P58 で一般整数のある 18 問):
  - 0.005〜0.02 にあるのは 30n20b8 (0.0056)・nu25-pr12 (0.0061)。どちらも今は切で、半分にすると入る。
  - mzzv42z (0.0201) は、2 倍の 0.02 でもかろうじて入ったまま。ほかは遠い。

## 3. 見立て (HEAD5 に送った、返事待ち)

- 根の再スタートの閾値の本体は、すでに成果型 (ROOTRESTART2) に替わっている。残る前の関門 (i)・(ii) の 0.01 も、閾値の近くは少ない (P58 で 1T 6 回・4T 8 回)。
  型 (d) に近い。
- 進めるなら、(i) の関門を外して ROOTRESTART2 にそのまま決めさせる簡素化 (新しい値なし) を、half・def・dbl と並べて 13〜15 問で測る。
- `GR_AUTO_MIN_FRAC` は形で決める一度きりの門で、判断が変わるのは 2 問だけ。型 (d) で閉じる提案。
