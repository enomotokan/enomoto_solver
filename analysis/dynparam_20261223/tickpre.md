# 前処理の段の手間の数え漏れを埋める `ENOMOTO_MIP_TICKFILL` の `p` (既定は切) — 2026-12-24

HEAD5 の依頼: CONFLEVELS の表 (analysis/tickscan_20261224、段ごとの「CPU 秒 ÷ 手間の秒」) の前処理の分を、TICKFILL の同じ札の文字として足す
(既定は切)。数えは、直した後の比が前処理の段ごとにそろったかを P58 と重い 5 問の表で。道筋が変わる問題の一覧と、上限に早く当たって
前処理を途中でやめるようになる問題があるかも書く。合わせた束の P58 (300 秒、1T・4T) は CONFLEVELS が測る。

## 1. 形 (`src/ticks.rs` の `tickfill_pre`・`pre_add`・`pre_win`・`px_weights`)

- 段ごとの数 (`PX_NAMES`) を数え、重み (ns / 1 単位、`ENOMOTO_T_TICKS_W_PX_<名前>` で変えられる) を掛けて手間の合計 (`ticks::total`) に足す。
  `p` でなければ数えず、合計にも何も足さない (既定の道筋はそのまま)。
- 部分の差で数える 3 種 (窓 `pre_win`: 開いてから閉じるまでに部分に足された生の数。開いている間も合計に入る。LCG の `lx_weights` の
  `prop`・`lp` と同じ形):
  - `probe`: プロービングの段 (主の `P` とサブ MIP の普通のプロービング) の伝播 (`PROP`)。当てはめの重みは 0 (列挙の外の伝播は今の重みで合う)。
  - `enum`: 行の列挙 (`enumerate_rows`) の伝播。7.88 (伝播の今の重み 5.55 の 2.4 倍を足す。補償つきの活動量の足し引きと葉ごとの表の分、
    analysis/det1tfg_20261222 の 10 節)。
  - `reduce`: 縮約 (`run_extended_mip`) の前処理の部分 (`PRE`)。−37.9 (今の 84 が多すぎ)。
- 直接数える 8 種: `sym` (対称性の検出の `symmetry::log_work` の増え) 16.4、`clqext` (クリーク行の拡張で候補を絞るときに見た候補と隣の表の
  要素・行の文字と候補の数、[`CrowMark::work`]) 2.17、`build` (行列の組み立ての非零) 9.0、`coef` (係数の強化の非零) 146.6、
  `hnf` (Hermite 標準形の前の非零) 9.32、`probe_n`・`sym_n`・`clqext_n` (段の 1 回ごとの問題の大きさ。clqext は衝突グラフの隣の表と
  長い行の文字も) 289.6・275.7・31.8。
- 診断 `ENOMOTO_MIP_TKSCAN` は、`p` のとき段ごとの数の増えも並べる (当てはめ用)。

## 2. 当てはめ (`tickpre/fit.py`)

- 数: `ENOMOTO_MIP_TICKFILL=csdp` で重み 0 (道筋は既定と同じ) にして scan.py を回した `fit_p58.jsonl` (P58、60 秒、4 本並列) と
  `fit_heavy4.jsonl` (ex10・ns1760995・cryptanalysiskb128n5obj14・neos-4322846-ryton、300 秒)。主の求解とサブ MIP の段 103 回。
- 段ごとに「正味の CPU 秒 − 今の手間の秒」を段の数 (1〜3 種) の重み付きの和で近づける非負の最小二乗 (reduce だけ負を許す)。結果は `fit_abs.out`。
- 比をそろえる重み (1 件ごとに 1 / CPU 秒、`REL=1`、`fit_rel.out`) も試した。probe・sym・reduce で全体の比が 1.1〜1.2 に外れたので、秒の重み (abs) を使う。
- 列挙を分けない形 (probe と probe_n の 2 種) は REL で幾何平均 1.08 だったが、abs では列挙の重い問題 (ns1760995) に引っぱられて
  列挙のない問題 (ryton 0.39) を数えすぎた。列挙を分けた 3 種では abs で中央値 1.07・幾何平均 1.09。

## 3. 直した後の比 (同じ当てはめの重みを既定にした版、`ratio_table.py`)

P58 (60 秒、`fit_p58.jsonl` → `chk_p58.jsonl`、`ratio_p58.md`):

| 段 | 前の比 (全体) | 後の比 (全体) | 後の問題ごとの中央値・幾何平均 (範囲) |
|---|---|---|---|
| probe | 1.57 | 1.09 | 1.10・1.13 (0.48〜3.26、33 件) |
| reduce | 0.40 | 0.77 | 0.84・0.79 (0.43〜1.44) |
| sym | 257 | 1.15 | 1.31・1.17 (0.36〜4.09) |
| clqext | 手間 0 | 1.22 | 1.08・1.20 (0.63〜2.34) |
| build | 手間 0 | 1.00 | — |
| coef_merge | 手間 0 | 0.50 | 0.86・0.66 (0.34〜0.99) |
| 表の段の合計 (prelcg・qprobe・hnfpre を含む) | 1.47 | 1.06 | |

重い 5 問 (300 秒、`base_heavy5.jsonl` (`csd`) → `chk_heavy5.jsonl` (`csdp`)、`ratio_heavy5.md`):

| 段 | 前の比 (全体) | 後の比 (全体) | 後の中央値 (範囲) |
|---|---|---|---|
| probe | 2.68 | 1.14 | 1.06 (0.35〜2.66) |
| reduce | 0.79 | 1.50 | 1.47 (1.08〜2.23) |
| sym | 手間 0 | 0.69 | 0.66 (0.34〜1.98) |
| clqext | 手間 0 | 1.07 | 2.27 (0.93〜4.33) |
| coef_merge | 手間 0 | 1.18 | 1.02 (0.60〜1.64) |
| qprobe | 2.06 | 2.05 | (この直しでは触っていない) |
| 表の段の合計 | 2.62 | 1.17 | |

- 残り: qprobe (重い 3 問で 2.0、P58 では 1.3)、prelcg の段の正味 (P58 で 0.5 秒・重い 5 問で 0.7 秒、手間 0〜1%) は数えていない。
  reduce は P58 (0.77) と重い問題 (1.50) で向きが逆で、1 つの差の重みではそろわない。

## 4. 道筋 (`tickpre/prepath.py`・`prepath_ana.py` → `prepath.jsonl`・`prepath_ana.out`)

同じ .so で `csd` と `csdp` を根の前で止め (`ENOMOTO_MIP_DEBUG_PRETIME=stop`、1T・種 1)、前処理のログ (秒・手間の値を消したもの) と前処理の後の大きさを比べた。
P58 と重い 5 問の 63 問。

- 前処理の道筋が同じ 33 問 (barwon・ns1760995・ryton を含む)。違う 30 問: 10teams, 30n20b8, air03, beavma, blend2, blp-ar98, cvs16r128-89,
  drayage-100-23, fiber, flugpl, graph20-20-1rand, mc11, misc07, mzzv42z, neos-1456979, neos-3083819-nubu, neos-860300, neos-960392, neos8,
  noswot, nu25-pr12, p0201, p200x1188c, physiciansched6-2, roll3000, rout, sp150x300d, timtab1, ex10, cryptanalysiskb128n5obj14。
- 違いのほとんどは PRELCG の回の予算 (前の回の後に LCG 以外の前処理が使った手間で決まる `A` の規則) と PRGROW の切りの長さ。
  ほかに ex10 は前処理の巡が 1 つ増え (行 62902 → 62886 を先に済ませてから列挙)、physiciansched6-2 は固定が 1 本増える。
  neos-960392 (ROWDOM)・p0201 (DEPEQ) は、前処理の限界の効率 (PREMARG、手間あたり) の止めが `csd` では出て `csdp` では出ない。
- 前処理の後の大きさ (PRETIME の m・n・nnz・free) は 63 問すべてで同じ。
- 上限に早く当たって前処理を途中でやめるようになる問題はない (`csdp` にだけ出る止めの行は、PRELCG の回の行のほかにない)。

## 5. 検査

- 既定 (`p` は切): check_default は 6 問とも一致 (`tickpre/check_default.out`)。fuzz 1T・4T とも全種 bad 0 (`fuzz_def_t1.out`・`fuzz_def_t4.out`)。
- `csdp`: check_default は mik-250-20-75-4 のノード数が 11023 → 11065 (目的値は同じ)、ほか 5 問は一致 (`check_default_p.out`)。
  fuzz 1T・4T (`fuzz_p.sh`、既定の一式に `ENOMOTO_MIP_TICKFILL=csdp` を足したもの) は全種 bad 0 (`fuzz_p_t1.out`・`fuzz_p_t4.out`)。
- P58 の 300 秒の 1T・4T の比べは、合わせた束で CONFLEVELS が測る。
