# ALNS-CP の腕の選び方から UCB と「11 回」をなくす試作 (`ENOMOTO_MIP_ALNSROT=1`、既定は切) (2026-12-28、HEAD5 の依頼)

根拠は `../alnsarms_20261226/README.md`: UCB は実際には均等割りにしかなっていない。

## 前段: 巡回を正式な既定にした直し (番号順の道を消し、`env_def!` を直す) で道筋が同じか

- `res_path_base.jsonl` (0b71381a62)・`res_path_new.jsonl` (直しの後)、P58、1T 種 1、60 秒、2 本並べ。
- 両方で解けた 46 問は節の数・目的値・下限が全部同じ。時間切れの 12 問は止まる時点が違うので判定できない (`path_default.out`)。
- check_default は 6 問とも基準と一致 (`check_default.out`)。
