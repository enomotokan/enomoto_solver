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

## 種を増やした比べ (FVQq、HEAD5 の依頼、2026-12-23)

「今の既定が種 1・2 でたまたま悪い道筋に入っている」のか「本当に遅くなった」のかを見分けるため、6 問 (timtab1・mc11・swath1・noswot・mik-250-20-75-4・eil33-2) を
種 3〜10 × 1T・300 秒で、先端 (`sd_post`、環境変数なし) と夜の 4 件を全部戻した形 (`sd_pre`、tonight4 の `pre_env.json` と同じ) の 2 腕を同じ台で続けて回した
(版 80512c86df、`jobs_seeds.json` → `res_seeds_FVQq.jsonl`、集計 `seeds_ana.py` → `seeds_ana.md`)。種 1・2 は tonight4 の `n4_pre`/`n4_post` を足した (計 10 種)。

| 問題 | 秒の比 post/pre (10 種) [95%] | ノードの比 | post が速い / 遅い (5% 超) | 種 1・2 だけの秒の比 |
|---|---|---|---|---|
| timtab1 | 0.814 [0.649, 1.038] | 0.819 | 8 / 1 | 1.356 |
| mc11 | 1.042 [0.859, 1.284] | 1.001 | 5 / 4 | 1.510 |
| swath1 | 1.288 [1.107, 1.511] | 1.297 | 0 / 6 | 1.224 |
| noswot | 0.957 [0.655, 1.458] | 0.938 | 7 / 3 | 1.060 |
| mik-250-20-75-4 | 1.174 [1.065, 1.289] | 1.413 | 1 / 8 | 1.323 |
| eil33-2 | 1.097 [1.010, 1.194] | 1.161 | 1 / 5 | 1.213 |

- 種の間のばらつき (秒 + 10 の幾何標準偏差) は両腕とも 1.17〜1.65 で、1 種・2 種の差ではほとんどの問題で向きが決まらない。
- timtab1 (種 1・2 では 1.356) は 10 種では post が 8 勝 1 敗で 0.814、mc11 (同 1.510) は 5 勝 4 敗で 1.042、noswot も 7 勝 3 敗で 0.957: 種 1・2 がたまたま悪い道筋だった。
- 遅いままなのは swath1 (6 敗 0 勝、1.288)・mik-250-20-75-4 (8 敗、1.174、ノード 1.41 倍)・eil33-2 (5 敗、1.097) の 3 問で、区間も 1 を越える。
  この 3 問だけ、4 件を 1 件ずつ戻した腕 (p・h・w・b) を種 3〜10 で足して切り分ける (b の中の fn と IBYLD の分けは GU3W に任せる)。
