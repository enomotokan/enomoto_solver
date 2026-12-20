# stallscale: 根のカットのループの停滞の判定の分母を offset 込みにする `ENOMOTO_MIP_STALL_SCALE=u` の見直し (Gw2y、2026-12-20、HEAD5 の依頼)

きっかけ: uccase8 の根のサブ MIP で、根のカットが 5 回で止まっていた。分母が定数項抜きの LP の目的値 |−5.3e5| で、実際の目的値 (約 1.1e4) の 48 倍だったため (analysis/slow_coll_20261219/uccase8.md 5.6 節)。

## 1. `STALL_SCALE` が何を直すか (src/mip/separation.rs の `stall_scale`)

- 根のカットのループで、目的値の相対変化 reldiff = (今の目的値 − 前のラウンドの目的値) / 尺度 を測るときの尺度。
  - 既定 (`internal`): max(|LP の目的値|, |前の値|, 1)。LP の目的値は定数項 (`p.offset`) を含まない。
  - `u`: max(|目的値 + offset|, |前の値 + offset|, 1)。利用者の目的値で測る。
  - `m`: 2 つの小さい方。`o`・`s` を足すと、外側の根だけ・サブ MIP の根だけ。
- 使われる場所 (どれも根のカットのループ。木のノードの分離には出てこない):
  1. 停滞の数え方 (separation.rs の `let reldiff = (obj - prev_obj) / stall_scale(...)`)。
     - reldiff ≤ 1e-4 で、分数の列の数も十分に減っていなければ停滞と数える。上限に達したら止める (外側の根 10 回分・サブ MIP 3 回分の目安。何も進まないラウンドは 2 回分)。
     - サブ MIP の根では、この reldiff がそのまま使われる。
     - 外側の根では、既定の CUTFLAT `f` が先に「伸びの速さがループの平均以上なら進んでいる」と判定する。遅いラウンドだけ、この reldiff で判定する。
  2. カットの本数の上限を広げる判定 (`widen_now`、採り切っても目的値の相対変化が 1e-4 以下なら 50 → 100 → … と広げる)。外側・サブ MIP とも。
  3. 既定は切の試作 (`STALL_GAPSCALE`・窓の判定) の中の尺度。外側だけ。
- 外側の根は、最初の根と再スタート後の根。サブ MIP の根は、RENS・RINS・ALNS-CP など全部のサブ MIP。
- 誤りの形: offset が大きく、内部の LP の値の絶対値が利用者の目的値より大きい問題で、伸びを過小に見て早く止める。
  - 例: uccase8 の根の RENS のサブ問題は内部 −5.3e5 と利用者 1.1e4。binkar10_1 は offset 1e6 (dualeq2_20261113.md 3 節)。
  - 逆向き (内部の値の方が小さい) では、伸びを過大に見て長く回す。

## 2. 前の判定 (analysis/dualeq2_20261113.md 6 節、2026-11-13)

- 4T・60 秒・種 1・2 の 58 問: c14u / c14 = +0.5% [−3.4%, +4.9%]。解けた数 88 → 87。binkar10_1 が両種とも 1.5〜1.6 倍遅い。
- このため採らなかった。binkar10_1 は、根とサブ MIP のカットのループが長くなるだけで得がなかった。

## 3. 今回の計測 (先端 09adc9198、600 秒、種 1)

- 台本 `p58run.py` (腕 D = 既定、U = `ENOMOTO_MIP_STALL_SCALE=u`)。
- 1T は Gw2y が `SCC_SRC=09adc9198 RP_OUT=res_p58_t1.jsonl python analysis/stallscale_20261220/p58run.py D,U 1 1 600` で回す。
- 4T は GtBL が `SCC_SRC=09adc9198 RP_OUT=res_p58_t4.jsonl python analysis/stallscale_20261220/p58run.py D,U 4 1 600` で回す。
- 結果は 4 節に書く。

## 4. 結果 (時間は解けなければ 600 秒として数える)

| | 解けた数 D / U | sgm(t+1)−1 D / U | U/D (t+1 の幾何平均の比、bootstrap 95%) |
|---|---|---|---|
| 1T | 49 / 49 | 15.86 / 15.99 | 1.008 [0.989, 1.027] |
| 4T | 53 / 51 | 10.87 / 11.36 | 1.041 [0.979, 1.114] |

- crash・誤答なし (両腕とも optimal か time_limit だけ。解けた問題の目的値は一致)。
- **u で道筋が変わるのは 58 問のうち 12 問だけ** (1T でノード数か目的値が違う問題)。
  - assign1-5-8, binkar10_1, blp-ar98, bppc4-08, cvs16r128-89, eil33-2, gen-ip002, gen-ip054, neos-1456979, ran14x18-disj-8, supportcase26, timtab1。
  - 残りの 46 問は 1T でノード数も目的値も同じ (offset が 0 などで尺度が変わらない)。
  - 4T で U が遅かった noswot (3.4 → 12.9 秒)・30n20b8 (21.9 → 34.0)・neos-911970 (13.0 → 18.5)・速かった pk1 (21.7 → 16.6) は、この 46 問に入る。4T の並列の揺れで、u の効き目ではない。
- 効き目のある 12 問の中の差:
  - 1T: 解けた問題で目立つ差はない (binkar10_1 11.0 → 12.0 秒、eil33-2・timtab1 は 1 秒未満の差)。時間切れの問題は、ran14x18-disj-8 の値が 3736 → 3714 (良い) で下界も 3591.9 → 3601.0 (良い)。ほかは下界がわずかに上下するだけ。
  - 4T: gen-ip002 (D 403.9 秒で解ける → U 時間切れ、下界 −4802.1) と ran14x18-disj-8 (D 593.8 秒 → U 時間切れ) の 2 問が解けなくなった。neos-1456979 は 426.3 → 341.0 秒 (速い)。eil33-2 15.1 → 19.2、timtab1 21.6 → 27.7 (遅い)。
  - gen-ip002 は 1T では両腕とも時間切れで、D の 4T の 403.9 秒も 600 秒の境に近い。ran14x18-disj-8 の 593.8 秒は境そのもの。どちらも 1 種だけでは揺れと区別しにくい。
- まとめ: 1T は中立 (+0.8%、区間は 0 をまたぐ)。4T は +4.1% 遅いが区間は 0 をまたぎ、大きい差の多くは u の効かない問題の揺れ。4T で解けた数が 2 減ったのは、どちらも 600 秒の境の近くの問題。
  前の判定 (2 節、binkar10_1 が 1.5〜1.6 倍遅い) は今回は出ていない (1T 11.0 → 12.0 秒、4T 8.9 → 8.0 秒)。

## 5. fuzz と check_default (`STALL_SCALE=u`、先端 53e6f976be で build)

- fuzz: `bash analysis/stallscale_20261220/fuzz_ss.sh 1` と `... 4` (fuzz_subcomp.sh の写しで、SUBCOMP の代わりに `ENOMOTO_MIP_STALL_SCALE=u`)。
  - 1T・4T とも 15 本すべて bad 0 (fuzz_slack・fuzz_slack2 は mismatches 0)。fuzz_tiny・fuzz_tiny2 の refbad 1 は前からの基準側の件。
- check_default: `python analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_STALL_SCALE=u` で 6 問とも基準と一致 (6 問は offset が 0 か効かず、道筋が変わらない)。
- 正しさの面の問題はない。速さは 4 節のとおり 1T 中立・4T は区間が 0 をまたぐ +4.1%。
