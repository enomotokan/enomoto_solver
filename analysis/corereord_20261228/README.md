# corereord: CORE2=1e の得 (rahue・satellites2-40) が行と列の並びの運かの確かめ (2026-12-28、CORE2 の依頼・HEAD5 の了承、Gkoa)

- 発端 (CORE2 の調べ): 先端で puriri の得が消えた。原因は、既定が h になった ENOMOTO_MIP_REORDER が変える行と列の並び。
  REORDER=0 なら 83 秒で証明するが、既定では 600 秒で証明できない。そこで、得と数えている問題をすべて並びを変えて確かめる。
  splice1k1・puriri は CORE2 が測り、ここでは rahue・satellites2-40 を測る。
- 版: 39d7d1643c (worktree es_cr。1e は dc30cdbfc で入っている)。boot_id 5b3f76a8-0e8d-4781-af2c-eeaf2e36f4c6。
- 並び:
  - 元のファイル (REORDER は既定)。
  - `../frac_20261226/permute_mps.py 元 先 1|2|3` で作った q1・q2・q3 (ENOMOTO_MIP_REORDER=0)。
  - 並べ替えたファイルは作業用の置き場にあり、台本と種で作り直せる。
- 腕: 既定 (`def`) と ENOMOTO_MIP_CORE2=1e (`c2e`) を交互・直列に。4T・600 秒・種 1、rel_gap は既定。
- 作業表 `jobs.json` (16 走)、結果 `res.jsonl`、ログ `logs/`。
- 読み方: 並びごとに 1e の下界が既定を上回るかを見て、得が残る並びの数を数える。
