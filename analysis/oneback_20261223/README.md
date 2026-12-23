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
