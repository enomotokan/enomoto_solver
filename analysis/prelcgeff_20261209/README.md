# PRELCG の止め方 (成果÷手間)・ROOTLCG の生き返らせ・新しい形 K (2026-12-09〜10)

HEAD5 の依頼 (利用者の了承あり) の 3 件をまとめて測った記録。前の記録は analysis/prelcgdef_20261209 (P58 4T で A・AJ・APQJ が D の約 1.05 倍、上の 95% の端が 1 を超える)。

## 足したもの (どれも既定では入らない)

- **PRELCG `U`** (src/mip/prelcg.rs): 回の予算を min(前の回の終わりからの時間, これまでの回で使った手間の最大の 2 倍) にし、
  直前の回の 成果/手間 がそれより前の回の累計の 成果/手間 以上のときだけ次の回へ進む (`u_more`)。新しいしきい値はない。
  prelcgdef で負けの元だった「根の LP の後の、手間 1e9 ticks を超える回」(LP の ticks と LCG の ticks の食い違い) を止める。
- **PRELCG `K`**: lpprobe の最初の LP の後の回を前処理では回さない。探しの機械は 4T では LCGTHREAD へ、1T では ROOTLCG へ持ち越し、
  4T では根の LP の解を LCG スレッドへ phase として渡す (solver.rs の root_lcg_tick)。
- **ROOTLCG `o`** (ENOMOTO_MIP_ROOTLCG=lo, solver.rs の with_root_lp_lcg): 根の LP の中で LCG に回す時間を share × (経過 − 使った分) − 使った分 とし、
  share 1 でも LCG ≤ LP の時間に抑える。`l` だけでは mzzv42z 1T で根の LP 中に LCG が 59 秒回り 77.8 秒 (D 24.8 秒) になっていた。
- 根で死んだら直ちに止めるのは CLOSESTOP として 12-06 から既定なので、新しくは何もしない。
- 根の再スタート ENOMOTO_MIP_ROOTRESTART2=me と組み合わせる腕 (`me`) も置いた (m: カットの回の頭、e: 根の最後の判断)。

## 計測

版 3e46392a6、run.py。腕は analysis/prelcgeff_20261209/run.py の CFGS。同じ (問題, 種) の腕は同じ機械で続けて回した。

| ファイル | 問題 | スレッド | 時間 | 腕 | 回した台 |
|---|---|---|---|---|---|
| res_p58_1t_a.jsonl | P58 前半 29 問 × 種 2 | 1T | 60 秒 | D,A,AU,APQJ,APQJU,Ro,APQJURo,APQJUKRo,APQJUKRome | FcsJ |
| res_p58_1t_b.jsonl | P58 後半 | 1T | 60 秒 | 同じ 9 腕 | Gm3w |
| res_p58_4t_a/b.jsonl | P58 58 問 × 種 2 | 4T | 60 秒 | D,A,AU,APQJ,APQJU,APQJUK,APQJUKme,Ro,APQJURo,D0,APQJ0 | Gzru / Fd1i |
| res_lcg_1t_a.jsonl | lcgproof 前半 10 問 × 種 2 | 1T | 300 秒 | D,APQJU,Ro,APQJURo,APQJUKRo,APQJUKRome | FinV 53 回 + FcsJ 67 回 |
| res_lcg_1t_b.jsonl | lcgproof 後半 | 1T | 300 秒 | 同じ 6 腕 | Gm3w |
| res_lcg_4t_a/b.jsonl | lcgproof 19 問 × 種 2 | 4T | 300 秒 | D,APQJ,APQJU,APQJUK,APQJUKme,Ro,APQJURo | Gzru / Fd1i |

集計は `python summ.py <ファイル>[+<ファイル>]` (相手は D)。比はずらし 10 秒の時間の幾何平均の比、[ ] は 95% の幅。

## 結果

### 4T (前半・後半を合わせて)

| 腕 | P58 4T 116 組 | lcgproof 4T 38 組 | PRELCG の秒 和 (P58) |
|---|---|---|---|
| A | 1.040 [0.998, 1.084] | — | 298.1 |
| APQJ | 1.047 [1.005, 1.092] | 0.959 [0.870, 1.056] | 178.6 |
| AU | 1.040 [0.997, 1.085] | — | 60.6 |
| APQJU | 1.024 [0.995, 1.054] | 1.042 [0.941, 1.152] | 47.9 |
| APQJUK | 1.025 [0.996, 1.054] | 0.996 [0.890, 1.114] | 39.6 |
| APQJUKme | 0.997 [0.961, 1.035] | 1.009 [0.912, 1.117] | 64.8 |
| APQJURo | 1.028 [0.993, 1.065] | 0.998 [0.911, 1.094] | 74.6 |
| Ro | 0.995 [0.982, 1.009] | 0.990 [0.941, 1.041] | 0 |
| D0 (LCGTHREAD=0) | 1.012 [0.976, 1.049] | — | 0 |
| APQJ0 (APQJ + LCGTHREAD=0) | 1.047 [0.998, 1.099] | — | 155.0 |

### 1T

(後半 res_p58_1t_b・res_lcg_1t_b が届いたら合わせて書き直す。下は前半だけ)

| 腕 | P58 1T 前半 58 組 (解けた D 38 →) | lcgproof 1T 前半 20 組 (解けた D 8 →) |
|---|---|---|
| A | 1.005 [0.947, 1.067] (39) | — |
| APQJ | 1.025 [0.969, 1.085] (41) | — |
| AU | 0.977 [0.930, 1.027] (40) | — |
| APQJU | 1.008 [0.969, 1.049] (41) | 0.452 [0.197, 1.037] (12) |
| Ro | 0.977 [0.953, 1.001] (42) | 0.660 [0.375, 1.161] (12) |
| APQJURo | 1.005 [0.953, 1.059] (42) | 0.458 [0.200, 1.050] (12) |
| APQJUKRo | 1.012 [0.964, 1.062] (41) | 0.462 [0.199, 1.075] (12) |
| APQJUKRome | 0.981 [0.944, 1.021] (42) | 0.454 [0.199, 1.034] (12) |

誤答の疑いはどのファイルにもない。

## 見えたこと

- **U は手間をよく削る。** P58 1T 前半で PRELCG の秒の和は A 285 → AU 17、APQJ 202 → APQJU 16.5。4T でも APQJ 179 → APQJU 48。
  P58 4T の APQJ の負け (1.047、下の端も 1 超え) は APQJU で 1.024、APQJUKme で 0.997 まで縮む。
- **残る 4T の負けは手間ではなく前処理の中身。** physiciansched6-2 4T は D 17〜19 秒・Ro 20〜22 秒に対し PRELCG の腕は 24〜61 秒で、
  同じ腕でも種で 25 秒と時間切れに分かれる。PRELCG の回は 2〜3 回・P の探りは 1 秒未満で、P が 0-1 を約 180 固定・同値約 1,070 を見つけた後の
  木がばらつく。neos-860300 1T (APQJ の腕で 1.3〜1.5) も根だけで解ける問題で、前処理の後の非ゼロが D 178,672 / AU 168,188 / APQJU 191,050 と変わり、
  根のカットの道筋 (回数 192 / 162 / 258、根の限界 3172 / — / 2930) がずれたもの。
- summ.py の「PRELCG の秒 最大」が physiciansched6-2 で 33 秒と出るのは、正規表現が最初の PRETIME 行 (サブ MIP のことがある) を拾う癖のため。実際の PRELCG は 1 秒未満。
- **仮説 1 (前処理が全スレッドを塞ぐ)**: 木の縮みと PRELCG の秒の比は P58 で A 1T 0.91 / 4T 0.75、APQJ −0.01 / 0.58。4T だけの罰ははっきりしない (弱い支持)。
  KDx の pretime (ce9fd2cee) では 4T で PRELCG は主スレッドだけで回り、FJ/LM が 3 スレッドを使う。AJ 4T ≈ 1T。
- **仮説 2 (LCG スレッドと効き目が重なる)**: 走りをまたいだ節の対応づけは列名がなく番号が変わるのでできず、LCGTHREAD=0 の腕で代えた。
  D0 1.012 に対し APQJ0 1.047 で、APQJ 1.047 と変わらない。重なりで 4T の負けを説明する材料はない (弱い否定)。
- **ROOTLCG o (Ro)** は 4T でほぼ中立 (P58 0.995、lcgproof 0.990)、1T で lcgproof 前半が 8 → 12 解けた。決定性: 1T で 6 問 × 3 腕を 2 回ずつ回してノード数が一致 (res_oscr.jsonl, res_oscr2.jsonl)。
- **K** は 4T の lcgproof で APQJU 1.042 → APQJUK 0.996 と手間を減らしたが、幅が広く差は言えない。

## fuzz

- A・AJ・APQJ (1T/4T): 102 本すべて bad 0。AU・APQJU (1T/4T): 68 本 bad 0。
- K・Ro・me (H7if、版 834e8271c、check_default 全部一致): fuzz.sh `APQJUK 0 0` / `APQJUK lo me` / `0 lo 0` / `APQJU lo 0` を 1T・4T、各 17 台本で bad 0・mismatches 0。
  出力は fuzz_h7if_<P>_<R>_<E2>_t<T>.out。`0 lo 0` の 4T はコンテナの時間切れで fuzz_eqlit だけ同じ設定で回し直した。
- fuzz_eqlit は EQLIT が 0 回で動いており、EQLIT については何も言えない。

## 案 (判断は HEAD5・利用者に任せる)

(後半 1T が届いてから書く)
