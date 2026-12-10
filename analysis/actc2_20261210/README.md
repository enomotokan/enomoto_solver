# LCGACT actc の確かめ直し (2026-12-10、取りまとめ GATE = JhRi)

親 (HEAD5) の依頼 (利用者の承認)。保留していた `ENOMOTO_MIP_LCGACT=c` (actc、analysis/lcgtree_20261209 の 2 節・analysis/hynormw_20261209 の
LCGACT の 4T) を、今の先端の既定の上で def と比べ直す。前回 (版 2ca459bcc、4T、種 1・2): lcgproof 300 秒 0.972 [0.925, 1.022]、
P58 60 秒 1.015 [0.986, 1.045]。

- 条件: 4T は lcgproof 19 問 (analysis/lcgdup_20261208/picked.json) 300 秒 種 1〜6、P58 (analysis/scipslow_20261119/shards_P.json) 60 秒 種 1〜3。
  1T は lcgproof 300 秒・P58 60 秒、種 1〜3。腕 def・actc。
- **BUILD = 1a203d3b0**。この版の既定: LCGTHREAD = efizow (w 入り、a46b42956)。衝突の点数の付け方は今の既定のまま
  (CWREFIT 段 0 の判定。`ENOMOTO_MIP_CONFBUMP` の b は既定に入っていない)。
- 分担: `python analysis/actc2_20261210/plan.py 3` → `shards.json` (仕事の単位は (組, 問題, スレッド) で、その種と 2 つの腕を同じ分担で回す。
  見積り各約 5.5 時間)。計測は `bash analysis/actc2_20261210/run.sh K` (src の差を確かめ、違えば止まる)。
  結果は analysis/lcgtree_20261209/`res_xK_{l4,p4,l1,p1}.jsonl`。
- 各台の手順は analysis/hynormw_20261209/README.md の「各台 (分担 K) の手順」と同じ (BUILD を 1a203d3b0 に、計測の命令を上のものに読み替える)。

| 分担 | 台 |
|---|---|
| 0 | GATE (JhRi) |
| 1 | (依頼中) |
| 2 | (依頼中) |

## actc の混ぜ方と衝突の点数の付け方

actc は向きごとの点数を x_d = 木の衝突 / 木の衝突の平均 + 活動度 / 活動度の平均 にする。どちらも自分の平均で割るので、衝突の点数の
付け方が変わって大きさが変わっても (CONFBUMP の b は 1 回の上げ幅を 1/説明の長さ にする)、二つの比べ方の釣り合い (平均ではどちらも 1) は
崩れない。b は分布の形 (長い説明の解析の列を軽くする) を変えるだけなので、混ぜ方はそのままでよい。いまの先端では b は既定でない。
