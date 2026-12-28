# lbgap3: 下界で負ける 3 問 (mod011・graphdraw-domain・cost266-UUE) の原因調べ (2026-12-28 から)

HEAD5 の依頼。native-milp・HiGHS との 4T・60 秒・種 1 の比べ (当方の版 8337328007) で、下界が負けている 3 問。
native-milp のコードは読まない (数字は HEAD5 の台の走りを受け取る)。

## 1. 当方 8337328007 と HiGHS 1.16.1 (60 秒・種 1、res_a.jsonl・res_h.jsonl)

時間切れのときの下界 (当方 / HiGHS)。HiGHS は mod011 を 4T で 10〜12 秒、1T で 19〜26 秒で解く。

| 問題 | 4T 当方 | 4T HiGHS | 1T 当方 | 1T HiGHS |
|---|---|---|---|---|
| mod011 ×1・q1・q2 | -5.592e7・-5.713e7・-5.722e7 (時間切れ) | 最適 10・11・12 秒 | -5.765e7・-5.788e7・-5.859e7 | 最適 26・19・21 秒 |
| graphdraw-domain | 13701・13110・13264 | 14608・15161・15001 | 13042・13038・13026 | 14068・13974・13698 |
| cost266-UUE | 2.2675e7・2.2808e7・2.2993e7 | 2.2742e7・2.2610e7・2.2973e7 | 2.2316e7・2.2376e7・2.2271e7 | 2.1916e7・2.2593e7・2.1970e7 |

- mod011・graphdraw-domain は 1T/4T・3 つの並びとも同じ向きで負ける。
- cost266-UUE は HiGHS とはほぼ互角 (勝ち負けが混じる)。負けは native-milp (4T 2.2875e7) に対してだけ。

## 2. mod011

### 2.1 根の下界

| | 根の LP | 根のカットの後 |
|---|---|---|
| HiGHS 4T | -6.1623e7 (前処理の後) | -5.7841e7 (1.4 秒、カット 1215 本、LP に 196 本) |
| 当方 4T | -6.2082e7 | -5.9429e7 (表のカット 25 巡 → 裏のカット 26 巡、7.1 秒) |
| 0.3.3 の候補 (fa02a539c6) 4T | | -5.9799e7 (やはり 60 秒で解けない、res_v033.jsonl) |
| 当方、根のカットを 200 巡まで (ENOMOTO_T_MIP_CUT_ROUNDS=200) | | -5.9485e7 で時間の上限、裏で -5.9288e7 で止まる (res_r200.jsonl) |

- 巡の数を増やしても -5.93e7 あたりで頭打ちになる。巡の数の問題ではなく、カットの強さの問題。

### 2.2 前処理: HiGHS は 2 値の列を 96 → 48 にする

- HiGHS の前処理の後は 1390 行・6681 列で、2 値の列は 48 (当方は 1379 行・5910 列で、2 値の列は 96 のまま)。
- 消える 48 列は x49〜x96 で、最適解では x(i+48) = x(i) (i = 1..48)。
- 消える規則: `presolve_rule_off` で 1 つずつ切ると、15 (Probing) か 20 (Dual-fixing probing) を切ったときだけ 96 のまま残る (`tools/highs_presolve.py`)。
- 境界の伝播だけで x を 0・1 に置いて調べても、同値は見つからない (`tools/probe_prop.py`)。どの実行可能解でも成り立つ同値ではなく、最適な解を 1 つ残す双対の縮小とみる。
  - 形: x_i は 6 本の GUB (≤ 1) の 1 つと、VUB 行 `y ≤ 6048 x_i` に出る。y は流れの保存の等式 (7 列) に出る。
- HiGHS の前処理の後の問題 (`.miplib_cache/mod011__hp.mps`、手元だけ) を当方で解くと、4T で 32.7 秒で最適になる (res_hp.jsonl)。それでも根の下界は -5.9147e7 で、HiGHS の -5.7841e7 に届かない。

つまり mod011 の負けは、次の 2 つが重なったもの。
1. 前処理の双対の縮小 (2 値の列が半分になる) が当方にない。
2. 同じ問題から始めても、根のカットが HiGHS より弱い。

### 2.3 根のカットの種類 (当方、HiGHS の前処理の後の問題も)

- 根の 25 巡の伸び (SEPLEARN、4T): path_highs 41%・path 33%・implbd 19%・rows_cmir 8%。tableau は 25 巡で候補 5 本・採用 0 本、flow cover・zerohalf・clique・mod-k・mcf は 0 本 (res_sp.jsonl、ENOMOTO_MIP_SEPSTAT=1・ENOMOTO_MIP_DEBUG_SEPPROF=1)。
- tableau は 1 巡に分数の基底の整数列が 8〜13 本しかなく、集約行の非零が 1 本あたり約 1300 と密 (ENOMOTO_MIP_DEBUG_SEP=1)。
- 試したつまみ (HiGHS の前処理の後の mod011、4T 20 秒、res_var.jsonl) は、どれも根の下界が -5.87e7〜-5.95e7 のままで HiGHS の -5.784e7 に届かない:
  ENOMOTO_MIP_CUTSEL_HFAM=1・r、ENOMOTO_T_MIP_TAB_ROWS_BASE=1000、ENOMOTO_MIP_TAB_HIGHS_RULES=1、ENOMOTO_MIP_DEBUG_TAB_BASIC=1、ENOMOTO_MIP_IBYLD=0、ENOMOTO_MIP_PRBIMPL=1。
- 「2 値の列 1 本 × U ≥ 連続の列の和」の行から y_j ≤ min(ub_j, U/a_j) x を全部足した LP は -6.162e7 → -6.108e7 (`tools/disagg_lp.py`)。含意の上界のカットだけでは届かない。
- カットの強さの差の元はまだ分からない。

## 3. graphdraw-domain

- 根の下界は同じ: 当方 13023.9 (4T)、HiGHS 13016。差は木の中で生まれる。
- HiGHS は木の中で 3 回再スタートする (問題は縮まず 865 行・254 列のまま)。1T では 5405 ノードまで 13016 のままで、再スタートの後に 13208 (9846 ノード)・13762 (19669 ノード) と伸び、60 秒で 14068。
- 当方の 1T は 60 秒・51900 ノードで 13042。木の中の再スタートは、守りの `K` (新たな固定がなく、効いているカットが max(50, 0.1 × 行) = 86 本に足りない。効いているカットは 35〜40 本) で全部止まっている。
  - `ENOMOTO_T_MIP_TREE_RESTART_GUARD_KCUTS=0`・`KFRAC=0` にすると、次の守り `R` で止まる (1T 13044、4T 13410)。
  - 守りを全部外す (`ENOMOTO_MIP_TREE_RESTART_GUARD=-`) と、1T は 3 回・4T は 2 回以上再スタートし、下界は 1T 13042 → 13093、4T 13701 → 14089 (HiGHS 4T 14608)。
  - 再スタートの後の根の下界は 13016 で、最初の根と同じ。
- 強分枝の量は同じくらい (当方 1T 46036 反復、HiGHS 54217 反復)。
- 4T では、1 本のスレッドの経過の行の下界 (53 秒で 14157) が、全体の下界 (60 秒で 13701) よりずっと高い。ほかのスレッドの開いたノードが全体の下界を下げている。

## 4. cost266-UUE

- HiGHS とはほぼ互角 (4T 当方 2.2675e7・2.2808e7・2.2993e7 / HiGHS 2.2742e7・2.2610e7・2.2973e7)。負けは native-milp (4T 2.2875e7) に対してだけ。
- HiGHS の前処理の後の問題を当方で解いても、下界は 2.2527e7 で、元の問題の 2.2675e7 より低い (res_hp.jsonl)。

### 3.1 HiGHS の再スタートを切ったとき (mip_allow_restart=false、res_hnr.jsonl・hlogs/hnr*)

| | 1T ×1 | 1T q1 | 4T ×1 | 4T q1 |
|---|---|---|---|---|
| HiGHS (再スタートあり) | 14068 | 13974 | 14608 | 15161 |
| HiGHS (再スタートなし) | 13492 | 13421 | 13598 | 13971 |
| 当方 (既定) | 13042 | 13038 | 13701 | 13110 |

- 再スタートは HiGHS の伸びの元の 1 つ (1T で約 550〜580、4T で約 1000〜1200)。
- 再スタートなしの HiGHS でも 1T で当方より約 400〜450 高い。木の側 (分枝・ノードの選び方・ノードの後の固定・伝播) の差も残る。

### 3.2 当方の木の側: 潜り方と再スタートの組み合わせ (60 秒・種 1、res_var.jsonl)

`DFSBB=0` は 0.1.7 までの潜り方 (既定の `2` は HiGHS 型)。「守りなし」は `ENOMOTO_MIP_TREE_RESTART_GUARD=-`。

| 形 | 1T ×1 | 1T q1 | 4T ×1 | 4T q1 |
|---|---|---|---|---|
| 既定 | 13042 | 13038 | 13701 | 13110 |
| 守りなし | 13093 | 13083 | 14089 | - |
| DFSBB=0 | 13128 | 13126 | 13412 | - |
| DFSBB=0 + 守りなし | **14769** | **15801** | 14112 | 14804 |
| HiGHS (再スタートあり) | 14068 | 13974 | 14608 | 15161 |

- 1T は 2 つを組んだときだけ大きく伸び、HiGHS を越える。どちらか 1 つでは +50〜90 だけ。
- 組んだ形の 1T では、再スタートは 6.6 秒の 1 回だけ。その後の木は開いたノードの数がほぼノードの数と同じ (17221 ノードで開いているもの 17001)。下界優先に近い探し方で、下界が 13144 (18.6 秒) → 14769 (60 秒) と伸び続ける。
- 4T は守りなしだけで 14089 まで伸び、DFSBB=0 を足しても 14112 (q1 は 14804)。
- 組んだ形の 4T の最大メモリは 229 MB (既定 4T は約 230 MB)。

## 5. mod011 の (a): HiGHS の Dual-fixing probing (規則 20) の中身

出典: HiGHS v1.16.1 (MIT)、`highs/mip/HighsImplications.cpp` の `HighsImplications::computeImplications`、`highs/mip/HighsDomain.cpp` の
`HighsDomain::DualFixProbingPropagation::propagate`・`propagateZeroCosts`、`highs/mip/HighsDomain.h` の `struct DualFixProbingPropagation`、
規則の番号は `highs/lp_data/HConst.h` の `kPresolveRuleDualFixProbing` (20 番目)。読んだだけで、写してはいない。

- probing で 2 値の列を 0・1 に置いて伝播するとき、その部分問題の中でも双対の固定をかける。
  - 伝播で冗長になった行 (片側が満たされたままになる行) を数え、その行が列に掛けていたロックを外す。費用が 0 以上で下側のロックが全部外れた列は下限に、費用が 0 以下で上側のロックが全部外れた列は上限に固定できる。
  - 費用が 0 でない列は、その場で固定する。費用が 0 の列は向きを覚えておき、ほかの probing と向きが食い違わないときだけ固定する (`zeroCostDirections_`)。
  - こうして得た固定から先の含意は「安全でない」(どの実行可能解でも成り立つわけではなく、最適な解の 1 つで成り立つ) として印をつける (`unsafeStackStart`)。2 値の列への含意は仮の clique (`recordTentativeCliques`) として控える。
- 0 と 1 の両方の probing で x_k の値が x_i と同じ (または逆) に決まれば、x_k = x_i (または 1 − x_i) として片方を消す。mod011 の x(i+48) = x(i) はこれでできる。
- 当方の probing (前処理の LCG の probing・PRELCG) は伝播だけで、部分問題の中の双対の固定 (ロックの数え) はしない。当方の双対の固定・支配列は全体の問題に一度かけるだけ。足りないのは「probing の部分問題の中の双対の固定」とみる。

## 6. graphdraw-domain の組 (DFSBB=0 + 守りなし) の害と得の地図 (HEAD5 の依頼、2026-12-28)

### 6.1 graphdraw と同じ型の問題の選び方 (`tools/pick_lbstall.py`、先に決めた)

rel240f (当方 def_t1) と rel240d (HiGHS highs_t1) の 1T・600 秒・種 1 の記録から、次を全部満たすものを機械的に選ぶ:
1. 当方が時間切れ。
2. 当方の解が HiGHS 以上に良い (最小化の向きで、当方の解 ≤ HiGHS の解 + 1e-6 × 目的の大きさ)。
3. 当方の下界が HiGHS より目的の大きさの 0.1% を越えて低い ((HiGHS の下界 − 当方の下界) / max(|当方の解|, |HiGHS の解|, 1) > 1e-3)。

当てはまるのは 19 問 (`lbstall19.txt`、下界の負けの大きい順): traininstance2 k1mushroom graphdraw-domain thor50dday sorrell3 comp21-2idx neos-5107597-kakapo neos-1456979 neos-4763324-toguru var-smallemery-m6j6 atlanta-ip milo-v12-6-r2-40-1 rocII-5-11 blp-ar98 blp-ic98 seymour sp97ar mas74 gen-ip054。

### 6.2 計測の形

- P58 と 19 問を合わせた問題 (重なりは除く) × 既定 / 組 (`ENOMOTO_MIP_DFSBB=0 ENOMOTO_MIP_TREE_RESTART_GUARD=-`)、1T・×1・60 秒・種 1、版 8337328007。
- 腕の順は問題ごとに入れ替える (`jobs_map.json`)。
