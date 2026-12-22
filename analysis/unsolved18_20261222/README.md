# unsolved18: HiGHS に負けていて、既定でも候補でも 300 秒で解けない 18 問の原因の整理 (HEAD5 の依頼、2026-12-22、GcYE)

## 対象と条件

- 元の表: analysis/rowkeep_20261222/gs_GGo5.md。
  - 39 問 (gapsplit の HiGHS が解いた問題)、1T・300 秒・種 1。
  - 腕は既定と、ENOMOTO_MIP_ROWKEEP=1 + ENOMOTO_T_CUTSEL_MIN_REL=0 (both)。
- 対象: そのうち、両方の腕で解けない 18 問。
- うち 8 問は、HiGHS 自身も 300 秒を超える (gs の HiGHS 秒)。
  - brazil3 560、netdiversion 501、doon 472、k1mushroom 466、temuka 448、sct2 396、traininstance6 347、rococoC10-001000 319。
- 1 節は、既存の analysis/ の記録を読んで集めたもの。計測はしていない。
  - 記号は gapsplit の主因: (a) 根の界、(b) ノードの数、(c) 1 ノードの時間、(d) 解探し、(r) 根の時間。
  - 「当/H」は当方/HiGHS の値。
  - 記録の場所はディレクトリ名から日付を省いて書く (gapsplit = gapsplit_20261221 など)。

## 1. 原因が分かっているもの・分かっていないもの

| 問題 | 差の付く所 | 原因の見立て (記録にあること) | 根拠 | 手当ての候補と効き目 |
|---|---|---|---|---|
| brazil3 | (a) 根の界 4/0 | 目的値が平らなまま、停滞の判定で 6 ラウンドで止まる。HiGHS は表と mod-k のカットで 24 にし、再スタートの後も 24 | rootbound §1・§2・§4.2・§6、restartredo §4 | 停滞の上限を外し zerohalf を入れると、前処理の後の問題で 24 に届く。CUTNOCAP m は効かない。both で間隙 90.7 → 87.3% |
| csched008 | (r) 根 208/0.1 秒、(d) 暫定解 323/66.5 秒、証明 | 暫定解のない間、木の中でサブ MIP を回さない。最適解を与えても時間切れで、証明の差も本物。木のカットが木を大きくする。**根の時間の差の理由は記録にない** | gapsplit、csched008_20261212、proofcmp §1・§2.7、treeinc §4・§10 | GAP1=uwr で 3 種とも 600 秒内 (482〜509 秒、treeinc §10)。ROWKEEP は閉じない。RSTNOFJ は効かない。both で間隙 3.4 → 1.7% |
| dano3_5 | (d) 暫定解 538/180 秒、(b) | HiGHS は根のサブ MIP で見つける。当方の根の固定のままでは HiGHS でも届かない。根の終わりの暫定解が弱く、再スタートしない | gapsplit deep、subrootcmp §0、restartredo §4.1、regr1t/dano3_5.md | SUBROOT・nestwide は効かない。restartredo 案 6 が対象。both で悪化 |
| fast0507 | (d) 暫定解 576/81 秒、(r) 134/25 秒 | HiGHS は木の中の RENS で見つける。当方の ALNS-CP のサブ MIP は大半がノード 0 で手間の上限に止まる | gapsplit、treeinc §2.2・§4・§9・§11 | HSTREE は不採用。PLUNGEDEEP t で種 3 だけ 470 秒。TREERENS は効かない |
| k1mushroom | 証明 (ノード 220/1) | 当方の根の界の方が強い。HiGHS は暫定解の後、被約費用で固定 (4.1%・58.9%) して再スタートし、界を上げる。当方は再スタートの判定で新たな固定 0。**暫定解を持ってからも固定が起きない理由は未確認** | rootbound §1・§5、restartredo §4 | 記録なし |
| mushroom-best | 証明 (ノード 7675/3144) | 最適値は根の RINS で 15 秒に見つける。HiGHS の前処理の後の LP の締め (0.229) は番号のない規則 (D 型) から。**ノードが多い理由は未特定** | gapsplit、subrootcmp §3、lpstrong §5・§7 | lpstrong 案 6 は手付かず |
| neos-2075418-temuka | (r) 根が 600 秒で終わらない (HiGHS 355 秒) | PRELCG 2 回で 136 秒、ROOTLCG 33 回で 167 秒を成果なしに使い、根の LP が時間切れ (型 A) | gapsplit §4.2、worse_dual_20261211、prepass1 §5 | LCGZERO=pl (試作) で根の LP 160.9 秒 |
| neos-2746589-doon | (d) 暫定解がない、(c) | HiGHS は 296 秒に木の葉で最初の解、3 回再スタートして縮める。当方は解がないので ALNS-CP が呼ばれず、潜りが深い。HiGHS の根は分離の中のプロービングで閉じる | lpiter §2・§5、treeinc §2.1・§6・§9.3、plunge §4、highsgap_20261214 | TREERENS・HSTREE・PLUNGEDEEP・nestwide・FJLCG1T は効かない。structheur 案 7 は手付かず |
| netdiversion | (a)・(c) | 根のカットが 6 回で止まり、1 回 6〜23 本と少ない (HiGHS は数百本で、根を約 460 秒回す)。zerohalf は大きさの上限で 0 本。再スタートは閾値に届かない | gapsplit §4.4、lpiter §2.1、worse_dual3、typegap_20261214、restartredo §4 | CUT_AGG ほかは変わらない。FJLCG1T=gp で悪化。both で悪化 |
| nexp-150-20-8-5 | (a) 根の界 16.3/0.53、(d) | 根のカットが上限で止まる。HiGHS の可変上下界 1879 本が当方 0 本 (PRELCG の P が含意を出さない)。根を HiGHS 並みにしても見つけない (木の中のサブ MIP の側) | rootbound §1・§4.1・§6、treeinc §7.3・§9.3、nodesep §5.8、recut §5 | CUTNOCAP r で根 80 → 223 だが時間切れ (候補から外した)。ROOTRECUT で下界 217 → 221〜223。both で悪化 |
| rococoC10-001000 | (b) ノード 23406/16317、(r) 46/7 秒 | **不明**。12-12 の「1 ノードが遅い」は、12-21 の数字 (当方の方が軽い) と食い違う | gapsplit、worse_dual2_20261212 | RSTINC の計測対象 (結果の記録なし) |
| satellites2-60-fs | (c) 反復/ノード 3605/704、(d) | HiGHS は根のサブ MIP で −15 を見つけ、42.6% が固まって再スタートし、12852 → 4944 行。当方は暫定解 80 のまま再スタートしない | lpiter §5、restartredo §4.1、subrootcmp §0、structheur | restartredo 案 6 が対象。both で間隙 261 → 136% |
| sct2 | (r) 根 304/5.9 秒、(d) 293/79 秒、証明 | HiGHS は木の中の RENS/RINS (40〜55% を外す) で見つける。当方の rins は 8%。再スタートの上限 4 を根で使い切り、木の中で大域に固まる列が 0。**根の時間の差の理由は記録にない** | gapsplit、treeinc §2.2・§9、proofcmp §2.1・§4、recut §4・§5 | PLUNGEDEEP t は種 3 だけ。上限 10 は閉じない。ROOTRECUT は効かない |
| supportcase33 | (d) 暫定解 467/213 秒 | 証明の力は同じ (ours_lat 388/382 秒)。プールが倍でノードの LP が重い。LCGBANK の大きな枠 | gapsplit、proofcmp §1、regr1t/supportcase33.md、lcgbankb | LCGBANK_FIX=ac で 8/8 が 600 秒内。PRBSIMPLE=fn は種 1 で 1.65 倍遅い |
| swath3 | (d) 暫定解 135/40 秒 | 根の界は同程度。**ノード選択・潜り・木の発見法の側とされるが特定されていない**。種のばらつきが大きい (104〜600 秒) | gapsplit §4.1、treeinc §3・§6、restartredo §2 | PLUNGEDEEP t・r が速い (279/227・264/217 秒)。both で悪化 |
| tr12-30 | (d) 暫定解 438/194 秒、証明 (最適解を与えても 548 秒〜時間切れ) | 木の分離器がカットを見つけない (1048 ラウンド中 813 回で候補 0)。可変上下界が 0 本 (HiGHS 136 本、PRELCG の P)。TREEROWS a で外した行の 66% が戻る | proofcmp §1・§2・§4、nodesep §5.2〜§5.8、treeinc | PRELCG=AQJUK で含意 410 本 (時間の効き目は未測)。ROWKEEP は種で上下。PLUNGEDEEP l で種 2 が 456 秒 |
| traininstance6 | 証明 (当方が先に見つける) | 最初の 209 秒のうち 170.8 秒を LCG に使う (成果なし)。木は 140 ノード/秒で HiGHS の約半分 | treeinc §2.1、lpiter §2.1、worse_dual3 | LCGZERO の型の直しの対象。FJLCG1T=1 で解けた (600 秒) |
| unitcal_7 | (d) 暫定解 424/81 秒、(b) | 根のカットが上限 (25) で止まる。前処理の後の LP の締めはプロービング由来 (A 型)。可変上下界 11617 本が当方 0 本。再スタートしない | treeinc §6・§7.3、lpstrong §7・§8、nodesep §5.8、restartredo §4.1 | PLUNGEDEEP l で 3 種とも解ける (396〜498 秒)。CUT_ROUNDS=500 で +515 秒。PRBSIMPLE=fn は 1.07 倍遅い |

- 原因が不明: rococoC10-001000。
- 一部が不明:
  - csched008・sct2 の根の時間の差 (208/0.1 秒、304/5.9 秒)。
  - swath3 の暫定解の遅れの中身。
  - mushroom-best のノードの多さ。
  - k1mushroom で、暫定解の後に固定・再スタートが起きない理由。
- 手当ての記録について:
  - ENOMOTO_MIP_RSTINC: 結果の記録が見当たらない (restartinc_20261222/run.py の対象には tr12-30・rococoC10・sct2・csched008 が入る)。
  - ENOMOTO_MIP_GAP1=uwr: 効いた記録は csched008 だけ。
  - ENOMOTO_MIP_PRBSIMPLE=fn: unitcal_7・supportcase33 で同じかやや遅い。

## 2. 原因の分からない 5 問のログどうしの比べ

(計測中)
