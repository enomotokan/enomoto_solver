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

## 結果

集計は `python3 summ.py > summ.out` です。比は gsf/base の時間の shifted geomean (t+1) で、[ ] は問題を引き直した bootstrap の 95% 区間です。

- 行は 462 で、版はすべて 57c84bdd5 です。
- 答えの食い違いは 0 件、crash も 0 件でした。
  - bnatt500 は base・gsf とも 3 本すべて infeasible で一致しました。もともと実行不能の問題です。

| 組 | 対象 | 問題・組 | 解けた base / gsf | 比 [95% 区間] |
|---|---|---|---|---|
| P58 4T 60 秒 | 全部 | 58・174 | 144 / 143 | 0.976 [0.941, 1.009] |
| | 狭まった回だけ (B > 0) | 9・24 | 18 / 17 | 0.999 [0.845, 1.163] |
| | 良くした回だけ (D > 0) | 5・14 | 8 / 8 | 0.891 [0.711, 1.058] |
| lcgproof 4T 300 秒 | 全部 | 19・57 | 45 / 45 | 1.022 [0.956, 1.109] |
| | 狭まった回だけ (B > 0) | 4・11 | 11 / 11 | 1.139 [0.828, 1.609] |
| | 良くした回だけ (D > 0) | 3・8 | 8 / 8 | 1.152 [0.746, 1.810] |

境界が狭まった回は少なく、gsf の 231 回のうち 35 回でした。主の incumbent を FJ に渡した回は 46 回です。

効いた問題ごとの比:
- P58: mas76 0.61、neos-911970 0.80、roll3000 0.97、mas74 1.00、supportcase26 1.00、blend2 1.03、binkar10_1 1.15、timtab1 1.15、mc11 1.54
- lcgproof: noswot 0.75、ns1208400 1.10、mas74 1.13、mas76 1.81

読み:
- どの比も 95% 区間が 1 をまたいでいて、速くなったとも遅くなったとも言えません。
- 同じ mas76 が、P58 (60 秒) では 0.61、lcgproof (300 秒) では 1.81 と、向きが逆に出ています。4T の揺れが、効いた分より大きいと見ています。
- 効いた回が少ないので、全体の比 (0.976 と 1.022) は効いた分ではなく、主に 4T の揺れです。
- 判断: GSHARE f は既定にしません。利用者がそう決めました (2026-12-13)。試作のコード (`ENOMOTO_MIP_GSHARE=f`) は残します。
