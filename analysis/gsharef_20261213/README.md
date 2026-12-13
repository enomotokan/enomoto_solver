# G10 の試作 GSHARE f の計測 (HEAD5 の依頼 2026-12-13)

試作 `ENOMOTO_MIP_GSHARE` の `f` (既定は切) は、根の FJ と Local-MIP のスレッドに、大域的な境界と主の暫定解を渡します。中身は analysis/globalshare_20261213 の 9 節にあります。この計測では、既定と比べて速くなるかを見ます。

| 腕 | 印 |
|---|---|
| base | 既定 |
| gsf | `ENOMOTO_MIP_GSHARE=f` |

| 組 | 問題 | スレッド | 種 | 上限 |
|---|---|---|---|---|
| p58 | P58 | 4T | 1・2・3 | 60 秒 |
| lcgproof | lcgproof の 19 問 | 4T | 1・2・3 | 300 秒 |

- 4T は種 1 本だと 1.10 倍ほど揺れるので (globalshare_20261213 の 8 節)、種を 3 本にしました。
- 求解は 462 回です。見積りは 4.6 時間 (3 分担で各 1.5 時間ほど) で、時間切れを全部上限まで数えると各 5 時間ほどになります。
- 版: build 57c84bdd5。cargo test 527 件が通りました。
- check_default は mik-250-20-75-4 だけ基準と違います (20825 ノード、基準は 22831)。この変更の前の caf939881 も同じ 20825 なので、リモートで先に入った変更の分です。
- 効いたかの印: gsf の回の `MIP: GSHARE f: global bound versions applied A, columns narrowed B, FJ runs on the narrowed box C (improvements D), ...` の行です。
  - B > 0: 大域的な境界で FJ の範囲が狭まった回。
  - D > 0: 狭めた範囲の FJ が解を良くした回。
  - summ.py は、この 2 つに絞った比も出します。

回し方 (globalshare_20261213 の 7 節と同じ):
1. src などを build に合わせ、highspy 1.16.1 にしてビルドします。
2. `timeout 6900 python analysis/gsharef_20261213/run.py <番号>` を run_in_background・timeout 7200000 で回します。止まったら同じコマンドで続きから回ります。run.py が `OPENBLAS_NUM_THREADS=1` を付けます。
3. 終わったら res_s<番号>.jsonl を `git add -f` し、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` で push して、GU3W に一言ください。

分担: 0 GU3W、1 Gw2y、2 Ei45 (Gkoa は LINMIR_TICK の計測を受けているので使いません)。
