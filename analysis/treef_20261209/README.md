# TREEEFF の f の確かめ (P58 の 1T・4T と、木の中の再スタートが起きる問題) (2026-12-09、FinV)

f は、ガード `R` が見る再スタートの費用を、根のやり直し + r × 木の全体の秒の見込みにする試作 (既定は切)。
背景は analysis/wachrst_20261209/README.md (wachplan の揺れは、木の中の再スタートが通った回の時間切れ)。

## 回し方

1. `git checkout` で分担表の build に合わせる。
2. ビルドしてから `pip install -e .` で入れる。
3. 分担ごとに次を回す。2 時間の窓 1 つずつで、止めても同じコマンドで続きから回る。

```
timeout 6900 python analysis/treef_20261209/run.py K analysis/treef_20261209/shards.json analysis/treef_20261209/res_sK.jsonl; pkill -f "run_miplib_benchmark.py --worker-ours"
```

| 分担 | 中身 | 回数 |
|---|---|---|
| 0 | P58 1T 種 1 | 116 |
| 1 | P58 1T 種 2 | 116 |
| 2 | P58 4T 種 1 | 116 |
| 3 | P58 4T 種 2 | 116 |
| 4 | 木の中の再スタートが起きる 6 問題、4T 300 秒、種 1・2 | 24 |

- 腕は `f` と `def` の 2 つ。どちらも 60 秒 (分担 4 は 300 秒)。
- 結果の `result.trstat` には、木の中の再スタートの判定 (`TRSTAT: due`) の行が入る。行末の `guard pass` は再スタートが通ったこと、`guard R` などは止めたことを表す。
