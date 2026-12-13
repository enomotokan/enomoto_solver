# 根のカットの HiGHS との比べ (cutgap、HEAD5 の依頼 2026-12-13、Gsd6)

目的: 下界で HiGHS に負ける問題のうち、根のカットが原因のものがどれだけあり、どの分離器・どの止め方が足りないかを数える。

- 版: 0a17a3299 (worktree `/home/user/es_cutgap`)、1T、種 1、Intel Xeon @ 2.10GHz。HiGHS 1.16.1 (highspy)、`threads=1`、`random_seed=1`。
- 根だけで止める: 当方は `node_limit=1`、HiGHS は `mip_max_nodes=1`。時間の上限はどちらも 300 秒。
- 問題: `analysis/rel240d_20261209/problems.json` の all (240 問)。z* は `analysis/rel240c_20261204/solu.json`。
- 台本: `run.py` (計測)、`analyze.py` (閉じ方の集計 → `summary.json`)、`sepdiag.py` (詳しいログから分離器ごとの内訳と止まった理由 → `sepdiag.json`)。
- 結果: `res.jsonl` (240 問 × 2 側)、`res_diag.jsonl` (当方の詳しい回 23 問、`SG_DIAG=1` = `ENOMOTO_MIP_SEPSTAT`・`ENOMOTO_MIP_LOG`)、
  `res_csgap.jsonl` (`ENOMOTO_MIP_CUTSTALL_GAP=1e-3`、18 問)、`res_rr2e.jsonl` (`ENOMOTO_MIP_ROOTRESTART2=e`、4 問)。
  詳しいログ (`logs/*.log.gz`) は worktree に残し、コミットしていない。

## 1. 測り方

- closed gap = (根の下界 − LP) ÷ (z* − LP)。
- **基準の LP は HiGHS の根の LP** (HiGHS の表の、カット 0 本で LP の反復が 1 以上の最初の行) にそろえる。HiGHS の LP がないときは当方の LP を使う。
  前処理の違いで LP が違う問題 (当方が高い: brazil3 20 対 2、graph20-20-1rand、blp-*。当方が低い: toguru、net12) は、カットではなく前処理の差として見る。
- 当方の下界: 結果の `best_bound`。ノード 1 で止めた後の全体の下界で、整数の目的なら切り上げを含む。
  当方が切り上げている問題では、HiGHS の下界も切り上げて比べる (HiGHS の表の BestBound は切り上げない)。
- HiGHS の下界: Proc = 0 の最後の行。
- 根で解けた問題 (当方 optimal・HiGHS Optimal) は閉じ方 1。HiGHS の Optimal には、根の上の発見的解法で最適値が出て下界がそれに並んだ分も含む
  (qap10 はこれ。Gzxc の worse_dual2 15 節)。
- **当方の結果の `root_lp_value`・`root_bound` は、前処理で問題が成分に分かれると成分ひとつの値になる。**
  - その値は定数項もほかの成分も含まず、`root_lp_value` は最初に解いた成分の LP、`root_bound` は最後の成分の値になる。
  - 確かめた例: seymour1 は 3 成分で、LP 6.0 は 22 列の成分のもの、根 230.2 は 904 列の成分のもの、全体の下界は 406.2。
    uccase9 は 13 成分 (定数 3.80e6) で、LP 0.0 と根 −3.79e6 が出る。
  - ほかに 0.0 や小さな値が出たのは uccase12・rocII-5-11・supportcase33・ns1830653・lectsched-5-obj・physiciansched6-2・icir97_tension・sp150x300d など。
  - このため、全体の比べには `best_bound` を使った。当方自身の LP から測る閉じ方 (`summary.json` の `cgc_o`) は、`root_bound` が全体の下界と合う問題だけで出した。
  - 直し (src、未着手): 結果の dict の `root_lp_value`・`root_bound` を、成分の値の和 + 定数にする。

### 1.1 rel240d の `root_lp_value`・`root_bound` は使えるか

- 使えない (この比べには測り直しが要る)。
- rel240d の def_t1 は版が古い (b50c32e2b・2e707e01c) うえ、時間で区切った全体の解きの中の値。
- 両方そろう 187 問のうち 54 問で閉じ方が 0.05 より大きく違い、向きは両方ある。例: nexp 0.92 対 0.25、irp 1.00 対 0.45、app1-2 0.03 対 0.81。
- LP は 217 問中 192 問で一致したが、根の下界が一致したのは 110 問だけだった。
- 成分に分かれる問題の値は上と同じく壊れている。

## 2. 全体 (240 問)

| | 問題 |
|---|---|
| 両方の閉じ方が出る (当方が 300 秒で根を終えた) | 199 |
| 中央値 当方 / HiGHS | 0.376 / 0.390 |
| 平均 当方 / HiGHS | 0.435 / 0.458 |
| **当方が 0.2 以上少なく閉じる** | **30** |
| 当方が 0.2 以上多く閉じる | 21 |
| 当方が 300 秒で根を終えない | 23 (rail01・rail02・square41・square47・supportcase10・supportcase42・s100・savsched1・nursesched-medium-hint03・opm2-z10-s4・ns1644855・ns1760995・bab6・triptim1・neos-873061 ほか) |

当方が多く閉じる 21 問は次のとおり。

- 当方が根で解き、HiGHS は 300 秒の根で下界が LP のまま: chromaticindex*、cod105、enlight_hard、nw04、supportcase6、neos-957323。
- そのほか: eil33-2、app1-2、neos-1445765、neos-5114902-kasavu、neos-3083819-nubu など。

## 3. 当方が 0.2 以上少なく閉じる 30 問の型

当方の詳しい回 (`res_diag.jsonl`) は、このうち 21 問と、成分の確かめの seymour1・dano3_3 で取った。
HiGHS の族ごとの切り分けは、Gzxc の `analysis/worse_dual2_20261212` の 9・15・16 節 (`brazil3/hsep.patch` で族ごとの数えと切り替えを足した HiGHS) を引いた。

| 型 | 問題 (当方 → HiGHS の閉じ方) | 手がかり |
|---|---|---|
| **R. 早い再スタートでループを出たのに再スタートしない** | mik-250-20-75-4 (0.48 → 0.72)、n3div36 (0.19 → 0.44)、p200x1188c (0.67 → 1.00) | 下の 3.1 |
| **S. 停滞の規則 (目的値の相対変化 1e-4) で早く止まる** | dano3_5 (0.07 → 0.30)、neos17 (0.66 → 0.92)。dano3_3 も (0.41 → 0.47、一覧の外) | 下の 3.2 |
| **Q. 止めは停滞だが、続けても上がらない (分離器の材料・強さの不足)** | germanrr (0.12 → 0.49)、uccase9 (0.28 → 0.78)、neos-2746589-doon (0.10 → 0.40)、neos-5195221-niemur (0.00 → 0.39)、bab2 (0.56 → 0.95)、netdiversion (0.20 → 0.70) | 下の 3.3 |
| **N. 分離器が候補をほぼ作らない** | supportcase40 (0.02 → 0.41) | 2 ラウンドで候補が尽き、tableau は 2 回で候補 7 本。HiGHS は LP に 187 本 (累計 1244 本) |
| **L. カットの LP が打ち切られてループが終わる** | physiciansched3-3 (0.03 → 0.60、カットの LP が時間切れ)、leo1 (0.07 → 0.47、段階 A の反復の打ち切り)。leo2 (0.13 → 0.38) は詳しい回なし、leo1 と同じ族 | worse_dual2 16.1 節 (`CUTLP_STAGEA`) |
| **T. 根のカットの時間の上限 (30 秒) で止まる** | buildingenergy (0.00 → 0.35、8 ラウンド 173 秒)、neos-4413714-turia (0.52 → 1.00、14 ラウンド)、radiationm40-10-02 (0.40 → 0.79、10 ラウンド) | HiGHS は 300 秒の中でずっと長く回す (buildingenergy の LP の中のカットは HiGHS 5581 本、当方 3671 本) |
| **C. 選びで落ちる (1 ラウンドの本数が少ない)** | nexp-150-20-8-5 (0.25 → 0.97) | worse_dual2 9.3 節。1 ラウンドに約 2100 本作って約 70 本採る |
| **E. 前処理の差 (根の LP が低い)** | neos-4763324-toguru、net12 | worse_dual3 (toguru)。当方の LP が HiGHS の LP より低く、基準をそろえると負に出る |
| **X. 再スタート・発見的解法の差** | irp (0.70 → 1.00、HiGHS の根の再スタート)、comp07-2idx (0.50 → 1.00)、qap10 (0.19 → 1.00、HiGHS は根の上の解で最適値 340 が出て下界が並ぶ) | worse_dual2 15・16 節 |
| 詳しい回なし | nursesched-sprint02、neos-848589、thor50dday、radiationm18-12-05、assign1-5-8、sing326 | radiationm18・assign1-5-8・sing326・thor50dday は `CUTSTALL_GAP` で変わらない (3.2)。止めの規則の型ではない |

数え (30 問):

| 型 | R | S | Q | N | L | T | C | E | X | 未 |
|---|---|---|---|---|---|---|---|---|---|---|
| 問題数 | 3 | 2 | 6 | 1 | 3 | 3 | 1 | 2 | 3 | 6 |

- カットのループの止め方・回し方が原因 (R・S・L・T・C): 12 問。
- 分離器の材料・強さが原因 (Q・N): 7 問。
- カット以外 (E・X): 5 問。
- 詳しい回なし: 6 問。

### 3.1 型 R: `ROOTRESTART2` の `m` でループを抜け、最後の判定で再スタートしない

- 既定の `ENOMOTO_MIP_ROOTRESTART2=me` (2026-12-12 に既定化) の `m` は、根のカットのラウンドの頭で判定する。
  「残りのラウンドの見込みの秒 × 縮む割合」が再スタートの手間を超えると、カットのループを抜けて根の発見的解法も飛ばす (`early restart ... leaving the cut loop`)。
- ところが根の終わりの判定 `e` は、W に「次の段の見込み」を使う別の式なので、再スタートしないと決めることがある。そのときはカットのループに戻らず、そのまま木に入る。

| 問題 | 抜けたラウンド | 終わりの判定 | 根の閉じ方 既定 → `ROOTRESTART2=e` (HiGHS) |
|---|---|---|---|
| mik-250-20-75-4 | 1 | `next stage 0.07s × 0.85 vs restart 0.09s` → しない | 0.48 → **0.79** (0.72) |
| n3div36 | 1 | `11.55s × 0.14 vs 2.18s` → しない | 0.19 → **0.56** (0.44) |
| p200x1188c | 7 | `0.09s × 0.05 vs 0.20s` → しない | 0.67 → **0.98** (1.00) |
| comp07-2idx | 1 回目は 1 (再スタートする)、2 回目は 6 (しない) | 2 回目 `10.42s × 0.13 vs 11.51s` → しない | 0.50 → 0.17 (1.00)。1 回目の再スタートが効く |

- 直しの案 (印つき・既定は切): `m` で抜けた後、終わりの判定で再スタートしないと決まったら、カットのループに戻る。
  抜けた時点の LP とカットはそのまま残っているので、戻る手間はない。もう一つの案は、`m` と `e` で同じ W を使うこと。
- 木まで含めた成否はまだ測っていない。根の下界だけの結果。

### 3.2 型 S: 停滞の規則の尺度

- 停滞の規則 (`separation.rs` の `reldiff` → `stall`): 目的値の相対変化が 1e-4 以下で非整数の列の数が減らないラウンドを 2 回、減れば 1 回と数え、10 で止める。
- ギャップが目的値に比べて小さいと、1 ラウンドの伸びが 1e-4 × |目的値| を超えず、伸びていても停滞と数えられる。
  例: dano3_3 は |目的値| 576 に対して根のギャップ全体が 0.11 で、1e-4 の尺度 (0.058) はギャップの半分。uccase9 は内部の目的値 3.79e6 に対してギャップ 174。
- 既存の試作 `ENOMOTO_MIP_CUTSTALL_GAP=1e-3` (analysis/cutloop_stop_20261106/B.md、ギャップの尺度でも伸びていなければ停滞と数える) で 18 問を回した (`res_csgap.jsonl`):

| 問題 | 既定 | `CUTSTALL_GAP=1e-3` | HiGHS |
|---|---|---|---|
| dano3_3 | 0.41 | **1.00 (根で解ける)** | 0.47 |
| dano3_5 | 0.07 | 0.16 | 0.30 |
| neos17 | 0.66 | **0.96** | 0.92 |
| seymour1 | 0.29 | 0.30 | 0.17 |
| irp | 0.70 | 0.52 | 1.00 |
| 残りの 13 問 (germanrr・uccase9・qap10・doon・bppc4-08・niemur・bab2・radiationm18・sing326・assign1-5-8・thor50dday・netdiversion・supportcase40) | | 変わらない (差 0.03 以内) | |

- 効くのは 3 問。uccase9・germanrr・netdiversion などは停滞で止まっているが、ギャップの尺度でもラウンドの伸びが 0 に近い。止めではなく、カットそのものが効いていない (型 Q)。

### 3.3 型 Q・N・L・T: 分離器ごとの内訳 (`sepdiag.json`、根の最後のループ)

当方の「LP」は、根の最後のループの後に LP に残ったカットの本数。HiGHS の「InLp」は、根の表の LP の中のカットの本数の最大 (最後のまとめの行を除く)。

| 問題 | 当方 ラウンド (1 回の採用本数) | 当方 LP に残る / 足した | HiGHS InLp 最大 / 累計 | 当方の伸びの分離器 (伸びの割合、採用/候補) | 止まった理由 |
|---|---|---|---|---|---|
| germanrr | 12 (1〜19) | 62 / 93 | 274 / 1328 | tableau 96% (62/3243)、implbd 3% | 停滞 |
| uccase9 | 11 (4〜50) | 141 / 202 | 2949 / 10021 | path 47% (19/7520)、path_highs 39% (44/13490)、tableau 9% | 停滞 |
| neos-2746589-doon | 6 (30〜66) | 225 / 308 | 183 / 789 | tableau 100% (307/2983) | 整数の目的で下界が 5 回動かない |
| neos-5195221-niemur | 7 (5〜15) | 34 / 65 | 840 / 2609 | 伸び 0 (目的値 0 の面から動かない) | 停滞 |
| bab2 | 7 (10〜50) | 100 / 189 | 767 / 7387 | rows_cmir 100% (150/367) | 整数の目的で下界が 5 回動かない |
| netdiversion | 6 (6〜22) | 69 / 86 | 73 / 6443 | tableau 100% (74/33504) | 停滞。カットの LP 1 回が 5〜6 秒 |
| supportcase40 | 2 (3) | 6 / 6 | 187 / 1244 | tableau 96% (4/7)、path_highs 4% (2/2) | 3 ラウンド目の候補 0 |
| physiciansched3-3 | 6 (12〜100) | — | 1935 / 8567 | (成分に分かれ、SEPLEARN の表なし) | カットの LP が時間切れ |
| leo1 | 3 (5〜9) | — | 104 / 152 | — | カットの LP の反復の打ち切り (段階 A) |
| buildingenergy | 8 (50〜1000) | 3671 / 4015 | 5581 / 22045 | rows_cmir 92% (3724/102100)、path_highs 8% | 根のカットの時間の上限 |
| neos-4413714-turia | 14 (78〜638) | 1038 / 2560 | 919 / 85 | rows_cmir 51%、path_highs 39%、path 8% | 根のカットの時間の上限 |
| radiationm40-10-02 | 10 (252〜1010) | 1769 / 4429 | 4335 / 13749 | tableau 84% (474/27626)、implbd 7%、rows_cmir 4% | 根のカットの時間の上限 |
| nexp-150-20-8-5 | 85 (31〜102) | 662 / 6296 | 1674 / 11750 | path_highs 57% (5273/233255)、path 27%、mcf 11% | 25 ラウンドで第 2 段階 → 伸びの止め |
| irp | 10 (2〜4) | 5 / 25 | 60 / 6 | tableau 99% (15/684)、clique 1% | 停滞 |
| qap10 | 11 (1〜15) | 11 / 49 | 3 / 0 | tableau 100% (48/3539) | 停滞 (HiGHS の下界は解から) |

族ごとの見立て:

- **単体表 (tableau) のカット**: germanrr・netdiversion・doon・radiationm40・supportcase40 で、当方の伸びのほぼ全部が tableau から来る。
  - Gzxc の切り分けでも、HiGHS の決め手は tableau だった (netdiversion で tab を切ると 231.0 = 当方と同じ、physiciansched3-3 も同じ)。
  - 当方は候補を多く作るが (netdiversion 33504 本、radiationm40 27626 本)、採るのは 74 本・474 本で、続けても伸びない。
  - HiGHS は同じ程度の本数を LP に置きながら、数百ラウンドで LP を少しずつ動かし、累計 6443 本を作る (netdiversion)。
  - 差はラウンドの数と、1 ラウンドあたりのカットの LP の重さ (当方は netdiversion で 1 回 5〜6 秒) にあるとみる。
- **経路の集約 (path・path_highs)**: nexp・uccase9。nexp は選びで落ちる (型 C)。
  uccase9 は候補 7520 本・13490 本から採用 19 本・44 本で、HiGHS は LP に 2949 本置く。nexp と同じ形の可能性がある (Gzxc へ送る)。
- **CMIR (rows_cmir)**: bab2 は rows_cmir の 150 本だけで伸びを全部出し、ほかの族は 0 本。HiGHS は LP に 767 本置く。
- **クリーク・含意の材料**: niemur は worse_dual3 の型 C のとおり (目的値 0 の面から動かない、クリークの等式が活動の下限に使われない)。
- zero-half・mod-k: 全部の詳しい回で 0 本 (既定で切)。brazil3 (worse_dual2 9 節) と qap10 以外には効く形が見えない。

## 4. 1 ラウンドの本数が HiGHS より一桁少ない問題 (Gzxc への一覧)

当方が LP に残す本数 ÷ HiGHS の InLp 最大が 0.15 以下の問題:

- neos-5195221-niemur (34 対 840)
- uccase9 (141 対 2949)
- supportcase40 (6 対 187)
- bab2 (100 対 767)
- irp (5 対 60)
- physiciansched3-3 (1 回 12〜100 本 対 1935 本)
- leo1 (1 回 5〜9 本 対 104 本)

dano3_3 (19 対 70)・germanrr (62 対 274) は 4 倍前後。

netdiversion (69 対 73)・buildingenergy・turia は同じ程度で、差は本数ではなくラウンドの数や時間にある。

## 5. 次の手の候補 (印つき・既定は切で試す)

1. **型 R**: `ROOTRESTART2` の `m` で抜けた後、終わりの判定で再スタートしないなら、カットのループに戻る (`ENOMOTO_MIP_RR2_RESUME` など)。
   根の下界だけなら 3 問で HiGHS 並みになる。comp07-2idx は再スタートが効くので変わらない。P58 での木までの比べが要る。
2. **型 S**: `CUTSTALL_GAP` は 3 問に効く (dano3_3 は根で解ける)。過去の比べ (cutloop_stop_20261106) の結論を今の先端で見直す。
3. **型 L**: `CUTLP_STAGEA` (worse_dual2 17.1 節、全体では中立) と、カットの LP の時間切れでループを終える形 (physiciansched3-3) の見直し。
4. **型 Q の tableau**: カットの LP を軽くしてラウンドを多く回す形 (HiGHS 型) の調べ。netdiversion のカットの LP 1 回 5〜6 秒の内訳から。
5. 結果の dict の `root_lp_value`・`root_bound` を、成分の和 + 定数にする (計測の道具の直し、1 節)。
