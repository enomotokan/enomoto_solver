# 今夜の既定 4 つを一つずつ戻す比べ (2026-12-23、HEAD5 の依頼、作業表は GU3W)

前の比べ tonight4_20261223 では、4 つを全部戻した形に比べて、先端の既定が 1T で 1.022 [0.997, 1.051] と遅い側に寄った。
動いた 30 問に限ると 1.049 [1.000, 1.104] だった。比は post / pre で、1 より大きいと既定が遅い。
損の大きい問題は mc11 1.51、timtab1 1.36、mik-250-20-75-4 1.32、swath1 1.22、eil33-2 1.21。
どの既定が効いているかを分けるため、1 つずつ戻す。

## 作業表 (gen.py で作る)

- 問題: tonight4 の 1T で「動いた」30 問 (ana.py の定義と同じ。両方時間切れの組は外す)。
- 種 1・2、300 秒、1T。各表 120 本 (60 組)。
- 各表の 2 本は、post (環境変数なし、札 ob{x}_post) と、その 1 つだけを戻した形 (札 ob{x}_pre)。同じ (問題, 種) の 2 本を続けて回す。
- 1 表の見込みは約 1.1 時間 (tonight4 の 1T の秒から)。

| 表 | 戻す環境変数 | 既定の担当 | 回す台 |
|---|---|---|---|
| p | ENOMOTO_MIP_PLSB=gxu | Ewwj | SBQUOT |
| h | ENOMOTO_MIP_RHDIVE=o | GZRx | FVQq |
| w | ENOMOTO_MIP_RR2FIX=0 | GcYE | GU3W |
| b | ENOMOTO_MIP_PRBSIMPLE=fcn + ENOMOTO_MIP_IBYLD=0 | Eug | H7if |

post は 4 台で重なる。台どうしの揺れの見積もりに使う。

## 回し方 (版は 80512c86df)

```
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
git worktree add /home/user/es_tonight 80512c86df   # 既にあれば不要
cd /home/user/es_tonight && cargo build --release && cp target/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
cd /home/user/enomoto_solver/analysis/dynparam_20261223
OPENBLAS_NUM_THREADS=1 python3 run_dc.py ../oneback_20261223/jobs_{x}.json ../oneback_20261223/res_{x}_{台}.jsonl /home/user/es_tonight
```

- run_dc.py は ENOMOTO_ の環境変数を落とし、作業表の環境変数だけを付ける。続きから回せる。
- バックグラウンドの 2 時間の枠で止まったら、同じ命令で続きから回す。
- 計測中は、同じ台でビルド・テスト・push をしない。drop_caches はしない。

## 集計

`python3 ana.py res_*.jsonl`。表ごとに post / 戻し の比 (そのまま・道筋が同じ組を 1・95% 区間) を出し、問題ごとの比を 4 つ全部を戻した n4 と並べる。

## 結果 (1T は 4 表とも 60 組、比は post / 戻し。summary.txt)

| 表 | 戻すもの | 1T そのまま | 道筋が同じ組を 1 | 同じ道筋の組 |
|---|---|---|---|---|
| p | PLSB=gxu | 1.011 [0.960, 1.065] | 1.013 | 12/60 |
| h | RHDIVE=o | 1.010 [0.993, 1.036] | 1.013 | 49/60 |
| w | RR2FIX=0 | 1.008 [0.981, 1.042] | 1.003 | 48/60 |
| b | PRBSIMPLE=fcn + IBYLD=0 | 1.012 [0.993, 1.034] (種 1〜4、86 組) | 1.013 | 42/86 |
| b (4T、FKBv) | 同上 | 0.976 [0.939, 1.017] | 0.973 | 8/60 |

- 解けた数はどの表も同じ。目的値の食い違いはない。
- どの表も一つだけでは 2% の遅れを説明しない。4 つとも 1.01 前後で遅い側に寄り、合わさって tonight4 の 1.022 になる形。
- 表 b は 4T では逆に速い側 (0.976)。

### 損の大きい問題の行き先 (問題ごとの比、n4 は 4 つ全部を戻した tonight4)

| 問題 | n4 | p | h | w | b | 元 |
|---|---|---|---|---|---|---|
| mc11 | 1.51 | 1.58 | 1.01 | 1.08 | 1.41 | PLSB と PRBSIMPLE fn |
| timtab1 | 1.36 | 0.96 | 1.38 | 0.95 | 1.55 | RHDIVE と PRBSIMPLE fn |
| mik-250-20-75-4 | 1.32 | 1.05 | 1.01 | 1.40 | 1.01 | RR2FIX |
| swath1 | 1.22 | 0.96 | 1.00 | 1.17 | 1.17 | RR2FIX と表 b (道筋の揺れが大きい) |
| eil33-2 | 1.21 | 1.27 | 0.98 | 0.98 | 0.94 | PLSB |
| neos5 | 1.20 | 1.34 | 1.01 | 0.95 | 1.03 | PLSB |

- PLSB は得も大きい: noswot 0.66、pk1 0.86、mas76 0.87、rout 0.88。

## 表 b を PRBSIMPLE と IBYLD に分ける (GU3W、5 問 × 種 1〜3 × 4 腕、summary_bsplit.txt)

比は 腕 / post で、1 より小さいと戻した腕が速い。

| 問題 | fcn だけ | ib0 だけ | 両方 |
|---|---|---|---|
| mc11 | 0.79 | 1.00 | 0.79 |
| timtab1 | 0.81 | 0.99 | 0.74 |
| swath1 | 0.84 | 0.83 | 0.80 |
| noswot | 0.94 | 0.98 | 0.90 |
| neos-911970 | 1.17 | 0.80 | 1.20 |
| 5 問の相乗平均 | 0.900 | 0.918 | 0.872 |

- PRBSIMPLE=fcn にすると、IBYLD の値によらず道筋はノード数まで同じ (fcn と both のノード数が全組で一致)。IBYLD fnhc は fn の側でだけ効く。
- mc11・timtab1・noswot の損は PRBSIMPLE fn から来る。IBYLD=0 だけでは mc11・noswot は道筋が変わらない。
- neos-911970 の得は fn から来る (fcn にすると 1.17 で遅い)。そのうえで、IBYLD=0 (fn は残す) だと 0.80 でさらに速い。
- 「得を残して損だけ外す」形を 1 つのスイッチで作ることは、この 5 問ではできない (fn の損と得が同じスイッチ)。
  IBYLD=0 (fn を残す) は 5 問で 0.918、損になる問題はない。ただし、選んだ 5 問での値なので、P58 で確かめる必要がある。

## 記録

- GU3W の台は 19:26 UTC ごろに再起動した (uptime から)。表 w の種 1 が済んだ 19:10 と、表 b を分ける表を始めた 19:29 の間で、失った結果はない。
- 台の速さは違う (H7if の台は同じ道筋の mc11 種 1 が 52.7 秒、GU3W は 85〜113 秒)。比は同じ台の組どうしなので、そのまま使える。
- 1T の秒は、同じ道筋でも 1 割から 2 割揺れる (mc11 種 1、同じ 6159 ノードで 85.3 秒と 100.9 秒)。
