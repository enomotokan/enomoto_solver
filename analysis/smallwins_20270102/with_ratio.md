# 既定が切で、比の記録が見つかった環境変数 (機械の抜き出し、`table.py`)

1 名につき 1 行だけ抜いた。その行の比が別の腕の数字のこともある。判断に使った数字は README の表を見る。

| 名前 | 出どころ | 抜き出し |
|---|---|---|
| `AGG_DUALFREE_INEQ` | docs/improvement_history.md:14425 | - 同じ狙いの試作 `ENOMOTO_AGG_DUALFREE_INEQ`・`ENOMOTO_MIP_DUAL_TIGHT_INEQ` は既定にしない。DT (P58 1T 0.993・4T 1.053) は不要になったので、消すかは別に判断する。 |
| `ALNSSR` | frac_20261226/README_ow.md:121 | P58 の 1.169 を測った版は `a378c588fe` に ALNSSR の差分を入れた作業木で、ow の版 (`9dc953faa1`) とは違う (GU3W の訂正、2026-12-27)。どちらも同じ版の中での比だが、P58 と A の値の細かい差は読まない。 |
| `ALNS_ARMS` | alnsarm_recheck_20261219/README.md:39 | - ALNS_ARMS=0 は 1T・4T とも平均ではわずかに速い (合わせて 0.980、区間 0.947 – 1.012) が、区間は 1 をまたぐ。 |
| `CLAUSELEN` | dynparam_20261223/stage2c_history.md:15 | / CLAUSELEN `lt` / `analysis/clauselen_20261211` (12-11〜12-22) / LCG ↔ 木で渡す節の長さの上限 / 群 (出どころ × 長さの区切り) ごとに 使われた回数 ÷ (調べられた回数 + 入れた文字)。受け手が自分で学んだ節を物差しにし、ガンマ事後の Thompson で、短い区切りから接頭の規則で渡す。時間は使わない。乱数は種と回数だけから作る (ticks を混ぜた版は 1T で非決定だった) / 試作 (既定化は利用者の判断待ち。1T だけ入れ |
| `CLIQUE_CUTS` | remine_20261118/README.md:51 | / `CLIQUE_CUTS=root` (c18_clqroot) / 同 / 4 / 1.059 / 0 / 1 / 0.998 [0.966, 1.024] / 0.995 / なし / 低 / |
| `CLQACT` | commgap_20261228/README.md:144 | / CLQACT / 全体 / P58 + lcgproof 60 秒 / — / 1T 0.997 (解けた数 48 → 47)、4T 0.995 (53 → 53)。58 問 × 3 種で +0.1% [−3.7%, +4.3%]・解けた数 127 → 124 (働かない問題の揺れ) / |
| `CLQ_LAZY` | remine_20261118/README.md:52 | / `CLQ_LAZY=1` (lazy) / clqlazy_20261117 (P 60 秒 + M・X 600 秒) / 5 / 0.969 / 2 / 0 / 0.965 [0.917, 1.000] / 0.957 (0-1 の割合 ≤ 0.977〜0.994 が多くの種で選ばれる) / 純 0-1 でない問題だけ (下の 4) / 中 (treeclose で作業中。渡す) / |
| `CONFSCORE_LITS` | docs/improvement_history.md:13129 | a (衝突なしは上げない) 0.995、c (CONFSCORE_LITS=o) 0.996 も区間は 0 をまたぐ。 |
| `CORE2` | core2p58_20261229/README.md:9 | - 線 (測る前に CORE2 が書いた、`../core2cand_20261228/README.md` 4 節の C): (秒+10) の比 1.005 以下、95% 区間の上端 1.02 以下、解けた数が減らない、誤答 0。×1 と q1 の合計で読む。 |
| `DUAL_TIGHT_INEQ` | docs/improvement_history.md:14425 | - 同じ狙いの試作 `ENOMOTO_AGG_DUALFREE_INEQ`・`ENOMOTO_MIP_DUAL_TIGHT_INEQ` は既定にしない。DT (P58 1T 0.993・4T 1.053) は不要になったので、消すかは別に判断する。 |
| `DYNCOUNT` | removeC_20261224/README.md:15 | - 4T (P58・60 秒・種 1・2、1 本ずつ) の (秒 + 10) の比は `b6` 1.004 [0.986, 1.022]、`b7` 0.998 [0.978, 1.018]。(**秒の比には使わない**: 台本が `ENOMOTO_MIP_DYNCOUNT=1` を付けたまま走っていて、秒が 1.1〜2.1 倍に延びていた。4.4 節)1T (P58・300 秒・種 3・4、手間) は `b6` 0.992 [0.947, 1.040]。 |
| `FJLCG` | dynparam_20261223/stage2c_history.md:14 | / FJLCG `l` (指示の「LCGMIX の l」) → 既定 `c` / `analysis/fjlcgmix_20261212`・`analysis/lcgprimal_20261211` 16 節、history 2026-12-13 / 4T の FJ・Local-MIP のスレッドの腕の配分。前は解がない間は等分、解が出たら先導に 0.75 / 腕ごとの Beta(成果+1, 回数−成果+1) から θ を引き、θ ÷ 1 切れの平均の秒で Thompson 抽出。成果は暫定解の相対改善 (最初の解 |
| `FJ_FRESH` | typegap_20261214/README.md:270 | - **tf (`FJ_FRESH`) は 1T 種 1 で損** (1.072)。net12 (33.2 秒 → 時間切れ)・neos-911970 (47.9 秒 → 時間切れ)・mik-250-20-75-4 (11.7 → 24.1 秒) が落ちる。 |
| `FOLD_PROBE_INT` | drcr2_20261111.md:37 | 解けた数は同じ 8。一般整数に広げた試作 `ENOMOTO_MIP_FOLD_PROBE_INT=1` (`fui`) は `fu` より良くない (0.989)。畳まずに `u` だけ (`nfu`) は |
| `GAINSCALE` | worse_dual2_20261212/README.md:967 | - CUTSTOP_RATE (木の見積もり) は打ち切られたので、別の道を探す。1 ラウンドを軽くする手 (germanrr の TAB_HIGHS_RULES は 1 ラウンドが軽くなりラウンドが倍) と、停滞の尺度 (GAINSCALE は P58 で 1.035 と損) を、根の時間の上限と組で見直す。 |
| `GAP1` | drcr2_20261111.md:36 | - 結論: 畳んだ問題の上でも `u` (`ENOMOTO_MIP_GAP1=u`) は害がなく、neos-957323 で速い (6.5/9.3 → 4.1/4.4 秒)。7 問の SGM は 0.960 で、 |
| `GEN_TYPE` | gentype_20261121/README.md:5 | - **gt (`ENOMOTO_MIP_GEN_TYPE=1` だけ) は既定とほぼ同じ**: 8 問 × 種 1〜3 (4 スレッド・60 秒) で gt/def 0.992 [0.924, 1.065]、解けた 24 / 24。 |
| `HEUR1T` | perm_rcmulti_20261227/README.md:10 | / `ENOMOTO_MIP_HEUR1T=r` / 結論なし。途中で止めた / 129 組中 92 組で比 0.994 [0.980, 1.008]、差は揺れの中 / |
| `HEURBAL` | infeas2_20261228/README.md:59 | 1. 解探しの待ち: HEURBAL は測って閉じてある (4T `fh4` は 45 問で 1.000 [0.967, 1.033]、`fh4e` は ns1116954 が 3.3 倍)。1T の `1` は 45 問で約 0.93、P58 で中立だった。 |
| `HEUR_ADAPT` | base1_20261128/README.md:95 | 3. **heurfp (HEUR_ADAPT=1mkr + FP_STAGE3_LS=a)**: 4 スレッドは候補 (1.004、解けた数同じ)。1 スレッドは 1.011・解けた数 −3 (mc11 の 2 種・mzzv42z・pk1、 |
| `HYNORM` | lcgtree_20261209/README.md:134 | - HYNORM: 1T 0.984 [0.957, 1.011] (解けた +5、ノード 0.87)、4T 0.981 [0.947, 1.016] (解けた ±0、ノード 0.94)。4 つの seed×スレッドの組の全部で |
| `IBAGG` | docs/improvement_history.md:14145 | - 時間の比 (IBAGG / 既定) は 1T 0.992・1.003、4T 1.036・0.968 で、中立。 |
| `IMPLBD_RAW` | commgap_20261228/README.md:151 | / IMPLBD_RAW / 全体 / 差のある 6 問 × 3 種 / — / 時間の比 1T 1.015・4T 0.962、解けた数 1T 1/1・4T 8/9。P58 では根でカットが入る問題 0 / |
| `LAZYPROBE` | docs/improvement_history.md:13935 | - 1T: 0.988 [0.956, 1.013] (732f8109b)、0.985 [0.950, 1.010] (93a34d372、LAZYPROBE 入り)。解けた数は 1 問増える。 |
| `LCGACT` | actc2_20261210/README.md:4 | LCGACT の 4T) を、今の先端の既定の上で def と比べ直す。前回 (版 2ca459bcc、4T、種 1・2): lcgproof 300 秒 0.972 [0.925, 1.022]、 |
| `LCGBANK` | polishroot_20261224/README.md:267 | / P58 1T (働いた 27 組・12 問、種 1〜3) / 58 問に直した比 1.0095 [1.0005, 1.0241]、解けた回 22・22、食い違い 0。遅れは neos17 種 2 の 1 本 (LCGBANK の空振り) で、除くと 1.000 (16 節) / わずかに損 / |
| `LCGBANK_RESET` | diveint_20261226/README.md:296 | - RESET (`ENOMOTO_MIP_LCGBANK_RESET=1`) / 既定、15 題 × 3 通り: 1.192 [1.022, 1.390] |
| `LCGZERO` | rootiters_20261226/lcgtab.md:41 | 2 割を超える問題 17 / 37 。LCGZERO=l / 既定 の LP の秒 ((秒+1) の比) 0.976 [0.931, 1.024] n=37、LP が終わった数 29 → 28 |
| `LIFTED_COVER` | gentype_20261121/README.md:7 | - **gtlc (gt + `ENOMOTO_MIP_LIFTED_COVER=1`) は遅い**: gtlc/def 1.129 [1.032, 1.236]、解けた 24 / 24、qiu が全種で遅い (素の比 1.26・1.36・1.33)。 |
| `LSDIVE` | lsdive_20261127/README.md:111 | `ENOMOTO_MIP_LSDIVE` は既定にしない (既定オフのまま残す)。P では 1・4 スレッドとも中立 (比 1.003・1.013) で、解けた数は両方で 2 減った。 |
| `MINREL` | dynparam_20261223/removable_b5.md:136 | / `m` (`MINREL`) / 0.975 [0.928, 1.019] / neos-911970 0.84、rout 0.86 / |
| `NESTHS` | rootrins_20261229/README.md:260 | - **`nfig` は既定にしない** (9.3 節の規則: 1T の害が 1.013 で線 1.01 に届かない)。`ENOMOTO_MIP_NESTHS` は既定オフの試作のまま残し、案 1 はここで閉じる。 |
| `NOCONST` | dynparam_20261223/README.md:147 | / AE / 値をなくす束 b1 (LP の 9 個: ft・nit・topk・pf1・flip・xb・short・g5・bgmin)・b2 (crow1・cppz・kfrac・kmax)、印 `ENOMOTO_MIP_NOCONST`、既定は切 / TABROWS (4T の b2 の種 3・4 は FVQq) / — (数えでなく束ごとの比べ) / b1 は **なくせる候補** (既定化は HEAD5 が利用者に伺う、noconst.md): 束/既定 (P58 300 秒、(秒+10)、各 116 組) は |
| `NODESEL_BANDIT` | dynparam_20261223/stage2c_history.md:34 | / NODESEL_BANDIT (`=1` 割引 UCB、`=5` GP) / `analysis/treeclose_20261114.md` 9.12〜9.35 (11-14〜) / 潜り方 (PLUNGE_QUOT・SIBLING_QUOT) を区間ごとに選ぶ / 区間 (LP 反復 2 万) ごとのギャップの縮みの割合 − 0.2 × 開いたノードの増え。割引 UCB、`=5` は GP のベイズ最適化 / 既定にしない。`=5` の学習あり / 学習なし 1.055 [0.962, 1.169]。混ぜる |
| `OBJUB` | objub_20261226/README.md:394 | OBJUB の切り分け (GGo5、P58 の 28 問、1T 種 1、`split_t1_GGo5.txt`): kn・kcn 0.972、kcpn 1.065、kcno (版 4e09c44928) 1.018 [0.98, 1.06]、kcpno 1.188、kcpnov 1.229。 |
| `PACKALNS` | packdef_20261226/README.md:63 | - 1T 種 1・60 秒 (3 本とも 58 問を回した): 両方で解けた PACKCNT 43 問・PACKALNS 44 問は、節の数・目的値・下限が全部同じ。時間切れの 15 問・14 問は止まる時点が違うので判定できない。比は PACKCNT 1.004 (0.993〜1.016)、PACKALNS 1.003 (0.990〜1.017)。mc11 は PACKCNT だけ時間切れ (節 3480 と 3479、境目)。 |
| `PACKCNT` | packdef_20261226/README.md:63 | - 1T 種 1・60 秒 (3 本とも 58 問を回した): 両方で解けた PACKCNT 43 問・PACKALNS 44 問は、節の数・目的値・下限が全部同じ。時間切れの 15 問・14 問は止まる時点が違うので判定できない。比は PACKCNT 1.004 (0.993〜1.016)、PACKALNS 1.003 (0.990〜1.017)。mc11 は PACKCNT だけ時間切れ (節 3480 と 3479、境目)。 |
| `PATHTIGHT` | pathcut_20261225/README.md:42 | / `PATHTIGHT=1` / 0.959 [0.897, 1.012] / 0.983 [0.938, 1.020] / 9 / 9 / |
| `PLUNGEDEEP` | dynparam_20261223/stage2c_history.md:33 | / 潜りの PLUNGEDEEP `t`・`n`・Φ / `analysis/plunge_20261222` (12-22) / 潜り終えた後に兄弟へ続けるか待ち行列へ移るか (前は潜りの途中で 100 ノード・深さ 200 で止める) / `t`: (閉じた重み + 刈れた重み) ÷ ticks を、同じ始めの深さのもう一方の腕と比べた当たりで Beta の Thompson。`n`: それに必要の見込み (打ち切り値までの隔たりの比) を掛ける。Φ = Σ0.5^深さ × max(0, U − 下界) の減り |
| `POOLDON` | docs/improvement_history.md:13904 | - 4 問 (4T 120 秒、def / POOLDON p / p + q): 木の始め 1 秒の遊び 18.5% / 15.8% / 11.8%、根のノードの強分枝 30n20b8 1.149 / 1.276 / 1.060 秒。 |
| `PRBEXT` | dynparam_20261223/stage2_HNG2_pre.md:46 | - `analysis/roottime_20261221/README.md` 7・8 節: 上限を外すと ex9 48 → 26 秒・ex10 203 → 65 秒。上限を得で延ばす PRBEXT を既定化 (P58 1T 1.001・4T 1.017、「P58 では上限まで得が続く問題がない」)。成功 (動的化済み)。 |
| `PRCAP` | docs/improvement_history.md:16233 | - 回の長さを min(used, 予算) から始める形 (PRCAP=a): P58 1T で (秒+10) の比 1.007、40156 4T が悪化。 |
| `PRECHAIN` | rrcpolish_20261213/README.md:179 | - 1T では FJLCG の PRECHAIN スレッドがなく、推論の腕は一度も動かない (`i` は 1T で何もしない。0.994 は揺れ)。 |
| `PRIMAL_DEL` | primal_20261129/README.md:80 | - P の 13 問 (1T・60 秒・種 1〜3) での PRIMAL_DEL の比: 既定 (RESTORE_MAP=b) の上で 1.004 [0.993, 1.014]、RESTORE_MAP=0 の上で 1.009 [0.998, 1.021]。食い違い 0。 |
| `PROPROW` | slow240e_20261219/deep2.md:108 | - `PROPROW=0` を既定に戻すのは、P58 で `s` が 1T 0.995・4T 0.993 だった (proprow_20261212) ので、損得が小さい。 |
| `QREPRUNE` | lcgtree_20261209/README.md:83 | / qr (`QREPRUNE=1`) / 1.007 [0.995, 1.018] / 39 → 40 / 刈ったノード 478 (8 問: misc07・neos-2978193-inde・neos17・neos5・neos859080・rout・supportcase26・timtab1)。手間 1.15e9 に対し省いた手間 2.44e8 で赤字 / |
| `REGPROBE` | regprobe_20261208/README.md:217 | - 粗い段で、どの REGPROBE の腕も解けた数が A より 2〜4 本減り、比は 1.01〜1.035 (Apiclukeod は区間が 1 を越える側)。 |
| `ROOTLPP` | regr1t_20261219/dano3_5.md:107 | - ただし ROOTLPP は H7if の計測 (1T 1.010、4T 0.977) で既定にしたもの。直しの後は、P58・lcgproof などで成果のあった問題 (cod105 など) が落ちないかの確かめが要る。 |
| `ROOTLPP_EARLY` | dynparam_20261223/stage2c_history.md:13 | / ROOTLPP_EARLY (STAGEEFF の続き) / `analysis/rlppearly_20261219`、history 2026-12-19 / STAGEEFF で成果 0 のときに止めない (事前 1/2) 所 / k 本試して成果 0 なら Jeffreys の事後平均 ½/(k+1) × 固定 1 本分の W の減り ÷ 子 1 本の秒 (ticks) を、同じ取り分の規則に入れる / 既定。dano3_5 1T で ROOTLPP 39〜43 → 2.4〜3.4 秒。69 問 1T  |
| `ROOT_OBJPROP_GLOBAL` | globalfix_20261124/README.md:147 | 4 スレッド 0.993 [0.978, 1.009] (141 → 140)、食い違い 0。O5 (`ROOT_OBJPROP_GLOBAL`) を足しても上乗せがなく (gf との比 1.001・1.010)、 |
| `RR2_RESUME` | cutgap_20261213/README.md:270 | - `RR2_RESUME`: 全体では中立 (3 回の幾何平均 0.965〜1.031、解けた数は 1 問多いか同じ)。根の下界は型 R の 3 問で HiGHS 並みになり、 |
| `SBLPP` | sblpp_20261223/README.md:7 | **結論 (2026-12-23、HEAD5 了承): 不採用。** 試作 `ENOMOTO_MIP_SBLPP` は既定で切のまま残す。P58 種 1 の =1/def は 1T 0.984 [0.956, 1.008]・4T 1.004 [0.967, 1.054]、 |
| `SB_BUDGET_HIGHS` | rootrestart_20261126/README.md:47 | - 過去: hso (ACFIX=d + SB_NO_DEGEN_SKIP + SB_BUDGET_HIGHS) は P で外れた (4 スレッド 1.025、解けた数 141 → 137)。記録の上の害の元は強分枝の 2 部品の費用 (ノードは減るが時間が増える型) で、ACFIX=d の害の記録はない (protoscreen_20261124)。 |
| `SB_NO_DEGEN_SKIP` | rootrestart_20261126/README.md:47 | - 過去: hso (ACFIX=d + SB_NO_DEGEN_SKIP + SB_BUDGET_HIGHS) は P で外れた (4 スレッド 1.025、解けた数 141 → 137)。記録の上の害の元は強分枝の 2 部品の費用 (ノードは減るが時間が増える型) で、ACFIX=d の害の記録はない (protoscreen_20261124)。 |
| `SB_PROBEBD` | base1_20261128/README.md:98 | 5. **sbpb (SB_PROBEBD=1 + SB_PROP_NO_LP=1)**: 1 スレッドは候補 (1.008、解けた数 +1) だが、4 スレッドは 1.024 [1.004, 1.045] で小さな仕組みの遅れが 3 問。 |
| `SB_PROP_NO_LP` | base1_20261128/README.md:98 | 5. **sbpb (SB_PROBEBD=1 + SB_PROP_NO_LP=1)**: 1 スレッドは候補 (1.008、解けた数 +1) だが、4 スレッドは 1.024 [1.004, 1.045] で小さな仕組みの遅れが 3 問。 |
| `SEP_TAB_STREAM` | docs/improvement_history.md:11067 | - SEP_TAB_STREAM: **−1.2% [−3.1%, +0.6%]**、解けた 137 → 138、全種で 1.25 倍超の遅れなし。最大 RSS は P では 0.997 倍 (大きな問題を含まない)。M は計測中 |
| `STAGEEFF` | dynparam_20261223/stage2c_history.md:13 | / ROOTLPP_EARLY (STAGEEFF の続き) / `analysis/rlppearly_20261219`、history 2026-12-19 / STAGEEFF で成果 0 のときに止めない (事前 1/2) 所 / k 本試して成果 0 なら Jeffreys の事後平均 ½/(k+1) × 固定 1 本分の W の減り ÷ 子 1 本の秒 (ticks) を、同じ取り分の規則に入れる / 既定。dano3_5 1T で ROOTLPP 39〜43 → 2.4〜3.4 秒。69 問 1T  |
| `SUBCOMPACT` | vsold_20261225/README.md:121 | / SUBCOMPACT=0 / 0.884 [0.783, 1.011] / 1.324 [1.091, 1.565] / 0.909 [0.812, 1.029] / |
| `SUBMIPBANK` | heavyroot_20261225/README.md:159 | / `SUBMIPBANK` (submipbank_20261207) / サブ MIP の手間をギャップの減りで配る / 閉じた。P58 1T 1.037、nursesched-sprint02 が 2 倍以上遅い / 配り続けるのでなく、1 回試して終わる / |
| `SUBMIP_RENS` | dynparam_20261223/removable.md:335 | / `SUBMIP_TIME_MAX`・`_TIME_FRAC`・`NOSOL_CAP`・`SUBMIP_STALL`・`SUBMIP_RENS_*`・`RENS_MAX_DEPTH`・`solve_submip:500` / pre / 6・0.07・250 / — / — / (a)(c): 10teams と h80x6320d を見分けるには回した後の成果が要る / README §5 O・submipcap.md: half/def 1.065・1.056、dbl/def 1.041・1.023 / |
| `SUBMIP_VERBOSE` | dynparam_20261223/stage2_HNG2_root.md:299 | / 5 / 3. 入れ子の RENS の枠 (FKBv の形の後) / `SUBMIP_RENS_NODES_MULT` 0.1・`_TIME_FRAC` 0.15・`_TIME_MAX` 3.0・`_TRIES` 4 / cmflsp50 はノードと時間の両方を広げると 1/5 → 5/5、30n20b8 は狭い枠で決めた = 問題で良い値が違う。ただし FKBv が「親の残りの手間で止める」形を実装中で、今の値の半分・2 倍を測るより、その形の後に残る値 (HiGHS の 200・葉 500・TRIES) を測 |
| `SUBOUTER` | slow_coll_20261219/hsfast.md:577 | - 4T の 13 問 (Jhri、版 f4668737d、`subouter/all_t4_s1_a.jsonl`、push df9f9142e): 解けた数は既定 9・SUBOUTER 9。秒の sgm 比 (SUBOUTER / 既定、時間切れは 600 秒、ずらし 1) は 1.150 [0.971, 1.359]。 |
| `TAB_HIGHS_RULES` | worse_dual2_20261212/README.md:967 | - CUTSTOP_RATE (木の見積もり) は打ち切られたので、別の道を探す。1 ラウンドを軽くする手 (germanrr の TAB_HIGHS_RULES は 1 ラウンドが軽くなりラウンドが倍) と、停滞の尺度 (GAINSCALE は P58 で 1.035 と損) を、根の時間の上限と組で見直す。 |
| `TAB_HIGHS_SIG` | remine_20261118/README.md:48 | / `TAB_HIGHS_RULES=1` (hr) / gap4_rootstuck_mem_20261109 (res58hr) / 2 / 0.966 / 6 / 3 / **0.925** [0.876, 0.968] / 0.953 (根の LP の反復 > 1600 / 詰め込み型 ≤ 8%、不一致) / 根の LP の反復が多い問題だけ (下の 1) / 中 (計測中の TAB_HIGHS_SIG に渡す) / |
| `TAINTANA` | comp07_20261225/README.md:155 | - 4T、300 秒、種 1〜3: TAINTANA / 切 ((秒+1) の比の幾何平均) は physiciansched6-2 0.979、timtab1 1.138、neos-911970 0.989。先に種 1 だけで 1.504 だった |
| `TPOOL` | docs/backlog.md:625 | - TPOOL だけでは中立に近い (P58 の途中で 1T 1.020・4T 1.008)。節が強くなり、LCG から流れ込む節が増えて初めて効く見込みなので、単独では既定の判断をせず、一緒に測る。 |
| `TREEROWS` | dynparam_20261223/stage2c_history.md:16 | / ROWKEEP `t` / `analysis/rowkeep_20261222` / 木の中の行の外し (年齢の上限 0.5×元の行・30〜300、NODEROWS_ADAPT の割合、TREEROWS a の上限) / 行ごとの持ちの手間 H と戻しの手間 B = p_i × c̄ の ski-rental。p_i は外した行が戻って張り付いた割合 (事前 p̄)、c̄ はプールで 1 行戻す LP の手間の平均。ticks だけ / 試作 (既定化の下書きあり)。P58 1T 0.966・4T 0.991 |
| `VB_IMPL` | vubcut_20261230/README.md:33 | 過去の不採用: `../vbimpl_20261122` (8 問の 4T で 1.045 倍、根で作ったカットが LP に残って 1 ノードが重くなる)、`../slow2_20261117`、`../gapnow_20261223` の fam・vbcount (`VB_IMPL` + `VB_ROWIMPL`。neos-1456979・kasai は根が良くなって木が遅い)。 |
| `VB_ROWIMPL` | vubcut_20261230/README.md:33 | 過去の不採用: `../vbimpl_20261122` (8 問の 4T で 1.045 倍、根で作ったカットが LP に残って 1 ノードが重くなる)、`../slow2_20261117`、`../gapnow_20261223` の fam・vbcount (`VB_IMPL` + `VB_ROWIMPL`。neos-1456979・kasai は根が良くなって木が遅い)。 |
| `WPROD` | survey_20261202/README.md:291 | - 次に回すとすれば WPROD (2 つの回で 1 スレッド 1.007・0.973、4 スレッド 0.913・0.976) を P・240 の全体の計測に。比の規則は全体の計測には回さない案。 |
| `PIVOT_SEARCH_LIMIT` | dynparam_20261223/queue.md:17 | / 5 / `PIVOT_SEARCH_LIMIT` 64 (HiGHS は 8) / src/simplex/ (sweep_lp.md 3 節) / 64 / 同: 軸の選び 2195 万、32 列なら別の軸 15.0%・64 で止めた回 22.1% (29 問) / 軸が変わると丸めが変わり道筋が変わる。分解の秒と分解後の非零で測る / 通常の分解は全体の 0.75% で得の上限が小さい (型 (b) の恐れ) (HEAD5、同: TABROWS に渡した) → TABROWS が型 (c) で閉じる提案 ( |
| `SIMPLEX_HARRIS_D` | rootheavy_20261228/README.md:40 | / `SIMPLEX_HARRIS_D` (`1`・`s`) / ns1760995 など / P58 の 1T が 1.142、M 48 問の根の LP が 1.298 で閉じた / rootlp_iter_20261211 11・12 節 / |
