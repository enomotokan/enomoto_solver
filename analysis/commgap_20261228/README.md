# commgap: 商用ソルバーが短く解き、当方が 600 秒で解けない問題の原因分け (2026-12-28、HEAD5 の依頼、Gkoa)

まず調べだけ (計測なし)。手元の記録と公開の表 (Mittelmann) を突き合わせる。

## 1. 一覧の作り方 (`list.py` → `list.txt`)

- 当方: analysis/rel240f_20261223 の def_t4・def_t1 (版 6e171bfd5、種 1、600 秒、mip_rel_gap = 0)。
- 公開の表: analysis/bench_pos_20261202/raw/modified.*.res (2026-11-20 版、12 スレッド・7200 秒、Ryzen 9 5900X)。秒は表のまま (橋の係数で直さない)。
- 手元の HiGHS・SCIP: analysis/rel240d_20261209 の highs_t4 (HiGHS 1.16.1、4T)・scip_t1 (SCIP 10.0.2、1T)、600 秒、種 1。
- 最適値: analysis/rel240c_20261204/solu.json。
- 条件: 当方 4T が 600 秒で解けず、COPT が表で 120 秒以内に解いた問題。**41 問** (うち Optverse も 600 秒以内が 29 問)。
- 手元の HiGHS 4T が 600 秒で解いたのは 9 問 (brazil3・csched007・k1mushroom・neos-2075418-temuka・neos-3216931-puriri・neos-4763324-toguru・
  nexp-150-20-8-5・s250r10・satellites2-60-fs、FVQq の「HiGHS より遅い問題」と重なるので印だけ)。手元の SCIP 1T が解いたのは k1mushroom だけ。
  **残りの 32 問は手元の HiGHS・SCIP も 600 秒で解けない**。これを主に見る。
- 当方 1T が解いたのは triptim1 だけ (294 秒。4T は暫定解なしで時間切れ)。

## 2. 型 (4T の終わりの記録から)

- 主ずれ = |暫定解 − 最適| / |最適|、双ずれ = |最適 − 下界| / |最適| (最適が 0 なら差そのもの。初めの版は max(1, |最適|) で割っていて、最適が 1 未満の nattai・niemur・s250r10 を小さく見せていたので直した)、根閉 = (根の下界 − 根の LP の値) / (最適 − 根の LP の値)。
- 型: (a) 解は出ているが下界が動かない (双ずれが大きい)、(b) 解が出ない・悪い (主ずれが双ずれ以上)、(c) 根や LP が重くて木に入れない
  (根の LP が 60 秒を超えるか、ノードが 1 以下)、(d) ノードは回るが多すぎる (両方のずれが小さく、ノードが 2 万を超える)。
  list.py の仮の当てを、数を見て手で直した (graphdraw-domain・neos-5107597-kakapo・traininstance2 はノードが多いが双ずれが 27〜100% なので a、
  proteindesign122trx11p8・neos-4647030-tutaki は両方のずれが 1% 以下だが主ずれの方が大きいので b)。
- 列の意味は list.txt の頭。COPT〜SCPCO は表の秒 (× は 7200 秒で解けず)、hl4・sc1 は手元の 600 秒。

| 型 | 数 | 問題 (太字は手元の HiGHS 4T が解く = FVQq と重なる) |
|---|---|---|
| a 下界が動かない | 15 | co-100 (双 36%)、graphdraw-domain (27%、78 万ノード)、**k1mushroom** (24%、根の LP 23 秒)、map10 (15%)、map16715-04 (151%)、neos-3555904-turama (19%)、neos-4300652-rahue (96%)、**neos-4763324-toguru** (6%)、neos-5107597-kakapo (81%)、neos-5188808-nattai (100%、下界 0)、neos-5195221-niemur (100%、下界 0)、proteindesign121hz512p9 (2.4%)、**satellites2-60-fs** (53%)、splice1k1 (314%)、traininstance2 (100%、17 万ノード) |
| b 解が出ない・悪い | 13 | 解なし: neos-2746589-doon、neos-3988577-wolgan (**実行不能の問題**、solu.json が inf。要るのは実行不能の証明)、peg-solitaire-a3 (下界は最適)、triptim1 (下界は最適、1T は解く)。悪い: academictimetablesmall (主 41 = 4100%、下界は最適)、**brazil3** (408%)、**neos-3216931-puriri** (98%、初解 200 秒)、satellites2-40 (195%)、neos-848589 (24%、7 ノード)、**nexp-150-20-8-5** (11%)、**s250r10** (31%、6 ノード)、proteindesign122trx11p8 (0.9%、双 0.8%)、neos-4647030-tutaki (0.01%、双 0.002%) |
| c 根・LP が重い | 7 | **neos-2075418-temuka** (**実行不能の問題**、根の LP 305 秒)、ns1644855 (162 秒、解なし、下界は最適)、ns1760995 (197 秒)、savsched1 (475 秒)、supportcase19 (根の LP が終わらない、解なし)、supportcase42 (261 秒)、neos-4532248-waihi (63 秒、416 ノード、双 88%) |
| d ノードが多すぎる | 6 | blp-ic98 (主 0.8%・双 1.4%、13.5 万ノード)、**csched007** (双 1.1%、23 万)、n3div36 (双 4%、4 万)、radiationm18-12-05 (0.01%、5.5 万)、uccase12 (双 2.3e-6、3.7 万)、uct-subprob (双 4.8%、16 万) |

- 差の許しの注意: 当方の rel240f は mip_rel_gap = 0 で、商用の既定は 1e-4 (COPT の RelGap)。uccase12 (ずれの和 2.3e-6) は 1e-4 なら解けた扱いになる
  (いつ 1e-4 を切ったかは記録にない)。neos-4647030-tutaki (1.2e-4)・radiationm18-12-05 (1.7e-4) は 1e-4 の直前。表の COPT との差のうち 1〜3 問はこれ。
- 暫定解が出ない問題と NESTHS (cmflsp50・doon・irish で効く): 解なしは doon・peg-solitaire-a3・triptim1 (4T だけ)・ns1644855・supportcase19 の 5 問
  (wolgan・temuka は実行不能なので解探しの対象でない)。doon は効くと分かっている。peg-solitaire-a3・ns1644855・triptim1 は下界がもう最適なので、解が出れば
  そのまま解ける。ns1644855・supportcase19 は根の LP が重く、解の前に木に入れないので、NESTHS が根の LP を待たずに回るかで見込みが変わる。
  NESTHS の `n`・`c`・`p` はサブ MIP の打ち切り値が無限のときだけ、`r` は外側に暫定解がないときだけ働く (src/mip/heuristics.rs・separation.rs の条件) ので、
  悪い暫定解を持つ b の 9 問 (academictimetablesmall・brazil3・puriri・satellites2-40・neos-848589・nexp・s250r10・proteindesign122・tutaki) では変わらない。

## 3. 型ごとの構造と技術 (analysis の記録を読んだもの。計測なし。[推] は推測、ほかは記録の事実)

先に 2 点。(1) 一覧は 12-23 の版の数で、その後の既定 (ROOTLP_CRASH=t・CLQEXT_COVERED・PAIRROW 12-25、DWBOUND・G5SEQ 12-27) が効く問題がある
(supportcase42 の 4T の根の LP 約 260 → 20 秒、ns1760995 の前処理 28 → 3 秒、savsched1 の下界 465 → 1104、kakapo・rahue の下界)。
(2) 1e-4 の許しで解けた扱いになるのが uccase12・radiationm18-12-05 (と tutaki が直前)、csched007 は 12-25 の先端の 4T で 376・536 秒で解いた記録がある。
この 3〜4 問は、今の既定・同じ許しで測り直すと一覧から外れる見込み。

### 3a. 型 a (15 問)。根の相対ずれ (rel240f の def_t4 の root_bound と solu.json) 25% を境に 2 群

- **群 2: 根は近いのに木で動かない (分枝・対称性)** 5 問
  - proteindesign121hz512p9 (根 2.6% → 終わり 2.4%): 集合分割 + 定義の等式の目的 1 項、行 223 本。試したもの: CLQTAB (時間だけ増えて切)、core の役は目的 1 項で作れず。
    [推] 目的の変数の展開、集合分割の行での分枝 (GUB)。
  - neos-4763324-toguru (6.8 → 6.0%): p-center の min-max。LIFTSPP=m は既定で効く (根 1121 → 1484)、残りは木 (worse_dual3 の 2・4 節)。
    [推] 半径の段による再定式化、目的 z での分枝・目的値の二分。
  - map10 (19.4 → 15.4%): 0-1 118 列・連続 1.8 万の施設配置。ノードあたりの下界の伸びが HiGHS の 1/59 (boundgap の 8.1・8.3 節)、規則 15 の締めは種で割れる
    (rootlpgap の 5・6 節)。[推] 全 0-1 列の強分枝、Benders。
  - neos-3555904-turama (19.5 → 19.3%): 0-1 だけ、11×11 の塊 1529 個、前処理の後オービトープ 55。根のカットは全く動かない (lpstrong の 7 節)。
    PRBCLQ・LIFTSPP・CLQCOVER は効かず。COPT 13 秒・HiGHS/SCIP 時間切れ。[推] オービトープの不等式・完全な orbitopal fixing、同じ形の塊の DW。
  - k1mushroom (23.8 → 23.6%): bin packing + ナップサック、目的は整数 1 列。根は HiGHS より強いが、HiGHS は暫定解の後に 4.1%・58.9% の列を固定して
    再スタートし下界を上げる。当方は新しい固定が 0 (unsolved18 の 1 節、restartredo の 4 節)。固定の出どころは特定できていない (rootfix の 3 節)。
- **群 1: 根が最初から遠い (定式化・カットの力)** 10 問。うち satellites2-60-fs・traininstance2・graphdraw-domain は HiGHS の根も同じく弱く、実際の差は木と再スタート
  - co-100 (根 62%): bin packing 91%、861 個の塊。CP-SAT の core で 0.90M → 2.32M (core の 2.5 節) だが、当方の core の役は 2220 止まりで閉じた (core の 5.3・6.3 節)。
    [推] 塊ごとの列生成・Lagrange (この問題の DW の記録はない)。
  - splice1k1 (314%): k1mushroom と同じ形、密。CP-SAT の bool_core −526 対 LP −1553。当方の core は根の LP が 60 秒で終わらず呼べない (core の 5.3 節)。
  - map16715-04 (163%): map10 と同じ形。CP-SAT は 54〜77 秒で証明 (cpsatgap)。
  - neos-4300652-rahue (100%): 13 ブロック。元の問題に 82 生成元があるが前処理の後は 0。DWBOUND (12-27 既定) の値は 1 回目から伸びない (dwagg)。
  - neos-5107597-kakapo (96%): 順序型の大 M 98%、単一機械。PAIRROW (12-25 既定) で 1T 300 秒の下界 330 → 1001。PATHTIGHT は 327 → 442 で閉じた (pathcut)。
  - neos-5188808-nattai (100%): 固定費用の網 (0-1 156)。下界の専用の調べはない。[推] MCF の分離器が固定費用網型を外している (cutsurvey の 1.1 節) ので確かめる。
  - neos-5195221-niemur (100%): 連続 2 列の min-max。CLQACT で下界 0 → 最適の 71% まで上がったが、伝播で解が悪くなり既定にしなかった (worse_dual3 の 5・7 節)。
  - satellites2-60-fs (53%、HiGHS の根も同じ): 元の問題に 130 生成元、前処理の後は 0。HiGHS は解析的中心で 42.6% を固定して再スタートし 60 秒で解く。
    試作 HO4_ACFIX=d は 1T 215 秒で解いたが、強分枝と組んだ hso の組で P 1.025 と遅く外した。ACFIX=d 単独の広い組の計測はない (rootfix、rootrestart)。
  - traininstance2 (100%、HiGHS の根も 0): 順序型の大 M 44%。HiGHS は根 1 回・木 4 回の再スタートで列 2120 → 1337、下界 25434。当方は守り K で再スタートしない。
    守りを外すだけの形は下界が変わらず害で閉じた (boundgap の 8.4〜8.6 節)。IMPLBD_RAW は 0 → 約 2.3 万で閉じた (viagg の 4 節)、INTPROBE は 0 → 1104 (判断待ち)。
  - graphdraw-domain (34%): 0.2.1 は固定 0 のまま木で再スタート (プールと疑似費用を持ち越し) して 504 秒で解いたが、先端では起きない (worse_dual の 8 節)。DW は LP と同じ。

### 3b. 型 c (7 問)

- neos-2075418-temuka (実行不能): 前処理 64.6 秒 (HiGHS 14.2)、成果のない LCG に 303 秒 (unsolved18 の 1 節)、1 反復が HiGHS の 2.5 倍で FTRAN の結果の 86% が屑
  (lpperiter の 1・2 節)、4T でもメモリの見張りで同時実行の写しなし (racewait の 2 節)。LCGZERO=pl・LU の屑を捨てる札 (根の LP 315 → 84 秒) は P58 で害か中立で閉じた。
- ns1644855 (下界は最適、解なし): 全行等式の割り当て。単体法の反復 1.7 倍 × 1 反復 1.8 倍 (bighighs の 2.2 節)、LU の再分解が 17 倍 (nslp/lu の 5 節)、内点法は因子が上限超え。
  目的 0 の求解なら約 30 秒で解が出る。ZEROSIDE の 4T 版は効いたがほかに害 (zeroside の 4・6・7 節)。
- ns1760995: 前処理の後が 59.5 万行 (HiGHS 2.6 万)。CLQEXT_COVERED (12-25 既定) で前処理 28 → 3 秒。根の LP の反復が行の並びだけで 12.4 万 ↔ 6.3 万と揺れる (bab6iter の 12 節)。
- savsched1: 内点法 + クロスオーバーの押し出し 247 秒 (超基底 20 万本、ipmprof の 1・3 節)。XO_PUSH_RACE は単独の LP では効くが MIP の根の道は変わらない。
- supportcase19: 1.1 万行 × 143 万列。内点法が 74 反復から停滞 (IPX は 64 反復で収束)。src/simplex/sifting.rs はあるが条件 (行の非零の平均 1000 以上) に当たらず、MIP の根では使わない。
- supportcase42: 自由列 1026 本を最小添字で入れ、LU の作り直し 2398 回 (lpperiter の 4 節)。ROOTLP_CRASH=t (12-25 既定) で 4T の根の LP 254〜273 → 19〜20 秒。
- neos-4532248-waihi: 大 M の行 8.3 万本、根のカット 8 回で 314 秒。HiGHS は根のサブ MIP の解 → 被約費用で 42% 固定 → 再スタートを 4 回 (waihi_20261211)。
  OBJUB (`kcpno`) は前処理の後を 84204 → 7455 行に縮め種 1 で下界 15 → 21、既定は切 (objub の 8・10.1 節)。

### 3c. 型 d (6 問) と型 b (NESTHS で動かないもの)

- d: uccase12・radiationm18 は許しの差、csched007 は 600 秒の境目。残る blp-ic98 (狙った試作の記録なし)・n3div36 (COPT 18 秒・HiGHS 7068 秒、支配される 0-1 列 1518 本を判定で捨てている、
  cpsatpre の 4 節)・uct-subprob (根のラウンドの上限で止まり、長く回せば根が 19.6 → 25.2%、cutsurvey の 1.4 節)。radiationm18・uccase12 も HiGHS との差は木の中の再スタートと
  その後の表のカットの作り直し (boundgap の 8.3・8.4 節、treebound の 6 節)。
- b のうち NESTHS で動かないもの:
  - academictimetablesmall (下界 0 = 最適): HiGHS は木のサブ MIP で 206 まで下げ、当方の RINS・local branching・proximity は 0 ノードで時間切れ (heurgap の 1 節)。
  - brazil3: 目的 1 列の min-max。DW の根は 100% 閉じる (dwscan の 7.2 節)。目的の二分は turia でしか試していない (structheur/minmax)。
  - puriri: 0.2.1 では根の locks のサブ MIP が 81380 を出した。既定の SCIPGATE=os (locks 系は暫定解がないときだけ) で道が閉じている見込みがあるが、比べの記録はない。
  - satellites2-40: 解は再スタートで付いてくる型 (60-fs と同じ)。ACFIX=d は 1/6 だけ最適 (acfix の 1 節)。
  - neos-848589・s250r10: 根のカット・根の LP が長い間に解探しが回らない。s250r10 は暫定解なしの形の RENS (固定率 0.8) が当たるが、早い悪い解があると
    暫定解ありの形 (0.6) になって止まる (heavyroot の 5・5.1 節)。
  - nexp-150-20-8-5: HiGHS は木の中の RENS で最適解。当方のサブ MIP は大半が 0 ノード (treeinc の 9.2・9.3 節)。
  - triptim1 の 4T だけの失敗は根の LP の解き方 (内点法 + クロスオーバーが勝って端数の多い頂点に着く)。ROOTSEQ・G5SEQ_CONT=q で守れる (deep_triptim1 の 0 節、unowned)。
- 実行不能の 2 問 (wolgan・temuka) は証明の速さの問題。wolgan は同一ブロックを集約した DW で 9.6 秒で示せる記録がある (dwscan の 7.2・7.3 節)。

## 4. 3 問以上に効きそうな技術 (見込み ÷ 手間の順、1 問だけの手は除く)

0. 先に (技術ではない): 今の既定・許し 1e-4 の腕も付けて、この 41 問を 4T 600 秒で測り直す。3〜4 問は一覧から外れ、型 c の数も変わる見込み。
1. **下界の側にだけ使う含意** (CLQACT・IMPLBD_RAW の得を、伝播 (解の側) から切り離してカット・ノードの下界にだけ使う)。
   対象: niemur・traininstance2 (記録で下界が大きく上がった 2 問)、nattai・rahue・kakapo [推]。手間は小〜中 (試作のコードの組み替え)。
   閉じた形: CLQACT・IMPLBD_RAW をそのまま入れる形 (解が悪くなる)。
2. **悪い暫定解があってもサブ MIP を強く回す** (NESTHS の `n`・`c` を打ち切り値のあるサブ MIP にも、暫定解なしの形の RENS・locks を悪い解の下でももう一度、固定率は前の結果で二分)。
   対象: academictimetablesmall・nexp・puriri・neos-848589・s250r10・satellites2-40・brazil3。手間は小 (条件の変更が主)。
   閉じた形: 「安い解しかない間は暫定解なしの形で回す」(heavyroot の 5.4・6 節、4T の揺れで得を示せず)。puriri は SCIPGATE=os と =0 の比べから。
3. **暫定解の後の固定を増やして元の問題からかけ直す再スタート** (解析的中心・カットの各ラウンドの被約費用・開いたノードに共通の境界で固定し、打ち切り値つきで前処理をやり直し、
   再スタートの後に表のカットを作り直す)。対象: k1mushroom・satellites2-60-fs・satellites2-40・traininstance2・graphdraw-domain・waihi・radiationm18・uccase12。
   手間は中 (ACFIX・OBJUB の試作がある)。閉じた形: 固定 0 でも再スタート・守り K を外すだけ (boundgap の 8.6 節)、hso の組 (rootrestart)。ACFIX=d 単独と OBJUB `o` の延長は未測。
4. **根の LP を待たない解探しと、4T の根の LP の間の資源の配り方** (FJ・Local-MIP・目的 0 の求解を根の LP と並べる。メモリの見張りが断る写し・コアの取り合いの見直し)。
   対象: ns1644855・supportcase19・ns1760995・waihi・s250r10・temuka (資源)。手間は中。閉じた形: ZEROSIDE の 4T 版 2 (ns1644855 に効くがほかに害、入る条件の工夫が要る)。
5. **根の LP の道の改良** (内点法のクロスオーバーを LU を育てながら押し出す・停滞の調べ、双対単体法の屑の捨て方と自由列の扱いを根だけに門つきで)。
   対象: savsched1・supportcase19・ns1644855・waihi・temuka・ns1760995。見込みは大きいが手間も大 (ipmprof の 5 節の候補 3・4・6、どれも未作成)。
   閉じた形: LU の屑を捨てる札を全体に入れる形 (P58 で中立〜害、lptinyx)。

入れなかったもの: 目的の変数の展開と core 型の下界 (splice1k1・k1mushroom・proteindesign121・co-100 の 4 問。CP-SAT の core が効く記録はあるが、
LP の双対に積む形は閉じていて、LP と独立に回す形は手間が大きい。6 番目)。選言での分枝・時間窓の伝播 (kakapo・traininstance2・graphdraw-domain、記録なし)、
前処理で消える対称性を元の問題で使う (rahue・satellites2-60-fs の 2 問)、Benders (map10・map16715-04・nattai、記録なし) は根拠が推測だけ。

## 5. 案 1 の下調べ: CLQACT・IMPLBD_RAW の過去の記録 (HEAD5 の依頼。記録を読んだだけ、計測なし)

記録: CLQACT は analysis/clqprb_20261112.md の 10・12 節と analysis/worse_dual3_20261212/README.md の 7 節、IMPLBD_RAW は analysis/viagg_20261226/README.md の 4 節。

- **CLQACT** (`ENOMOTO_MIP_CLQACT=1`): 最初の前処理の後に 1 回、行の活動量をクリーク分割で見て、0-1 列の係数と右辺・0-1 以外の列の境界を締める。問題そのものを変えるので、
  根の LP・前処理の後の道・ヒューリスティクスの近傍もすべて変わる。
- **IMPLBD_RAW** (`ENOMOTO_MIP_IMPLBD_RAW`): implied bound のカット `x_k ≥ d y` で、d ≥ 1e4 のため捨てていたものを吸収なしで入れる (係数の幅 1e6 まで)。カットだけで、問題は変えない。

| 札 | 問題 | 上限・スレッド・種 | 下界 (切 → 入) | 暫定解・時間 (切 → 入) |
|---|---|---|---|---|
| CLQACT | neos-5195221-niemur (最適 0.00384) | 600 秒・1T・種 1 | 0 → 0.00272 (最適の 71%) | 解 0.00502 → **0.0484 (悪化、約 10 倍)**、ノード 4504 → 502 |
| CLQACT | physiciansched6-2 | 根の LP | 47422.5 → 49023.5 (最適 49324) | 58 問 × 3 種で 0.69 倍 (速い。clq は種 3 で時間切れ → 29.0 秒) |
| CLQACT | neos-3656078-kumeu | 600 秒・種 1 | −18293.2 → −15051.9 (根の LP −18345.7 → −16185.0) | 解 −12424.9 → −12450.4 (ほぼ同じ)、根の LP まで 74.5 → 17.0 秒 |
| CLQACT | atlanta-ip | 600 秒・種 1 | 81.3746 → 81.4129 | 解 94.0097 → 94.0100 (同じ) |
| CLQACT | roll3000 | 58 問 × 3 種 | 11098.171 → 11098.206 (根の LP) | **1.21 倍に遅い** (44 秒前後 → 時間切れ・44.9・56.9 秒)。P58 1T の解けた数 48 → 47 はこれ |
| CLQACT | neos-3988577-wolgan | 600 秒・種 1 | 119 → 119 (係数 28800 を締めても動かない) | 根の LP 49 → 67 秒 (遅い)、両方解なし (実行不能の問題) |
| CLQACT | nattai・cost266-UUE・bnatt400/500・neos-827175・uccase9 | 根の LP | 変わらず (nattai は境界 4752 を締めても根の LP は同じ) | — |
| CLQACT | 全体 | P58 + lcgproof 60 秒 | — | 1T 0.997 (解けた数 48 → 47)、4T 0.995 (53 → 53)。58 問 × 3 種で +0.1% [−3.7%, +4.3%]・解けた数 127 → 124 (働かない問題の揺れ) |
| IMPLBD_RAW | traininstance2 | 300 秒・1T/4T・種 1〜3 | 0 → 21630〜24661 (6 走とも)。ギャップ 100% → 67〜71% | 解 1T 75970 → 74980、4T 76960 → 73150 (どちらも**良くなる**) |
| IMPLBD_RAW | traininstance6 | 300 秒 | 1T: ギャップ 95〜100% → 65〜76% (3 種とも) | 4T の解く時間 127.6 → 148.0・272.8 → 56.0・155.3 → 274.8 秒 (種で割れる) |
| IMPLBD_RAW | lotsize | 300 秒 | ギャップ 1T 12.2 → 6.6・3.6 → 8.6・5.6 → 4.7%、4T 3.7 → 2.9・2.8 → 3.5・5.9 → 3.3% | 種で割れる |
| IMPLBD_RAW | cost266-UUE | 300 秒 | ギャップ 1T 9.3 → 7.8・8.1 → 10.4・6.8 → 7.0%、4T 4.8 → 5.2・6.1 → 6.8・6.3 → 5.8% | 種で割れる |
| IMPLBD_RAW | ci-s4 | 300 秒 | 1T 種 1 ギャップ 27.8 → 31.2% (悪い) | 4T 115.2 → 142.1・123.5 → 139.2・169.6 → 103.2 秒。1T 種 2 は 222.7 秒 → 時間切れ、種 3 は時間切れ → 288.7 秒 |
| IMPLBD_RAW | rocI-4-11 | 300 秒 | 1T は 83.9% のまま | **4T 111.3 → 181.3 秒、83.9% → 246.1 秒、136.9 → 143.8 秒 (遅い)** |
| IMPLBD_RAW | 全体 | 差のある 6 問 × 3 種 | — | 時間の比 1T 1.015・4T 0.962、解けた数 1T 1/1・4T 8/9。P58 では根でカットが入る問題 0 |

- 読み: 「解が悪くなる」がはっきりあるのは **CLQACT の niemur だけ** (解 約 10 倍)。原因の記録は niemur ではないが、同じ PRB 系の nursesched の調べ
  (worse_dual3 の 7 節の PRBCLQ) では、根の LP が変わって RINS の近傍が別物になり解を見つけなくなる、という道筋だった。CLQACT のもう 1 つの害は roll3000 の時間。
- IMPLBD_RAW は解は悪くしない (traininstance2 は解も良い)。閉じた理由は、解ける問題の 4T の時間が種で割れる (rocI-4-11・ci-s4・traininstance6) ことと、P58 で根に入る問題が 0 で得が示せないこと。
  3・4 節で「解の側の害で閉じた」と書いたのは CLQACT についてだけ正しく、IMPLBD_RAW は「解ける問題の 4T の時間の揺れ・害で閉じた」と読む。
- 案 1 の形への含み:
  - CLQACT: 問題を変えずに、締めた行をカット (LP にだけ入る行) として入れる形なら、ヒューリスティクスが見る問題 (前処理の後) と近傍は変わらない。
    下界の得が出たのは niemur・physiciansched6-2・kumeu。nattai・rahue・kakapo は記録上、動かない・当たらない (nattai は根の LP が同じ、rahue・kakapo は締める対象に出てこない)。
    4 節で挙げた nattai・rahue・kakapo の見込みは記録で裏付けられず、取り下げる。
  - IMPLBD_RAW: もともとカットだけなので「下界の側にだけ」はすでに満たしている。残る課題は 4T の時間の揺れで、入る条件 (根の下界が 0 のまま、など) で絞る形。
  - 3 問以上という条件では、確かな対象は niemur・traininstance2・traininstance6・physiciansched6-2・kumeu の 5 問 (commgap の一覧に入るのは niemur・traininstance2 の 2 問)。

## 6. 測り直し (HEAD5 の依頼 0): 先端の版で 41 問を rel_gap 1e-4 で (`run.py jobs_cg.json` → `res_cg.jsonl`、`cmp.py` → `cmp.txt`)

- 版 92308572d2 で固定 (worktree es_cg)。4T・600 秒・種 1、`ENOMOTO_MIP_REL_GAP=1e-4`。順は COPT 60 秒以内と型 a・b を先に流した。
  6900 秒の上限で 2 度切れたので、同じ版・同じ台本で続きを流した (boot_id は通して同じ)。
- 比べる相手: rel240f の def_t4 (版 6e171bfd5、rel_gap 0、種 1、600 秒)。揺れは `analysis/*_202612*/` の 4T 既定・600 秒以上・rel_gap 指定なしの記録で、解けた回数を数えた (`cmp.txt` の「過去」)。
- 確かめ: 「改善+許し」に見えた 2 問を同じ版 92308572d2・rel_gap 0 で流した (`jobs_cg0.json` → `res_cg0.jsonl`)。

### 結果: 41 問のうち 8 問が 600 秒以内に終わった (最適 7、実行不能の証明 1)

| 問題 | 型 | 旧 (rel_gap 0) | 新 (rel_gap 1e-4) | 過去の 4T 既定 | 分け |
|---|---|---|---|---|---|
| neos-4647030-tutaki | b | 時間切れ、終わりの gap 1.21e-4 | 534 秒、gap 1.9e-5 で止まる | 0/9 | 許し |
| uccase12 | d | 時間切れ、gap 2.3e-6 | 38 秒、gap 5.1e-5 で止まる | 0/12 | 許し |
| neos-4532248-waihi | c | 時間切れ、双対のずれ 0.88 | 340 秒、gap 1e-4 で止まる | 0/30 | 許し (下に) |
| ns1760995 | c | 時間切れ、gap 4.4 | 499 秒、gap 1e-4 で止まる | 0/25 | 許し (下に) |
| neos-3988577-wolgan | b | 時間切れ | 159 秒で実行不能 | 0/9 | 既定の改善 |
| triptim1 | b | 時間切れ (解なし) | 240 秒 (初解 239.7 秒、gap 1.6e-16) | 1/23 | 既定の改善 (揺れの疑い残る) |
| graphdraw-domain | a | 時間切れ | 567 秒、gap 1e-4 | 8/14 | 揺れ |
| k1mushroom | a | 時間切れ | 25 秒、gap 0 | 4/12 | 揺れ |

- waihi・ns1760995 は、同じ版で rel_gap 0 にすると **どちらも時間切れ** (waihi は下界 12.87 のまま (最適 61.6)、ns1760995 は解 −258.3・下界 −1247.9 (最適 −549.2))。
  1e-4 の版との差は終わりの gap の判定だけではなく、木の途中の刈り (下界が暫定解の 1e-4 以内のノードを捨てる) や、それで変わる 4T の道筋が効いている。
  種 1 本ずつなので刈りの効きと 4T の揺れは分けきれないが、版の差でないことは確か。よって「許し」に入れる。
- triptim1 は最初の解が出た直後に終わる問題 (初解 239.7 秒 → 終わり 240.0 秒)。過去の 4T 既定 23 回で解けたのは 1 回だけで、rel240f の 1T (294 秒) と同じく、解が見つかるかどうかの揺れが大きい。
- 分けのまとめ: **許し 4 問 (tutaki・uccase12・waihi・ns1760995)、既定の改善 2 問 (wolgan・triptim1)、揺れ 2 問 (graphdraw-domain・k1mushroom)**。

### 残った 33 問

- 解けないまま。終わりの値の動き (旧 → 新、主ずれ・双ずれは最適値との相対の差):
  - 良くなった:
    - blp-ic98 (双ずれ 1.4e-2 → 3.7e-3)
    - s250r10 (主ずれ 0.31 → 3.7e-4)
    - toguru (主ずれ 1.7e-2 → 0、双ずれ 6.0e-2 → 1.7e-2)
    - kakapo (主ずれ 0.46 → 0.027)
    - map10・map16715-04・satellites2-60-fs (主ずれ → 0)
    - n3div36・rahue・nattai・brazil3 (主ずれが縮む)
  - 悪くなった:
    - csched007 (主ずれ 1e-14 → 2.9e-3、双ずれ 1.1e-2 → 2.9e-2)
    - uct-subprob (主ずれ 6.4e-3 → 2.6e-2、双ずれ 4.8e-2 → 8.3e-2)
    - splice1k1 (主ずれ 0.15 → 0.54)
    - nexp-150 (主ずれ 0.11 → 0.18)
    - co-100 (双ずれ 0.36 → 0.42)
    - academictimetablesmall (解 41 → 55 倍)
  - ほぼ同じ: 解なしの 5 問 (doon・temuka・ns1644855・peg-solitaire-a3・supportcase19)、puriri・turama・supportcase42・traininstance2・proteindesign121・122・radiationm18・savsched1・satellites2-40 (主ずれは縮むが終わりの gap は広がる)・niemur。
  - 種 1 本の比べなので、この上下は揺れを含む。下界がほぼ動かない型 a の遠い群 (traininstance2・nattai・niemur・rahue・co-100・splice1k1・map16715-04) は版を替えても同じで、3a 節の読みは変わらない。
- 2 節の型分けはそのまま使える: 解けた 8 問は型 b 3 (tutaki・wolgan・triptim1)・型 c 2・型 d 1・型 a 2 (ともに揺れ) で、型 a の根が遠い群からは 1 問も出ていない。
