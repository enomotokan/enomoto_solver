# ROWFOLD: 行だけの色分けで畳んだ問題で FJ・Local-MIP を回し、対称な形の解を作る (2026-12-11、試作、既定は切)

HEAD5 の依頼 (利用者の承認)。印は `ENOMOTO_MIP_ROWFOLD` (既定は切)。結果と評価はこのあと書き足す。

## 1. 形 (src/mip/rowfold.rs)

- 初めの色に費用を入れない行だけの色分け (src/simplex/lp_fold.rs の Fold::build、reflect あり) で列・行を畳む。持ち上げ x_w = δ_w + λ_w z_Q の解は元の問題で実行可能 (制限なので上界)。畳んだ目的は λ で重みを付けた費用の和。
- 整数の組は「和」の形 (sum): 組の和を 1 つの整数の変数にする。持ち上げは、和を固定し本当の費用で解く小さなサブ MIP (fiber、SUBMIP_DEPTH=1 の別スレッド)。
  - 比べた形: eq (組の全員が同じ値。割当の行で畳んだ MIP が実行不能になりやすい)、tu (段 3 の TU 判定。0-1 の問題ではほとんど畳めない)。
- 組み込み (利用者の指示): FJ・Local-MIP が解を出せなかったとき (閾値なし) だけ、
  1. 行だけで畳み、
  2. 畳んだ問題に軽い前処理をかけ (FJ_P3 と同じ `fj_p3_problem`: presolve_mip を fj_p3_force で、列は残す)、
  3. 同じ時間枠の式で FJ・Local-MIP を回し、
  4. 良い順に 3 つまで前処理を戻し・持ち上げて元の問題で確かめ、木の受け入れ (try_incumbent、印 "ROWFOLD fj") に渡す。
  - 4T: FJ・LM のスレッドの中。1T: FJ・LM の後、同じ持ち分で。
- 値の文字: `1` など = 上の形、`m` = 前の形 (根の LP の前に畳んだ MIP をサブ MIP で解く、比べ用)、`c` = 数えるだけ (eq・tu の形で畳んで NotSolved で終わる)、`v` = tu の詳しいログ。

## 2. 数え上げ (count.py → c240.jsonl、summ_count.py → c240_summ.json)

240 問 (analysis/rowsymh_20261210/probs240.txt)、1T、種 1、`ENOMOTO_MIP_ROWFOLD=c`、`ENOMOTO_MIP_ROWSYMH=d`。

- 行だけの eq 形で畳める (列が減る) 問題: 157 問。列が 0.9 倍以下 144、0.7 倍以下 103、0.5 倍以下 69。
- tu 形で畳める: 26 問。
- ROWSYMH の G_row の動く列 > G の動く列 (前処理の後): 50 問 (依頼の 51 問との違いは、成分分解の入れ子の回の行を拾わないため)。そのうち行だけで畳める 35 問。
- 粗さ: 色分けは G_row の軌道より粗いか同じ (例: neos-1171737 は 2340 → 78 で G_row の軌道 78、chromaticindex512-7 は 36864 → 9210 で軌道の数と同じ、nursesched-sprint02 は最大の組 40 に対し軌道の最大 4、physiciansched3-3 は 182 に対し 16)。

## 3. 計測の段取り (plan.py → shards.json、run.py)

- primalset 56 問: 4T、種 1〜3、600 秒、腕 def・rf。
- 狙い 40 問 (G_row > G かつ畳める 35 問 + satellites2-40・satellites2-60-fs・square41・square47・physiciansched3-3・nursesched の 2 問): 1T と、primalset に入っていないものは 4T も、種 1〜3、600 秒、腕 def・rf。
- P58: 1T・4T、種 1・2、60 秒、腕 def・rf (害の確かめ)。
- build bc1c78b61 (src は 1363c1c7c と sublcg.rs の 1 行だけ違う)。8 分担、見積り (上限で頭打ちとして) 合計 128 時間、1 分担 16 時間ほど (速く解ける問題が多いので実際は短い)。

### 段 A (ふるい、HEAD5 12-11: 台が足りないので 2 段に)

狙いの 40 問 × 4T × 種 1 × {def, rf}、600 秒 (80 回)。`shards_a.json` (plan.py の第 3 引数 a、見積りは rel240c の def_t4 の時間)、2 分担 (各 4.2 時間ほど): 分担 0 は Gzru、分担 1 は G6Uy。結果は res_a<番号>.jsonl。
段 A で最初の解が出た・主ギャップがはっきり縮んだ問題があれば、段 B (本計測: 1T・種 1〜3・primalset 56 問・P58 の害の確かめ、shards.json) に広げる。段 B では P58 での害 (畳む手間、FJ が失敗したときに毎回畳むこと) をよく見る。

手伝いの台での回し方 (段 A は run.py の第 2 引数に shards_a.json):

```
git fetch origin ccr-1beed81b-ex0uhq && git checkout <build 以降で src が同じ版>
CARGO_INCREMENTAL=0 RUSTFLAGS="-L /usr/local/lib -lpython3.13" pip install -q -e .
OPENBLAS_NUM_THREADS=1 python analysis/rowfold_20261211/run.py <分担の番号>   # 止まったら同じコマンドで続きから
```

結果は `analysis/rowfold_20261211/res_s<番号>.jsonl` (logs/ はコミットしない)。集計は `python analysis/primalset_20261211/summ.py res_s*.jsonl --tl 600 --base def_t4`。
