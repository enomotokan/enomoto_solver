# bench_pos: 公開のベンチマーク (Mittelmann) と手元の結果を照らして、当方の位置を見積もる (2026-12-02、親の依頼・利用者の指示)

利用者の指示「比較で参考になりそうなものの調べを全て始める」の 1 つ。外部のサイトからは取るだけ (GET のみ。利用者や当方の情報は送っていない)。

## 1. 取ったもの (`raw/`、2026-12-02 10:19 UTC に取得)

- `bench.html`: https://plato.asu.edu/bench.html (目次)。
- `milp.html`: https://plato.asu.edu/ftp/milp.html (MILP Benchmark - MIPLIB2017、**2026-11-20 版**)。
- `milp_12threads.res`: 表 (https://plato.asu.edu/ftp/milp_tables/12threads.res)。列が 7 本 (HiGHS・SCIP-spx が 2 本ずつ) で、
  解けた数も milp.html の要約と一部合わない (古い回の列が残っていると見る)。**数字はソルバーごとの結果ファイルを正とする**。
- `modified.<ソルバー>.<スレッド>.7200s.res`: ソルバーごとの結果 (https://plato.asu.edu/ftp/milp_res12/)。問題ごとの双対・主の値、ノード数、秒、状態。
- 参考に取ったもの: `path.html`・`p_path.res` (やや病的な MILP 45 問、3 時間)、`infeas.html`・`infeasible.res` (実行不能の検出 32 問、1 時間、
  別の機械)、`mipfeas.html` (GAMS の MIPFEAS: 600 秒の primal integral、233 問、DGX Spark)。

## 2. Mittelmann の MILP ベンチマーク (2026-11-20 版)

- 問題: MIPLIB 2017 benchmark の 240 問。**SCIP で行・列をランダムに入れ替えて、軽い presolve をかけた版** (名前は `p_` 付き)。
- 機械: AMD Ryzen 9 5900X (12 コア、128 GB)。12 スレッド (SCIPCO は 10 スレッド)。上限 7200 秒。時間は経過秒。
- 物差し: 解けなかった問題は 7200 秒と数え、shift 10 秒の SGM。`pos.py` で出し直すと、表の値 (unscal・scaled・solved) に一致する。

| ソルバー | 版 (結果ファイルの @01) | スレッド | 解けた (240 問) | SGM (秒) | COPT 比 |
|---|---|---|---|---|---|
| COPT | COPT 9.0.0 | 12 | 225 | 71.4 | 1.00 |
| Optverse (OPTV) | optverse 2.0.1 | 12 | 210 | 173.3 | 2.43 |
| HiGHS | HiGHS 1.16.0 | 12 | 185 | 434.3 | 6.08 |
| SCIPCO (SCIP-conc、並列 SCIP) | SCIP 11.0.0 / SoPlex 8.0.3 | 10 | 160 | 586.1 | 8.21 |
| FiberSCIP (FSCIP) | FiberSCIP 11.0.0 / SoPlex 9.0.0 | 12 | 158 | 688.4 | 9.64 |
| SCIP | SCIP 10.0.0 / SoPlex 8.0.0 | (逐次) | 136 | 1002.9 | 14.04 |

問題ごとの時間は `raw/modified.*.res` にある (`pos.py` の `read_mitt()` で読む)。
参考: やや病的な 45 問 (3 時間) は COPT 41・OPTV 38・HiGHS 32・SCIP-conc 30・SCIP 20 問。実行不能の検出 32 問 (1 時間、Intel i7-11700K 8 コア) は
COPT 30・SCIPconc 26・HiGHS 25 問。MIPFEAS (600 秒の primal integral) は cuOpt 1.00・ReXi 1.17・商用の平均 1.30・SCIPConc 1.90・HiGHS 3.81・SCIP 6.77。

## 3. 照らし方 (`pos.py`、出力は `pos_now.txt`)

手元には 7200 秒の計測がなく、機械も違う。なので「手元の 600 秒の世界」にそろえて並べる。

1. **橋**: 手元の SCIP (vsscip_20261117、SCIP 10.0.2・逐次・600 秒・種 1) と手元の HiGHS (vshighs_20261117、HiGHS 1.15.1・4 スレッド・600 秒・種 1) を、
   Mittelmann の SCIP 10.0.0・HiGHS 1.16.0 と問題ごとに組にする (Mittelmann の 186 問 = analysis/cbcimpl_20261029/mitt_parts.json、240 問の部分集合)。
2. **係数 F** (Mittelmann の秒 / 手元の秒) を 2 通りで出す。
   - 比の幾何平均: 両方で解けて、手元が 1 秒以上の問題で取る。易しい問題に偏る。
   - SGM 合わせ: 橋のソルバー自身で、Mittelmann の秒を F で割って 600 秒で打ち切った SGM が、手元の SGM に一致する F。

   どちらの F にも、機械の速さ・版・スレッド・問題の加工の違いがまとめて入る。
3. **並び**: Mittelmann の各ソルバーの秒を F で割り、600 秒で打ち切る。それを当方の手元の行と同じ問題の集合に並べ、解けた数と SGM (shift 10) を比べる。

| 橋 | 共通に解けた問題 | F (比の幾何平均、四分位) | F (SGM 合わせ) | その F での橋どうしの解けた数 (Mittelmann / 手元) |
|---|---|---|---|---|
| SCIP | 66 問 | 0.76 (0.55 / 0.76 / 0.95) | 0.79 | 74 / 70 |
| HiGHS | 81 問 | 0.51 (0.31 / 0.47 / 0.73) | 0.35 | 91 / 84 |

- **SCIP の橋を主に使う。** どちらも逐次で、版も近い (10.0.0 と 10.0.2)。2 つの F がほぼ同じで、自分自身とも合う。
  F ≈ 0.8 は、Mittelmann の機械 (Ryzen 9 5900X) が手元のクラウドの Xeon (2.1〜2.3 GHz) より約 1.3 倍速い、と読める。
- HiGHS の橋は自分自身と合わない (比の F 0.51 と SGM 合わせの F 0.35 が離れる)。1.16.0 と 1.15.1 の版の差、12 スレッドと 4 スレッドの差が入っていると見る。
  HiGHS の橋で出した比は、当方を良く見せる側に振れる。

## 4. 見積り (Mittelmann の 186 問、手元の 600 秒相当、SCIP の橋 F = 0.79)

final_20261118 の既定 (0.1.9 系、2026-11-18) の行。

| | 解けた (186 問) | SGM (秒) | COPT 比 |
|---|---|---|---|
| Mittelmann COPT (12 スレッド) | 160 | 49.8 | 1.00 |
| Mittelmann Optverse (12) | 131 | 93.3 | 1.87 |
| Mittelmann HiGHS 1.16 (12) | 111 | 166.7 | 3.35 |
| Mittelmann SCIPCO (10) | 94 | 172.7 | 3.47 |
| **当方 4 スレッド (final_t4)** | **88** | **187.6** | **3.77** |
| Mittelmann FiberSCIP (12) | 87 | 191.5 | 3.85 |
| 手元 HiGHS 1.15.1 (4) | 84 | 240.1 | 4.82 |
| **当方 1 スレッド (final_t1)** | **69** | **243.5** | **4.89** |
| 手元 SCIP 10.0.2 (逐次) | 70 | 243.2 | 4.88 |
| Mittelmann SCIP 10.0.0 (逐次) | 74 | 243.2 | 4.88 |

当方 / 各ソルバーの SGM の比 (1 より大は当方が遅い):

| | COPT | Optverse | HiGHS 1.16 | SCIPCO | FiberSCIP | SCIP |
|---|---|---|---|---|---|---|
| 当方 4 スレッド (final_t4)、SCIP の橋 | 3.77 | 2.01 | 1.13 | 1.09 | 0.98 | 0.77 |
| 当方 4 スレッド、HiGHS の橋 (SGM 合わせ、参考) | 2.28 | 1.35 | 0.78 | 0.82 | 0.73 | 0.61 |
| 当方 1 スレッド (final_t1)、SCIP の橋 | 4.89 | 2.61 | 1.46 | 1.41 | 1.27 | 1.00 |

ほかの手元の行 (vsscip の def 4 スレッド 3.68・vshighs の def 3.76・vsscip の def_t1 5.03、いずれも COPT 比、SCIP の橋) もほぼ同じ位置。

読み:
- 4 スレッドの当方は、Mittelmann の並びで FiberSCIP (12 スレッド) と並び、SCIPCO (10 スレッド) の少し下にいる。
  HiGHS 1.16 (12 スレッド) より約 1.1 倍遅く、Optverse の約 2 倍、COPT の約 3.8 倍の時間 (600 秒相当の世界で)。
- 1 スレッドの当方は、逐次の SCIP 10 と同じくらい。
- これは「Mittelmann の機械で最初の約 470 秒 (= 600 × 0.79)」の並び。7200 秒まで見た Mittelmann の表の並び (解けた数・SGM) とは違いうる。
  長く回すほど解ける問題は、当方の手元の計測では見えない。

## 5. 見積りの限界

- **機械**: Mittelmann は Ryzen 9 5900X (12 コア)、手元はクラウドの Xeon 2.1〜2.3 GHz (4 コア、16 GB)。F は橋の問題の比の平均なので、問題ごとの
  ばらつきは大きい (SCIP の橋で四分位 0.55〜0.95)。メモリが 16 GB なので、大きな問題は手元だけ遅い・落ちる、がありうる (F に入らない)。
- **スレッド**: Mittelmann の並列ソルバーは 12 (SCIPCO は 10) スレッド、当方は 4 スレッド (と 1)。F は逐次の SCIP で測るので、12 コアの機械で
  並列ソルバーが得をする分は、Mittelmann の側の時間にそのまま残る (当方が 12 スレッドで回せたときの速さはわからない)。
- **版**: 橋の版が少し違う (SCIP 10.0.0 と 10.0.2、HiGHS 1.16.0 と 1.15.1)。HiGHS の橋が自分自身と合わないのはこのためと見る。
- **問題の加工**: Mittelmann は SCIP で行・列を乱し、軽い presolve をかけた版を解く。手元は MIPLIB の元のファイル。乱し方で時間は大きく揺れる
  (性能の揺れ)。presolve の差 (同じ前処理を 2 度かける形になる) も、ソルバーによって効き方が違う。
- **時間の上限**: 手元は 600 秒、Mittelmann は 7200 秒。600 秒相当で打ち切った並びしか出せない。
- **種**: 手元は種 1 だけ (vshighs の M 48 問は種 1・2 があるが、種 1 だけを使う)。Mittelmann も 1 回。
- **当方の版**: final_20261118 は 2026-11-18 の版。今の版は rel240 (8 節) がそろってから入れ直す。
- **SGM の shift**: Mittelmann にそろえて 10 秒 (手元の採否の比べは 1 秒) なので、手元の README の比とは値が違う。

## 6. 回し方

```bash
cd analysis/bench_pos_20261202
python pos.py > pos_now.txt
```

当方の行の札は `pos.py` の `LOCAL` にある。rel240 の札 (`rel240_def_t1`・`rel240_def_t4`・`rel240_cand_*`・`rel240_v021_*`) は、
150 問以上そろったら自動で並びに入る。240 問のうち橋のない 54 問は、F だけで直す (並びの表には橋の手元の行が出ない)。
問題ごとの比の節 (当方 / 各ソルバー) は、橋のある 186 問で出す。

## 7. Mittelmann の表をもう一度取るとき

`raw/` の取り方: `curl -sS -o raw/milp.html https://plato.asu.edu/ftp/milp.html`、ソルバーごとの結果は
`https://plato.asu.edu/ftp/milp_res12/modified.<copt|fscip|highs|optverse|scip>.12threads.7200s.res` と `modified.scipco.10threads.7200s.res`。
