# 手間の数え漏れの一覧と、カットの LP の時間切れ (HEAD5 の依頼、2026-12-24、途中)

もとは `analysis/gapnow_20261223` の 2 件 (neos-4359986-taipa の前置きの FJ、nursesched-medium04 のカットの LP)。

## 1. taipa: 漏れは FJ ではなく Local-MIP
- 前置きの段の 29.1 秒のうち FJ は 0.27 秒。gdb の標本 25 回中 24 回が `MipProblem::is_feasible` (`LocalMip::run_to_net` から)。
  目的が連続の 1 列だけで、最初の解の後の 12 万手がどれも実行可能な点になり、毎回の全部の行の確かめが手間に数えられていなかった。
- 試作 `ENOMOTO_MIP_TICKFILL=csdh` (`h`、既定に入れない): 確かめ・左辺の数え直し・解の写し・lift の掃引を数える。
  前置きの段は 28.23 → 1.07 秒 (1T 種 1、1 回)。前置きの解は 73.68 → 119.21 に悪くなる。全体の時間は未計測。
- 別案 (未着手): 全体の確かめを毎回せず、たまった手間が全体の非零に届いたときと切れの終わりにだけ確かめる。
- 未確認: check_default・fuzz・1T の決定性・P58。

## 2. 段ごとの一覧 (走査中)
- 診断 `ENOMOTO_MIP_TKSCAN` (`src/mip/tkscan.rs`、既定は切): 段ごとの正味の CPU 秒と手間。
- 台本 `scan.py`、集計 `scan_ana.py`、結果 `scan_p58.jsonl`・`scan_coll.jsonl` (1T 種 1・120 秒、4 本並列。秒の比べには使わない)。

## 3. medium04 (これから)
