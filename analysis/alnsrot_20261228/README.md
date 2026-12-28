# ALNS-CP の腕の選び方から UCB と「11 回」をなくす試作 (`ENOMOTO_MIP_ALNSROT=1`、既定は切) (2026-12-28、HEAD5 の依頼)

根拠は `../alnsarms_20261226/README.md`: UCB は実際には均等割りにしかなっていない。

## 前段: 巡回を正式な既定にした直し (番号順の道を消し、`env_def!` を直す) で道筋が同じか

- `res_path_base.jsonl` (0b71381a62)・`res_path_new.jsonl` (直しの後)、P58、1T 種 1、60 秒、2 本並べ。
- 両方で解けた 46 問は節の数・目的値・下限が全部同じ。時間切れの 12 問は止まる時点が違うので判定できない (`path_default.out`)。
- check_default は 6 問とも基準と一致 (`check_default.out`)。

## 呼び出し数の数え (`count.py`・`count.jsonl`、途中)

`ALNSROT` で選び方が変わりうるのは、腕 3 本の合計で 33 回を超えて呼んだ求解だけ。既定、1T、種 1 で合計を数えた。P58 は 300 秒、240 問の残りは 120 秒。

- P58 は 58 問とも済み。33 回超は 14 問 (assign1-5-8・blp-ar98・bppc4-08・cvs16r128-89・gen-ip002・gen-ip054・mas74・mas76・neos-1456979・neos5・pk1・ran14x18-disj-8・roll3000・supportcase26)。うち 300 秒で解けるのは mas74・mas76・neos5・pk1・roll3000 の 5 問。
- 240 問の残りは途中 (83 問済み、うち 20 問が 33 回超、どれも時間切れ)。

## 比べ (P58)

候補は上の 14 問に、33 回に近い timtab1 (23 回)・mc11 (21 回) を足した 16 問 (並べ替え・4T では超えうるため)。ほかの問題は道筋が変わらないので比を 1 とみる。
`jobs_p58_1t.json` (×1・q1・q2)、`jobs_p58_4t.json` (種 1)、300 秒、1T は 2 本並べ、4T は 1 本ずつ。集計は `tab.py`。
