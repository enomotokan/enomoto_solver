# neos-3656078-kumeu 1T の LP の足踏み (WIDECOEF が書き出し、SWEEP-LP に引き継ぎ、2026-12-28)

いきさつと LCG の側の守りは `../objub_20261226/README.md` の 12.28 節。版は 1b42480bbe + 診断の行。

走らせ方: `scripts/run_miplib_benchmark.py --worker-ours <mps> --time-limit 900 --threads 1`、`OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LPCUT=s`
(根の LP は `sX`。`X` は木の始めで止める印)。上限 480 秒では根のループが 10 周で終わり、出ない。重い記録 (`ENOMOTO_DEBUG_EXT_ITERLOG`) を付け、別の走とも重なった走では道筋が変わり、出なかった。

- `lp/cutlp_r16_Optimal`: 17 周目の根のカットの LP (`ENOMOTO_MIP_DEBUG_DUMP_CUT_LP`)。本体の中では 100172 反復・約 110 秒。**単体でも足踏みする**。
- `lp/leaflp_i244325`: LCG の葉の LP (`ENOMOTO_MIP_LCGLEAFCAP=1 ENOMOTO_MIP_DEBUG_DUMP_LEAF_LP`)。本体の中では期限まで数百秒回った。**単体では足踏みしない** (書き出した基底と重みから 1109 反復・0.8 秒、全スラック基底から 24 反復)。
  書き出しに入らない状態 (前の LU など) に頼る足踏みとみられるが、確かめていない。

根の LP を `cut_lp_debug` で (`CUTLP_TIME=90 CUTLP_DSE=1 ENOMOTO_WARM_DSE=1`、各 1 本):

| 設定 | 結果 | 反復 |
|---|---|---|
| 既定 | 時間切れ | 57243 |
| `ENOMOTO_SIMPLEX_TINY_SKIP=e` | 時間切れ | 103960 |
| `ENOMOTO_SIMPLEX_HARRIS2=1` | 時間切れ | 78827 |
| `CUTLP_DSE_NEWEXACT=1` | 時間切れ | 73800 |
| `ENOMOTO_SIMPLEX_BFRT_GROUP=gz` | 25.9 秒 | 30104 |
| `CUTLP_COLD=1` (全スラック基底) | 15.7 秒 | 28395 |

目的値はどれも -1.3936972060e4 で同じ (時間切れの走も)。gdb で 15 秒おきに見た場所は、どちらの LP も `pivot_makes_singular` と `refactorize` に集まる。

続き (元と直し、SWEEP-LP の側): `stall.md`。
