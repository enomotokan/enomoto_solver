# LPCAP: 内点法の因子の上限を成果で決める・収束の止まりを早く見つける (HEAD5 の依頼、2027-01-02)

前の仕事: [lp4t](../lp4t_20270101/README.md) の「負けの多い段」2 と 3、[memlp](../memlp_20270101/README.md)、[rootheavy](../rootheavy_20261228/README.md) の「d: 因子の非零の上限 1 億」。

## 始める前に分かっていたこと (前の記録から)

- (a) の 3 問のうち **L1_sixm250obs は軽い方の因子でも 198 億個** (rootheavy の d。値だけで約 160 GB)。メモリに合わせて上限を上げても届かない。
  HiGHS の hipo が 198 秒で解いたのは、途中で反復法 (IPX) に移ったから (lp4t の res.jsonl の記録 "Restarting with IPX")。
- ns1644855 は拡大系 1.05〜1.33 億 (並べ替えの版による) で、上限をわずかに越える。上限を 2 億にした 1T は 180 → 627 秒の負けだった。
  ただしこれは 1T の交互 (`ENOMOTO_LP_ALT1T`) が入る前の形で、今は見込みの手間の分だけ二段解法を先に進めてから内点法に入る。
- 拡大系への切り替えは、`ENOMOTO_T_IPM_SWITCH_AUG=10` (停滞 10 反復) が Kennington 1.252 倍で不採用 (docs/crossover.md 第 13 回)、
  今の既定は「密な列を Woodbury で扱う正規方程式で、予測子の相対残差が 1e-6 を越えたら」 (第 55 回)。
- Linf_520c の止まり方は analysis/linf520c_ipm_20261014.md に既にある (初期点の一律の持ち上げ。直す案は 200 反復で未収束)。

## 判定の線 (測る前に書いた)

当たる問題は元・q1・q2 の並びで 4T と 1T。害の見張りは内点法が走る問題から 10 秒以上の 20 問。同じ台・同じ src の「切」と「入」を続けて交互に、直列。

1. 誤答 0 (参照は ../lp4t_20270101/ref.json、相対 1e-6)、メモリ切れ 0。
2. 当たる問題で、新しく解けるか、明らかに短い ((秒+10) の比が 0.87 = 1/1.15 以下を「明らか」とする)。
3. 害の見張りの (秒+10) の比の幾何平均が 1.00 以下、最悪の 1 問が 1.15 倍まで。1.15 を越えた問題は、切・入を 3 回ずつ足して中央値で決める。
4. check_default 一致、cargo test 全件。

入れ方: 環境変数で既定オフ。既定にするかは利用者の承認。「空きメモリが足りないときに落ちない」側だけは頑丈さの直しとして既定で入れてよい (HEAD5 の依頼)。

## 作ったもの (どれも既定オフ。「既定」と書いたもの以外は動きを変えない)

- `ENOMOTO_IPM_FACTOR_FIT=1`: 因子の非零の上限を固定の 1 億でなく空きメモリ (cgroup の上限 − 使用量 と MemAvailable の小さい方) で決める。因子 + 更新行列 +
  内点法の配列 + 並走する二段解法の分、その後のクロスオーバーの分が入り、分解 1 回の見込みが期限に収まること。
- 既定で入るもの (落ちないための側): 因子と更新行列だけで空きを越えるなら分解しない。更新行列が空きに入らない節点だけ、多前線法の子を 1 本ずつ
  処理する (`Multifrontal::fit`。因子はビットまで同じ、試験 `llt_variants_match`・`ldlt_variants_match`)。反復の間に空きが 1 反復の減りより少なくなったらやめる。
- `ENOMOTO_IPM_AUG_LB=1`: 正規方程式を密に分解しても拡大系の下限の目安の 4 倍に届かないなら、比べるための拡大系を組まない。
- `ENOMOTO_IPM_INIT_PICK=1`: 初期点の μ が 10 を越えたら IPX (HiGHS、MIT) の作り方の初期点も作り、μ が 1 桁より小さければそちらを使う。
- `ENOMOTO_IPM_PROGRESS=1`: 200 反復の上限の代わりに、許容に届いていない残差のどれも 1 割良くならない反復がそこまでの反復数を越えたら止め、行・列を
  そろえて IPX の初期点でやり直す。
- `ENOMOTO_IPM_KKT_WORK=1`: 正規方程式と拡大系を「4 倍」でなく 1 反復の手間の見込みで比べ、軽い方を使う。

## 仕事 1 の途中の結果 (確認用のビルド、各 1 走。秒は使えないので比だけの目安)

ns1644855 (4T、拡大系 1.33 億): 更新行列の置き場 4,008 → 189 MB、1 反復 12.4 → 13.3 秒。cgroup 6 GB でも落ちない (最大 3.2 GB、75 秒で打ち切り)。
前の見積もり (1 本の積み重なり × スレッド数) は 3.0 GB で、実際の 4.2 GB より小さかった: 子を待つスレッドがほかの部分木を盗んで始めるので、積み重なりは
スレッド数を越える。1 反復 12〜13 秒なので、上限を外しても単体法 (175 秒) には勝てない見込み。

## 確認用のビルドの秒は使えない (一度誤って報告した)

差分コンパイル用の確認用ビルド (最適化 2・LTO なし) では、faer の側だけが極端に遅くなる (右辺 1 本の求解が正式なビルドの 8 倍)。そのビルドで測った
「求解の核で 6〜8 倍」「拡大系に替えると triptim1 は 15.7 → 22.9 秒で遅い」は、正式なビルドではどちらも成り立たなかった。ここから下の秒は、断りがなければ
正式なビルド (`maturin build --release`、版 g2 = 23ffe52e0 の src) の値。反復数・メモリ・収束の有無はビルドによらない。

## 仕事 2 の分け

| 問題 | 訳 | 手 | 確かめたこと |
|---|---|---|---|
| Linf_520c | 初期点 (μ 2.4e9)。3 反復目から空回り、200 反復で収束せず | `INIT_PICK` (μ 9.6e2) | 33 反復でギャップ 3.3e-3 まで (打ち切り) |
| tpl-tub-ws1617 | 初期点 (μ 4.1e12)。境界が 1e8 の桁、400 反復で収束せず | `INIT_PICK` (μ 1.9e5) | 98 反復でギャップ 1.4e-7 (打ち切り) |
| scpm1 | 比べて捨てる拡大系の並べ替え (AMD) | `AUG_LB` | 下の表 |
| triptim1 | 1 回の重さ (正規 1.03e10 対 拡大 5.4e9) | `KKT_WORK`・`LDLT_BLOCK` | 4T 元 11.7 → 9.5 秒、q1 31.5 → 9.7 秒 (`KKT_WORK` の切・入、1 走) |
| physiciansched3-3 | 同上 (4.27e10 対 2.09e10) | 同上 | 下の表 |
| supportcase10 | 重いが正規方程式が軽い方 | なし | |
| opm2-z10-s4 | 収束の直前に切り替え (34 / 37 反復) | `LDLT_BLOCK` | 早める余地は小さい |
| stormG2_1000 | 28〜75 反復の歩幅がほぼ 0 (中心から外れる)。求解は終始正確 (1e-15) | なし | |

早い切り替えの兆しとして挙がっていた「残差の下がり・解き直しの回数」は、storm・Linf・tpl では求解が終始正確なので兆しにならない。

### 拡大系 (LDLᵀ) の密な前線と、右辺 1 本の求解

演算量の 9 割以上は根に近い密な前線の対角の分解。LLᵀ にはかたまりごとの分解 (`chol_blocked`) があるのに、LDLᵀ は faer の密な分解のままだった。
`ENOMOTO_IPM_LDLT_BLOCK=1` (既定オフ) で同じ形に。初めの 5 回の分解の秒 (1T): qap15 3.70 → 2.30、supportcase10 3.80 → 3.15、opm2-z10-s4 3.37 → 2.66、
triptim1 1.22 → 1.06。

`ENOMOTO_IPM_SOLVE_KERNEL=1` (既定オフ、`multifrontal::solve1`): 右辺 1 本の求解を 8 列ずつなぞる行列ベクトル積で行い、大きな前線を並列に分ける。1 回の求解:
1T は physiciansched3-3 33.9 → 29.4 ms、triptim1 23.2 → 20.2、qap15 15.4 → 13.6、supportcase10 11.6 → 11.8。3 スレッドは physi 34.0 → 18.7、triptim1 13.5 → 9.3。

### 初期点を替えるときは、行・列の目盛りもそろえて始める

`INIT_PICK` が IPX の初期点を選ぶのは、元の初期点の μ が桁違いのとき。それは境界・費用の大きさがそろっていない印なので、選んだらその場で止め、行・列をそろえて
(既にあるやり直し `ENOMOTO_XO_IPM_RETRY_PC` と同じ、幾何平均の後に平衡化) IPX の初期点から始める。KKT 系は値だけ直して使い回す (`IpmKkt::rescale`。2 回目の準備は
0.01 秒)。全部の問題でそろえる案は前に退行で見送られている (docs/crossover.md の第 41・45 回) が、これは初期点が悪いと分かった問題だけでそろえる。
反復数 (1T、ビルドによらない):

| 問題 | 元 | 初期点だけ | 目盛りも |
|---|---|---|---|
| Linf_520c | 200 で未収束 | 160 でギャップ 3.5e-3 | **38 で終わり (ギャップ 7e-9)** |
| tpl-tub-ws1617 | 400 で未収束 | 98 でギャップ 1.4e-7 | 90 でギャップ 6e-5 (終わりまでは下の表) |
| snp-02-004-104 | 43 で失敗、ギャップは許容の 7.9e7 倍 | 57、2.3e5 倍 | 63、ギャップ 1.2e-7 |
| qap15 | 34 | 31 | 30 |
| rail01 | 69 | 69 | 66 |

### 系を手間の見込みで選ぶ (`KKT_WORK`)

正式なビルドでは効く (4T、切 → 入、1 走): triptim1 元 11.7 → 9.5 秒・q1 31.5 → 9.7 秒、physiciansched3-3 43.8 → 31.8 秒、qap15 12.5 → 10.5 秒、rail01 9.4 → 9.7 秒。

## 仕事 3 の結果 (途中)

腕: 切 = 既定、入 (`on3`) = `ENOMOTO_IPM_FACTOR_FIT`・`LDLT_BLOCK`・`AUG_LB`・`INIT_PICK`・`PROGRESS`・`KKT_WORK` を全部 1。正式なビルド、切・入を交互に直列。
列は 切の秒・入の秒・(秒+10) の比・状態・最大 RSS。

### 測った後に変えたこと (全部)

1. 初めの束 (`on`、res.jsonl) は求解の核 `SOLVE_KERNEL` も入れていた。見張りの s100 が 22.6 → 109.6 秒で線を破り、切り替えを 1 つずつ入れて (s100.jsonl) 核だけが訳と
   分かったので、**結果を見てから束から外した**。切の側も q2 の並びでは 60 秒で解けない (丸めの差で当たり外れが替わる問題)。核の得は全体の数 %。
2. nug08-3rd が (秒+10) の比 1.21 (3 回ずつの中央値でも 1.18) で線を越えた。訳は 2 つ: 始め直しで使わない初期点の分解を 1 回余計にしていた (版 g4 で省いた。
   これだけでは足りない)、`KKT_WORK` が LDLᵀ の演算を LLᵀ と同じ値段で数えていた。後者は `LDLT_FLOP_COST` = 1.19 (実測の中央値) を足した。**直した版での測り直しは
   まだ**。1.19 は nug08-3rd 自身の値も含む 5 問から決めた数で、比べの結果が変わるのは手間の比が 1〜1.19 の間の問題だけ。

### 解けなかったものが解けた (4T、上限 600 秒)

| 問題 | 並び | 元 (LP4T の計測) | 入 | 答えの照合 |
|---|---|---|---|---|
| tpl-tub-ws1617 | 元 | 600 秒で未解決 | 175.5 秒 | HiGHS (HiPO、479 秒) の 120698.0342404723 と一致 |
| tpl-tub-ws1617 | q1 | 600 秒で未解決 | 184.6 秒 | 同上 |
| tpl-tub-ws1617 | q2 | (測っていない) | 188.5 秒 | 同上 |
| neos-3025225 | 元 | 171.8 秒 | 166.8 秒 | HiGHS (IPX 128 秒・HiPO 268 秒) の 0.0525740520 と一致 |
| neos-3025225 | q1 | 600 秒で未解決 | 269.1 秒 (RSS 6.3 GB) | 同上 |
| neos-3025225 | q2 | (測っていない) | 273.2 秒 (RSS 5.8 GB) | 同上 |
| Linf_520c | 元 | 600 秒で未解決 | 600 秒で未解決 | 内点法は 38 秒で終わる。下の注 |

注 (Linf_520c): 終わったのは目盛り後の絶対の許容 (1e-8) に届いたからで、目的値 (目盛り後 3e-8) に対するギャップは約 22% 残る。点の質は良くない。その後の
最初の基底作りが 560 秒たっても終わらない。正規方程式のままだと目盛りをそろえても 31 反復で進みが止まる (進み止めが働く)。

### 4T、元の並び・q1・q2 (版 g3、res3.jsonl)

```
4T lp  supportcase10                    7.4     8.1  1.040 optimal/optimal MB 488/484
4T lp  triptim1                        10.0     9.4  0.968 optimal/optimal MB 574/415
4T lp  opm2-z10-s4                     10.8    10.5  0.985 optimal/optimal MB 827/753
4T lp  physiciansched3-3               45.0    31.4  0.753 optimal/optimal MB 1051/886
4T lp  scpm1                          104.6    53.2  0.552 optimal/optimal MB 2172/2073
4T lp  supportcase22                    7.8     7.5  0.983 optimal/optimal MB 1234/1232
4T lp  bab2                             9.5     9.2  0.986 optimal/optimal MB 606/606
4T lp  qap15                           11.0    10.0  0.953 optimal/optimal MB 487/407
4T lp  map10                           10.4    10.0  0.984 optimal/optimal MB 385/373
4T lp  k1mushroom                      10.2    10.6  1.023 optimal/optimal MB 980/947
4T lp  rail01                           9.8     9.7  0.993 optimal/optimal MB 368/370
4T lp  cont1                           12.7    12.4  0.989 optimal/optimal MB 934/934
4T lp  map16715-04                     11.7    12.2  1.022 optimal/optimal MB 374/372
4T lp  snp-02-004-104                  13.0    12.6  0.983 optimal/optimal MB 457/458
4T lp  gfd-schedulen180f7d50m30k18     15.0    15.0  0.999 optimal/optimal MB 1408/1582
4T lp  s250r10                         17.1    17.6  1.018 optimal/optimal MB 623/625
4T lp  buildingenergy                  21.3    20.7  0.982 optimal/optimal MB 1065/1058
4T lp  neos-5052403-cygnet             17.8    17.1  0.977 optimal/optimal MB 1877/1960
4T lp  ex9                             22.9    21.5  0.958 optimal/optimal MB 624/624
4T lp  s100                            22.5    23.1  1.020 optimal/optimal MB 944/935
4T lp  neos                            22.2    20.4  0.944 optimal/optimal MB 957/945
4T lp  ex10                            28.4    24.9  0.911 optimal/optimal MB 1156/1112
4T lp  square41                        30.2    19.3  0.730 optimal/optimal MB 1764/1823
4T lp  rail02                          29.9    29.6  0.993 optimal/optimal MB 714/709
4T lp  neos3                           34.3    33.1  0.974 optimal/optimal MB 2353/2170
4T lp  nug08-3rd                       52.0    65.2  1.212 optimal/optimal MB 2524/2112
4T lp  cont11                          55.9    58.4  1.038 optimal/optimal MB 1023/1069
4T lp  stormG2_1000                   101.5   106.4  1.044 optimal/optimal MB 3028/2979
4T q1  supportcase10                    7.9     7.9  1.004 optimal/optimal MB 490/489
4T q1  triptim1                        28.2     7.8  0.467 optimal/optimal MB 576/418
4T q1  opm2-z10-s4                     10.3    10.3  1.001 optimal/optimal MB 815/786
4T q1  physiciansched3-3               43.4    29.5  0.740 optimal/optimal MB 1128/890
4T q1  scpm1                          103.1    52.4  0.552 optimal/optimal MB 2052/2063
4T q2  supportcase10                    8.2     8.1  0.991 optimal/optimal MB 510/501
4T q2  triptim1                        10.2     8.5  0.918 optimal/optimal MB 561/412
4T q2  opm2-z10-s4                     11.0    10.9  0.996 optimal/optimal MB 795/787
4T q2  physiciansched3-3               45.7    34.2  0.795 optimal/optimal MB 1101/913
4T q2  scpm1                          100.0    53.0  0.573 optimal/optimal MB 2141/2075
('4', 'lp') 28 幾何平均 0.9564 最悪 1.212
('4', 'q1') 5 幾何平均 0.7184 最悪 1.004
('4', 'q2') 5 幾何平均 0.8376 最悪 0.996
```

### 足した 4T と、1T (版 g4、res4.jsonl)。scpm1 の q2・1T はまだ

```
4T lp  nug08-3rd                       51.5    62.7  1.181 optimal/optimal MB 2327/2104
4T lp  rail01                           9.0     8.7  0.985 optimal/optimal MB 369/372
4T lp  qap15                           10.2     9.4  0.957 optimal/optimal MB 491/410
4T lp  snp-02-004-104                  13.9    13.9  1.000 optimal/optimal MB 463/479
1T lp  supportcase10                   32.6    31.9  0.983 optimal/optimal MB 453/446
1T lp  triptim1                        36.2    26.8  0.797 optimal/optimal MB 497/352
1T lp  opm2-z10-s4                     38.8    38.5  0.994 optimal/optimal MB 764/716
1T lp  physiciansched3-3              154.6   103.7  0.691 optimal/optimal MB 923/721
1T lp  scpm1                          281.2   215.7  0.775 optimal/optimal MB 1853/1903
1T q1  supportcase10                   33.0    33.7  1.016 optimal/optimal MB 441/441
1T q1  triptim1                        60.8    27.8  0.533 optimal/optimal MB 492/352
1T q1  opm2-z10-s4                     43.8    43.6  0.996 optimal/optimal MB 754/709
1T q1  physiciansched3-3              173.8   109.3  0.649 optimal/optimal MB 981/712
1T q1  scpm1                          264.2   208.4  0.797 optimal/optimal MB 1855/1905
1T q2  supportcase10                   35.7    36.2  1.010 optimal/optimal MB 438/446
1T q2  triptim1                        39.8    27.7  0.757 optimal/optimal MB 502/356
1T q2  opm2-z10-s4                     40.8    42.3  1.029 optimal/optimal MB 797/754
1T q2  physiciansched3-3              205.4   131.4  0.656 optimal/optimal MB 951/767
('4', 'lp') 4 幾何平均 1.0273 最悪 1.181
('1', 'lp') 5 幾何平均 0.8394 最悪 0.994
('1', 'q1') 5 幾何平均 0.7747 最悪 1.016
('1', 'q2') 4 幾何平均 0.8477 最悪 1.029
```
