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
