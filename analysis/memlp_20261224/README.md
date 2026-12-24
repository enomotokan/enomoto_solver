# MEMLP: LP を 1 回解くたびの準備と後始末 (2026-12-24、HEAD5 の依頼)

SUBCOMPACT が見つけた「LP を 1 回解くたびに長さ n_total の配列を確保して端から埋める」重さを減らす。

## 0. いまの結論 (途中: 時間の数えまで。直しはまだ)

- **準備 + 後始末は、P58 (1T・30 秒・種 1) で秒の和の 4.2% (準備 2.96%・後始末 1.26%)、列の多い 10 問 (60 秒、turia は 120 秒) で 1.8%。** これが直しの得の上限。
- 割合が大きいのは列の多い問題でなく、**小さい LP を何千〜何万本も解く問題**: drayage-25-23 16%・blend2 14%・nu25-pr12 12%・neos5 11%・binkar10_1 10%。
  列の多い問題は 1 本は重い (nw04 13〜40 ms・turia 38 ms・rail507 29 ms) が、本数が少ないか、LP の外の時間が大きい。
- 1 か所に偏らない。P58 で大きい順に outside (呼び出しの側、nb_hint など) 0.54%・w_d 0.51%・s_price 0.45%・setup1 0.39%・finish 0.37%・s_xb 0.33%。
- 別の種類の重さ: 打ち切り検査 `lower_bound_from_basis` (主ループの中で全部の列と非零を走査) は neos-1171737 5.2%・neos-911970 2.6%・bppc4-08 2.1%。
  s_rest (DSE の重みの作り直しを含む区間) は neos-933966 3.9%・physiciansched6-2 3.3%。

## 1. 数え方

- 道具: 既存の区間計時 `ENOMOTO_MIP_XPROF=1` と `ENOMOTO_MIP_DYNCOUNT=1` (LP の本数)。ソースは変えていない。作業表 `jobs_xprof_*.json`、結果 `res_xprof_*.jsonl`、
  集計 `xprof_ana.py`。1 本ずつ直列。使った `_core` は f09137639 の src を build したもの。
- LP の準備の区間ごとの中身: s_cost (費用の写し)、s_delta・s_cache (列の境界の表)、s_crash、w_d (被約費用、全部の非零)、setup1 (段階の境界の表)、s_alloc (作業配列)、
  s_price (PRICE の行列の組み直し)、s_xb (x_B の計算し直し)、s_fresh_d。後始末: finish・pol_*・polish・duals・impl_drop・wrapper・after。
- **偏り**: 計時の印そのものの負担で、小さい LP の問題の割合は多めに出る。印の有無で秒を比べると misc07 +9%・noswot +3%・mas76 +9%
  (各 2 回ずつ、揺れを含む。`res_xprof_overhead.jsonl`)。polish はピボットの反復も含む。
- 時間切れの問題は 30 秒までの割合 (根の処理に寄る)。長く回すと木の LP が増えて割合は変わりうる。
- サブ MIP の LP も入っている見込み (air05 はサブ MIP の反復の和 27049、全体 30046)。主単体法・内点法など、この関数を通らない LP の準備は入っていない。
- 別スレッドの漏れ: 入れ子の RENS は別スレッドで走り、XPROF に入らない恐れがある (SUBCOMPACT の知らせ)。全スレッドの LP の秒を足す DYNCOUNT の `lp_us` と
  比べると、68 問の和は XPROF 315.9 秒・DYNCOUNT 311.3 秒で、DYNCOUNT の方が全体の 5% を超えて大きい問題はなかった。今回の割合に大きな漏れはない。
- 長さ n・m・非零ごとの要素の数の診断 (HEAD5 の 1) の形) はまだ作っていない。

## 2. 列の多い 10 問

| 問題 | 秒 | LP 本数 | 準備 % | 後始末 % | 準備+後始末 % | 分解 % | s_rest % | 主ループ % | bound % | 1 本の準備+後始末 ms | 準備+後始末の大きい順 (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| neos-1171737 | 60.0 | 2489 | 2.7 | 2.8 | 5.5 | 4.2 | 1.4 | 64.0 | 5.2 | 1.321 | polish 1.4 s_price 0.5 outside 0.4 w_d 0.4 finish 0.4 |
| nw04 | 34.9 | 78 | 2.6 | 0.2 | 2.8 | 0.0 | 0.0 | 1.8 | 0.1 | 12.392 | s_price 0.7 setup1 0.5 w_d 0.4 outside 0.3 s_cache 0.2 |
| neos-933966 | 60.0 | 439 | 1.8 | 0.9 | 2.7 | 1.6 | 3.9 | 22.8 | 0.7 | 3.697 | setup1 0.4 polish 0.4 w_d 0.2 s_cache 0.2 finish 0.2 |
| 30n20b8 | 60.0 | 421 | 1.4 | 0.8 | 2.2 | 1.4 | 0.5 | 24.2 | 1.5 | 3.203 | polish 0.4 setup1 0.3 w_d 0.2 outside 0.2 s_price 0.2 |
| neos-4413714-turia | 120.2 | 66 | 1.2 | 0.7 | 1.9 | 0.2 | 0.0 | 12.3 | 0.2 | 34.568 | polish 0.5 s_price 0.3 setup1 0.3 s_cache 0.1 finish 0.1 |
| air05 | 60.0 | 1284 | 1.3 | 0.3 | 1.5 | 0.4 | 0.0 | 4.8 | 0.0 | 0.722 | w_d 0.3 s_price 0.2 outside 0.2 setup1 0.2 finish 0.1 |
| physiciansched6-2 | 50.3 | 59 | 0.3 | 0.1 | 0.5 | 0.8 | 3.3 | 14.5 | 0.0 | 4.080 | s_price 0.1 finish 0.1 setup1 0.0 s_xb 0.0 outside 0.0 |
| rail507 | 60.3 | 9 | 0.2 | 0.2 | 0.4 | 0.0 | 0.0 | 3.9 | 0.0 | 29.100 | polish 0.1 s_price 0.1 setup1 0.1 s_cache 0.0 w_d 0.0 |
| fast0507 | 60.5 | 9 | 0.2 | 0.2 | 0.4 | 0.0 | 0.0 | 4.4 | 0.0 | 24.556 | polish 0.1 s_price 0.1 setup1 0.0 s_cache 0.0 w_d 0.0 |
| supportcase10 | 60.0 | 1 | 0.1 | 0.0 | 0.1 | 0.0 | 0.0 | 50.7 | 0.0 | 32.000 | s_price 0.0 s_fresh_d 0.0 s_cache 0.0 s_xb 0.0 setup1 0.0 |
準備: 全問の秒の和の 1.13%、問題ごとの割合の平均 1.17%
後始末: 全問の秒の和の 0.66%、問題ごとの割合の平均 0.63%
分解: 全問の秒の和の 0.84%、問題ごとの割合の平均 0.87%
s_rest: 全問の秒の和の 0.83%、問題ごとの割合の平均 0.92%
主ループ: 全問の秒の和の 20.40%、問題ごとの割合の平均 20.36%
bound: 全問の秒の和の 0.74%、問題ごとの割合の平均 0.76%
場所ごと (秒の和の %): polish 0.34 s_price 0.23 setup1 0.22 w_d 0.16 outside 0.13 finish 0.12 s_cache 0.11 s_xb 0.10 s_fresh_d 0.07 pol_d 0.06 pol_xb 0.04 duals 0.04 s_alloc 0.03 pol_cost 0.03 s_delta 0.03 s_crash 0.02 impl_drop 0.02 s_cost 0.01 s_warm 0.01 s_pre_xb 0.01 after 0.00 wrapper 0.00

## 3. P58

| 問題 | 秒 | LP 本数 | 準備 % | 後始末 % | 準備+後始末 % | 分解 % | s_rest % | 主ループ % | bound % | 1 本の準備+後始末 ms | 準備+後始末の大きい順 (%) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| drayage-25-23 | 3.5 | 768 | 6.9 | 9.3 | 16.2 | 2.2 | 0.7 | 17.0 | 1.0 | 0.745 | polish 6.6 setup1 1.5 w_d 1.2 finish 1.1 outside 0.8 |
| blend2 | 1.2 | 4338 | 9.8 | 3.8 | 13.5 | 3.8 | 0.8 | 12.5 | 0.2 | 0.039 | setup1 1.7 w_d 1.7 outside 1.5 finish 1.4 s_xb 1.1 |
| nu25-pr12 | 7.9 | 2054 | 8.6 | 3.0 | 11.6 | 5.2 | 0.5 | 14.6 | 0.1 | 0.445 | w_d 1.8 setup1 1.6 finish 1.4 s_xb 1.1 outside 1.0 |
| neos5 | 30.0 | 57592 | 8.0 | 3.1 | 11.1 | 7.3 | 0.7 | 25.8 | 0.6 | 0.058 | outside 1.9 s_price 1.4 w_d 1.3 s_xb 0.9 finish 0.8 |
| binkar10_1 | 19.5 | 7828 | 7.6 | 2.2 | 9.9 | 4.8 | 0.8 | 20.7 | 0.4 | 0.246 | w_d 1.4 setup1 1.3 outside 1.1 s_xb 0.9 finish 0.9 |
| noswot | 23.3 | 22694 | 5.1 | 4.3 | 9.5 | 3.9 | 0.6 | 24.4 | 0.7 | 0.098 | polish 1.4 outside 0.9 finish 0.9 setup1 0.7 w_d 0.7 |
| neos-911970 | 30.0 | 14301 | 5.3 | 3.8 | 9.1 | 3.3 | 0.4 | 35.5 | 2.6 | 0.192 | polish 1.4 w_d 1.1 outside 0.8 setup1 0.8 finish 0.8 |
| assign1-5-8 | 30.0 | 32728 | 6.7 | 2.3 | 9.0 | 5.7 | 0.6 | 26.6 | 0.6 | 0.083 | outside 1.3 w_d 1.2 s_xb 0.9 setup1 0.8 finish 0.8 |
| mc11 | 30.0 | 3354 | 6.1 | 2.9 | 9.0 | 7.3 | 1.1 | 18.6 | 0.5 | 0.805 | finish 1.2 w_d 1.1 setup1 1.0 s_xb 0.9 outside 0.9 |
| misc07 | 6.6 | 4825 | 6.4 | 2.5 | 8.8 | 4.3 | 0.5 | 23.7 | 0.2 | 0.122 | s_price 1.5 outside 1.3 w_d 1.1 polish 0.8 setup1 0.6 |
| mas76 | 30.0 | 61229 | 6.5 | 2.0 | 8.6 | 2.5 | 0.5 | 12.8 | 0.1 | 0.042 | s_price 1.3 outside 1.2 w_d 1.2 finish 0.7 setup1 0.7 |
| mas74 | 30.0 | 58252 | 5.8 | 1.8 | 7.6 | 1.8 | 0.4 | 9.4 | 0.1 | 0.039 | outside 1.1 w_d 1.1 s_price 1.1 finish 0.6 setup1 0.6 |
| bppc4-08 | 30.0 | 9006 | 4.2 | 3.3 | 7.5 | 3.0 | 0.2 | 46.2 | 2.1 | 0.250 | polish 1.4 w_d 1.0 setup1 0.7 outside 0.7 finish 0.6 |
| pk1 | 30.0 | 52883 | 5.4 | 2.1 | 7.4 | 3.8 | 0.5 | 16.1 | 0.1 | 0.042 | outside 1.2 w_d 0.8 finish 0.7 setup1 0.6 s_xb 0.6 |
| drayage-100-23 | 1.2 | 183 | 4.1 | 3.2 | 7.3 | 0.8 | 0.7 | 7.8 | 0.0 | 0.468 | polish 1.4 setup1 0.8 s_price 0.6 finish 0.6 w_d 0.5 |
| gen-ip002 | 30.0 | 61110 | 5.2 | 1.9 | 7.2 | 1.8 | 0.5 | 7.6 | 0.0 | 0.035 | outside 1.5 w_d 0.8 finish 0.6 s_xb 0.6 impl_drop 0.6 |
| gen-ip054 | 30.0 | 91603 | 5.1 | 2.0 | 7.1 | 3.1 | 0.5 | 7.5 | 0.0 | 0.023 | outside 1.1 w_d 0.7 finish 0.6 impl_drop 0.6 s_price 0.6 |
| gr4x6 | 0.0 | 29 | 1.7 | 5.0 | 6.7 | 1.2 | 0.2 | 3.7 | 0.0 | 0.110 | polish 4.4 outside 0.4 w_d 0.2 setup1 0.2 s_xb 0.2 |
| mik-250-20-75-4 | 25.4 | 20081 | 4.7 | 1.2 | 5.9 | 3.2 | 0.6 | 10.0 | 0.2 | 0.075 | outside 0.9 s_price 0.9 w_d 0.8 setup1 0.5 s_xb 0.5 |
| p0201 | 2.0 | 1657 | 3.7 | 2.1 | 5.7 | 3.1 | 0.3 | 19.1 | 0.1 | 0.071 | outside 0.8 w_d 0.6 polish 0.6 finish 0.6 s_price 0.5 |
| neos-3083819-nubu | 12.9 | 3593 | 4.4 | 1.2 | 5.6 | 1.4 | 0.2 | 8.2 | 0.1 | 0.201 | w_d 1.0 setup1 0.8 outside 0.7 s_price 0.5 finish 0.5 |
| p200x1188c | 3.0 | 310 | 3.6 | 1.8 | 5.4 | 3.4 | 0.7 | 14.4 | 0.4 | 0.531 | polish 0.7 setup1 0.6 s_price 0.6 w_d 0.6 finish 0.4 |
| graph20-20-1rand | 2.3 | 303 | 2.6 | 2.5 | 5.1 | 2.7 | 0.2 | 10.7 | 0.4 | 0.381 | polish 1.0 setup1 0.5 finish 0.5 w_d 0.4 outside 0.3 |
| neos-960392 | 0.9 | 4 | 3.4 | 1.7 | 5.1 | 0.2 | 0.1 | 13.5 | 0.0 | 11.050 | s_price 1.7 polish 0.9 setup1 0.6 s_cache 0.3 finish 0.2 |
| qiu | 30.0 | 3969 | 3.0 | 1.3 | 4.3 | 5.9 | 0.2 | 40.7 | 1.2 | 0.325 | outside 0.4 w_d 0.4 s_xb 0.4 setup1 0.4 finish 0.3 |
| timtab1 | 30.0 | 8066 | 3.0 | 1.1 | 4.1 | 1.9 | 0.4 | 9.7 | 0.1 | 0.153 | outside 0.5 setup1 0.5 w_d 0.4 finish 0.4 s_xb 0.4 |
| fiber | 3.2 | 1153 | 3.1 | 0.9 | 4.0 | 1.1 | 0.2 | 4.8 | 0.0 | 0.110 | setup1 0.6 w_d 0.6 finish 0.5 s_price 0.4 outside 0.4 |
| rout | 18.2 | 4455 | 2.3 | 1.4 | 3.6 | 1.6 | 0.2 | 14.4 | 0.6 | 0.148 | polish 0.4 w_d 0.4 s_price 0.4 outside 0.3 setup1 0.3 |
| neos17 | 18.4 | 3604 | 2.7 | 0.8 | 3.4 | 2.5 | 0.2 | 10.9 | 0.1 | 0.175 | outside 0.5 w_d 0.4 setup1 0.4 s_price 0.3 finish 0.3 |
| eil33-2 | 30.0 | 1917 | 2.8 | 0.5 | 3.3 | 0.2 | 0.1 | 15.6 | 0.0 | 0.510 | w_d 0.7 s_price 0.6 outside 0.5 setup1 0.4 finish 0.3 |
| neos-1456979 | 30.0 | 643 | 1.4 | 1.5 | 2.9 | 1.0 | 0.1 | 10.5 | 0.4 | 1.344 | polish 0.9 setup1 0.2 w_d 0.2 outside 0.2 finish 0.2 |
| neos-860300 | 30.0 | 1183 | 2.1 | 0.5 | 2.6 | 1.1 | 0.1 | 7.9 | 0.0 | 0.658 | s_price 0.9 outside 0.5 w_d 0.3 polish 0.3 setup1 0.1 |
| neos-827175 | 10.2 | 14 | 1.5 | 0.6 | 2.1 | 2.0 | 2.3 | 9.4 | 0.0 | 15.636 | s_price 0.4 setup1 0.3 finish 0.2 polish 0.2 w_d 0.1 |
| dcmulti | 5.1 | 665 | 1.5 | 0.5 | 2.0 | 0.9 | 0.1 | 17.1 | 0.1 | 0.152 | outside 0.3 w_d 0.3 finish 0.2 setup1 0.2 s_price 0.2 |
| sp150x300d | 0.6 | 51 | 1.1 | 0.8 | 2.0 | 0.8 | 0.9 | 3.1 | 0.1 | 0.229 | polish 0.3 s_price 0.2 setup1 0.2 finish 0.2 w_d 0.1 |
| nw04 | 30.1 | 13 | 1.5 | 0.2 | 1.7 | 0.0 | 0.0 | 2.3 | 0.0 | 40.331 | s_price 0.5 setup1 0.3 w_d 0.2 s_cache 0.2 outside 0.1 |
| supportcase26 | 30.0 | 2613 | 1.1 | 0.5 | 1.6 | 0.6 | 0.3 | 2.1 | 0.0 | 0.185 | outside 0.2 setup1 0.2 finish 0.2 polish 0.1 w_d 0.1 |
| gt2 | 0.1 | 32 | 1.1 | 0.3 | 1.4 | 1.1 | 0.1 | 2.0 | 0.0 | 0.056 | s_price 0.3 w_d 0.2 setup1 0.2 outside 0.2 s_xb 0.1 |
| 10teams | 6.7 | 295 | 0.9 | 0.5 | 1.4 | 0.7 | 0.2 | 20.8 | 0.7 | 0.308 | polish 0.2 w_d 0.2 s_price 0.1 outside 0.1 setup1 0.1 |
| qnet1 | 13.1 | 973 | 1.0 | 0.3 | 1.3 | 0.8 | 0.1 | 4.3 | 0.0 | 0.177 | w_d 0.2 setup1 0.2 s_price 0.2 finish 0.1 outside 0.1 |
| beavma | 1.3 | 166 | 0.8 | 0.3 | 1.1 | 0.5 | 0.8 | 2.3 | 0.0 | 0.090 | finish 0.1 setup1 0.1 s_price 0.1 outside 0.1 w_d 0.1 |
| h80x6320d | 30.0 | 429 | 0.8 | 0.1 | 0.9 | 0.4 | 0.1 | 2.6 | 0.0 | 0.645 | s_price 0.2 setup1 0.1 w_d 0.1 outside 0.1 finish 0.1 |
| exp-1-500-5-5 | 14.4 | 461 | 0.7 | 0.2 | 0.9 | 1.1 | 0.0 | 5.9 | 0.1 | 0.271 | w_d 0.1 outside 0.1 s_xb 0.1 s_price 0.1 setup1 0.1 |
| khb05250 | 3.1 | 130 | 0.6 | 0.2 | 0.8 | 0.3 | 0.1 | 2.9 | 0.0 | 0.199 | setup1 0.1 w_d 0.1 s_price 0.1 outside 0.1 s_xb 0.1 |
| 30n20b8 | 30.0 | 40 | 0.5 | 0.1 | 0.7 | 0.8 | 0.5 | 8.6 | 0.0 | 5.105 | setup1 0.1 s_price 0.1 w_d 0.1 s_cache 0.1 finish 0.1 |
| neos8 | 7.2 | 6 | 0.2 | 0.1 | 0.3 | 0.1 | 0.0 | 0.1 | 0.0 | 3.783 | setup1 0.0 s_price 0.0 s_cache 0.0 s_xb 0.0 polish 0.0 |
| blp-ar98 | 30.0 | 7 | 0.2 | 0.0 | 0.2 | 0.0 | 0.0 | 0.8 | 0.0 | 7.486 | s_price 0.1 outside 0.0 w_d 0.0 setup1 0.0 finish 0.0 |
| ns1116954 | 30.1 | 1 | 0.1 | 0.0 | 0.2 | 0.1 | 0.0 | 44.3 | 0.0 | 46.200 | s_price 0.1 s_fresh_d 0.0 setup1 0.0 s_xb 0.0 s_cache 0.0 |
| roll3000 | 30.0 | 29 | 0.1 | 0.0 | 0.1 | 0.2 | 0.0 | 1.4 | 0.0 | 1.541 | s_price 0.1 outside 0.0 polish 0.0 w_d 0.0 finish 0.0 |
| physiciansched6-2 | 30.1 | 9 | 0.1 | 0.0 | 0.1 | 0.3 | 1.6 | 11.0 | 0.0 | 4.344 | s_price 0.0 finish 0.0 setup1 0.0 polish 0.0 s_xb 0.0 |
| air03 | 5.0 | 1 | 0.1 | 0.1 | 0.1 | 0.0 | 0.0 | 0.9 | 0.0 | 5.700 | polish 0.1 s_price 0.0 setup1 0.0 s_xb 0.0 s_cost 0.0 |
| mzzv42z | 30.0 | 6 | 0.1 | 0.0 | 0.1 | 0.1 | 0.0 | 9.3 | 0.0 | 4.950 | s_price 0.0 polish 0.0 pol_d 0.0 finish 0.0 outside 0.0 |
| cvs16r128-89 | 30.0 | 8 | 0.0 | 0.0 | 0.1 | 0.3 | 0.0 | 9.2 | 0.0 | 2.288 | s_price 0.0 polish 0.0 setup1 0.0 finish 0.0 s_xb 0.0 |
| ran14x18-disj-8 | 30.0 | 53 | 0.0 | 0.0 | 0.1 | 0.1 | 0.0 | 0.6 | 0.0 | 0.313 | s_price 0.0 outside 0.0 setup1 0.0 w_d 0.0 finish 0.0 |
| swath1 | 30.1 | 9 | 0.0 | 0.0 | 0.1 | 0.0 | 0.0 | 0.1 | 0.0 | 1.678 | s_price 0.0 setup1 0.0 w_d 0.0 outside 0.0 s_cache 0.0 |
| flugpl | 0.3 | 3 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.033 | outside 0.0 wrapper 0.0 w_d 0.0 setup1 0.0 s_xb 0.0 |
| hypothyroid-k1 | 1.6 | - | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | outside 0.0 wrapper 0.0 w_d 0.0 setup1 0.0 s_xb 0.0 |
| markshare_4_0 | 0.0 | - | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | wrapper 0.0 w_d 0.0 setup1 0.0 s_xb 0.0 s_warm 0.0 |
準備: 全問の秒の和の 2.96%、問題ごとの割合の平均 2.85%
後始末: 全問の秒の和の 1.26%、問題ごとの割合の平均 1.41%
分解: 全問の秒の和の 2.05%、問題ごとの割合の平均 1.84%
s_rest: 全問の秒の和の 0.35%、問題ごとの割合の平均 0.36%
主ループ: 全問の秒の和の 13.85%、問題ごとの割合の平均 11.76%
bound: 全問の秒の和の 0.30%、問題ごとの割合の平均 0.24%
場所ごと (秒の和の %): outside 0.54 w_d 0.51 s_price 0.45 setup1 0.39 finish 0.37 s_xb 0.33 polish 0.27 s_fresh_d 0.22 duals 0.21 impl_drop 0.19 s_cache 0.16 s_alloc 0.12 pol_d 0.07 s_warm 0.06 s_pre_xb 0.06 pol_xb 0.05 after 0.05 s_crash 0.05 s_delta 0.05 pol_cost 0.03 s_cost 0.02 wrapper 0.02
