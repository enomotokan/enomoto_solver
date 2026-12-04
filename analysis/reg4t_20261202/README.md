# reg4t: 4 スレッドで今の既定が PyPI 0.2.1 より解けた数で 4 少ない原因 (2026-12-02、親 HEAD5 の依頼)

出どころ: analysis/rel240_20261202 §8 (`summ_before.txt`)。4T の def (de61ce3414) / v021 は 240 問で 1.024 [0.979, 1.071]、
解けた数 113 → 109。

## 1. 対象

- v021 だけ解けた 8 問 (4T、rel240 の種 1、比の大きい順): comp07-2idx (v021 42.7 秒)・CMS750_4 (87.5 秒)・chromaticindex512-7 (207.5 秒)・
  wachplan (239.7 秒)・gen-ip054 (285.2 秒)・netdiversion (409.6 秒)・chromaticindex1024-7 (452.2 秒)・app1-2 (478.3 秒)。
  このうち CMS750_4・chromaticindex512-7・wachplan・gen-ip054・netdiversion は cand なら解ける。
- def が解なしで v021 に解がある組: neos-3216931-puriri (1T・4T)・rd-rplusc-21 (1T)・irish-electricity (4T)・square47 (4T)
  (app1-2 の 4T は上と重なる)。

## 2. 手順

1. 同じ機械で v021 と def を種 1〜3・600 秒で回し、揺れか本物かを分ける (`plan1.json` → `res1.jsonl`、78 回)。
   順は上の問題の順 (1 問ずつ v021・def を種 1〜3)、続けて解なしの組。
2. 本物の後退なら、0.2.1 の後に既定になった部品を 1 つずつ外して (`cfg.py` の OFF、`off-<名>_tN`) 効いているものを突き止める。
3. その後退が今の先端 (CONTLP・FJ の符号・DLSTRICT の直しなど入り) でも残るかを確かめる。COMPSPLIT で分かれる問題
   (analysis/dlcomp_20261202/which.jsonl) は DLSTRICT の後退の取り直し中なので、それを考えに入れる。

## 3. 台本と版

- `run.py`: analysis/rel240_20261202/run.py の写し (分担・takeover・`--tail` を外し、計測の worktree を `REG_WT` で渡す)。
  `REG_WT=/home/user/es_rel240 timeout 6900 python run.py plan1.json res1.jsonl` (止まったら同じ命令で続きから)。
- 計測の worktree `/home/user/es_rel240` (rel240 の分担 5 と同じ): src・python・Cargo・pyproject は de61ce3414 と差なし
  (`git diff --stat de61ce3414 -- src python Cargo.toml Cargo.lock pyproject.toml` が空、src/mip/hybrid.rs なし)。
  拡張は 12-02 08:50 UTC に作ったもの (check_default 一致: mik 3969・markshare 216850)。
  HEAD は 886953313 (analysis/rel240_20261202 だけを枝の先頭から取り込んだ merge) なので、行の ver 欄は `cur-886953313` になるが中身は de61ce3414。
- v021: 同じ worktree の `.v021env` (枝 wheels-v021 の wheel を scripts/setup_pypi.sh で入れたもの、PyPI からは取っていない)。
  0.2.1 の wheel は LTO + PGO のリリースの作りで、def はこの機械での `pip install -e .` の作り (作りの違いも差に入る)。
- 機械: Intel Xeon @ 2.30GHz・4 コア・16 GB (rel240 の分担 5 と同じ。rel240 の行の多くは 2.10GHz の機械)。
- 0.2.1 (74c9e6092) は 0.2.0 + 誤答の直しで、src は枝の 11-27 19:50 (f01bba2d2) まで。外す部品は
  analysis/cut1t_20261129/cfg.py の OFF (11-27 以降) に、その後の既定化 (PAR4ROLE・DEGEN_BRANCH・止まらない・OOM の直し・MCF_REPAIR・
  COMPSPLIT・FORCEQ_INT・ROOTLP_SCALE_RACE・OVERRUN_DL・DLSTRICT・NRA の u と K2Y) を足した 22 種 (環境変数の名は全部 src にあることを確かめた)。

## 4. 作りの差 (親の依頼、手順 1 より先に)

手順 1 は 20:05 UTC に始めたが、作りの差を先に測るため comp07-2idx の v021 種 1 の途中 (約 3 分) で止めた (行なし)。

- 作り: 同じ worktree で `MATURIN_ARGS="--features pyo3/abi3-py39" OUT=dist_reg4t bash scripts/build_dist_wheel.sh`
  (案 C: LTO fat + codegen-units 1 + PGO + dual。release.yml の Linux から manylinux の名札付けを外した形)。全体 2150 秒、
  4 つの作りとも PGO の hash mismatch 0 (`build_dist.out`)。wheel の sha256 23b2f659…43114。
  venv `<WT>/.distenv` に入れた (この機械では `_core_v3.abi3.so` を読む。highspy 1.15.1・numpy 2.5.5 は .v021env と同じ版)。
- check_default (配る作り): 6 問とも基準と一致 (mik 3969・markshare 216850)。作りは道筋を変えない (buildopt と同じ)。
- 比べ (`plan_build.json` → `res_build.jsonl`、132 回): def (pip install -e の作り) と dist (配る作り) を、
  P の 20 問 (buildopt の P で 4T 5〜50 秒の問題) × 種 1〜3・4T・上限 120 秒と、comp07-2idx・CMS750_4 × 種 1〜3・4T・600 秒で。
  組の中の順は問題・種で入れ替える。

結果 (`python build_cmp.py` → `build_cmp.txt`、132 回、誤答なし):

| 集合 | 問題 | dist / def [95%] | 解けた回 def / dist |
|---|---:|---|---|
| P 20 問 (4T、120 秒、種 1〜3) | 20 | 0.967 [0.930, 1.006] | 60 / 60 |
| comp07-2idx (4T、600 秒、種 1〜3) | 1 | def 35.2・36.0・40.3 秒 / dist 600・600・37.7 秒 | 3 / 1 |
| CMS750_4 (同上) | 1 | def 600・259.8・154.0 秒 / dist 415.3・600・215.7 秒 | 2 / 2 |

読み:
- 作りの差は P で約 3% (配る作りが速い、区間は 1 をまたぐ)。buildopt §6 の 4T の P (pgo_v3/base 0.984) と同じ程度で、解けた数を 4 動かす大きさではない。
- comp07-2idx は rel240 で def が 600 秒で解けなかったが、この機械では pip install -e の作りが 3 種とも 35〜40 秒で解き、配る作りは 2 種が 600 秒。
  4T の回ごとに「40 秒前後で解ける / 600 秒で解けない」の二つに分かれる問題で、作りの差ではなく 4T の揺れ (道筋の分かれ) と読む。
  CMS750_4 も両方の作りで 600 秒と 150〜400 秒が混ざる。
- それでも、v021 (配る作り) との比べから作りの偏りを除くため、手順 1・2 の今の版は配る作り (dist) で回す形に切り替えた (手間は同じ)。
  comp07-2idx・CMS750_4 の今の版は上の res_build.jsonl の dist_t4 の 3 種を使い、plan1.json からは v021 だけを残した (72 回)。

## 5. 手順 1 の結果 (`res1.jsonl` 72 行 + comp07-2idx・CMS750_4 の dist は `res_build.jsonl`、誤答なし)

秒は求解の秒 (600 は時間切れ)。暫定解の値は時間切れの回の最後の値 (なしは暫定解なし)。

| 問題 | スレッド | v021 (種 1・2・3) | dist (種 1・2・3) | 読み |
|---|---|---|---|---|
| comp07-2idx | 4T | 600・600・263.7 (1/3) | 600・600・37.7 (1/3)、def は 35〜40 秒で 3/3 | 揺れ |
| CMS750_4 | 4T | 76.5・90.3・65.5 (3/3) | 415.3・600・215.7 (2/3)、def は 600・259.8・154.0 | **本物の後退** (3〜5 倍) |
| chromaticindex512-7 | 4T | 158.3・149.5・169.8 | 157.9・130.7・101.9 | 揺れ (今の版が速いくらい) |
| wachplan | 4T | 212.7・600・600 (1/3) | 600・600・600 (0/3) | 揺れ (どちらもほとんど解けない) |
| gen-ip054 | 4T | 389.8・215.6・250.1 | 339.2・240.6・331.6 | 揺れ |
| netdiversion | 4T | 313.5・311.5・279.1 | 248.4・187.2・227.7 | 今の版が速い |
| chromaticindex1024-7 | 4T | 336.1・406.2・361.8 (3/3) | 372.9・336.4・600 (2/3) | 揺れ |
| app1-2 | 4T | 600 (なし)・600 (なし)・600 (なし) | 600 (-41 = 最適値)・600 (なし)・600 (なし) | 揺れ (この機械では v021 が悪い) |
| neos-3216931-puriri (最適 71320) | 4T | 600 (81380) × 3 | 600 (160480・140825・160470) | **本物の後退** (暫定解の値が約 2 倍) |
| irish-electricity (最適 3723497.6) | 4T | 600 (なし・5595938・5372642) | 600 (5198000・5501794・5187210) | 後退でない (今の版がよい) |
| square47 (最適 16) | 4T | 600 (16) × 3 | 600 (なし) × 3 | **本物の後退** |
| neos-3216931-puriri | 1T | 600 (81380) × 3 | 600 (なし) × 3 | **本物の後退** |
| rd-rplusc-21 (最適 165395.3) | 1T | 600 (167343・171030・なし) | 600 (なし・186258・186480) | どちらも 2/3 で暫定解。値は v021 が約 10% よい (弱い) |

まとめ: rel240 の 4T で v021 だけ解けた 8 問のうち、同じ機械の 3 種で本物の後退と言えるのは CMS750_4 だけ (ほか 7 問は揺れ、
2 問は今の版が速い)。解なしの組では puriri (1T・4T)・square47 (4T) が本物の後退。手順 2 の対象は puriri 4T・1T、square47 4T、CMS750_4 4T。

## 6. 手順 2 (部品を 1 つずつ外す、配る作りで)

- puriri の後退の場所 (GATE、analysis/deep_puriri_20261203): 0.2.1 は 3 種とも 81380 を根の locks のサブ MIP から 175〜186 秒で出す
  (固定率 0.68、自由 1078 列 → サブ MIP 1.7 秒で最適)。今の版は locks の固定率が 0.89 (自由 472 列) まで行き、サブ MIP が 0.03 秒で実行不能。
  そこで手順 2 は `REG_KEEP='fixing rate|SUBFIX'` (run.py が ENOMOTO_MIP_LOG=1 で解き、合う行を result.keep に残す。ログは道筋を変えない) で回し、
  どの部品で固定率が 0.89 → 0.68 に戻るかも見る。
- puriri 4T (`plan2_puriri.json` → `res2_puriri.jsonl`、種 1、dist + 22 部品): 計測中。ログなしで先に回した 3 回 (enum・enumz・nra、
  3 回とも暫定解なし) は `res2_puriri_nolog.jsonl` に分けた。

- puriri 4T の結果 (25 行、種 1): どの部品を 1 つ外しても locks のサブ MIP は実行不能 (ノード 0) のままで、81380 は出ない。
  - dist・ほとんどの部品: 前処理のかけ直し 1 回、clique graph 158047 辺 (行から 99189、含意 237165)、locks の固定率 0.89、自由 472 列 / 3555。
  - ENUM_ADAPT=1st (z だけ外す): かけ直しが 2 回になり、2 回目は「10% 未満しか減らない」で使わない。clique graph 161462 辺 (行から 99396、
    含意 240346)、固定率 0.65、自由 1110 列 (0.2.1 の 1078 列に近い) でも、サブ MIP は実行不能、600 秒で暫定解なし。
  - ROWCLEAN=0 だけでは何も変わらない (0.89)。ENUM_ADAPT=0 は 0.79。
  - 最後の暫定解は部品で 121150〜161210 か、なし (dist は 160460)。0.2.1 の後の既定化の 1 つでは戻らない。
  → 固定率は鍵でない (GATE の LOCKS_EXACT と同じ結論)。locks のサブ MIP が実行不能になる元は、0.2.1 の後の既定化ではなく GAP4 の文字か、
    環境変数で戻せない前処理の変更と見る。
- CMS750_4 4T (`plan2b.json` → `res2b.jsonl`、種 1、22 部品): 0.2.1 の 65〜90 秒に戻した部品はない。速い順に restore 109.2・nra 135.9・
  btran 168.0・enum 173.5・enumz 198.9・degen 226.5・par4role 250.0・dualeq 396.3・treeeff 434.7・forceq 500.2・refacbal 577.6 秒、
  ほか 11 部品は 600 秒。dist 自身が 3 種で 215.7・415.3・600 秒と散らばるので、種 1 の 1 回では揺れの中 (単独の部品の後退とは言えない)。
- square47 4T (同じ表、dist + 22 部品、種 1): dist と 21 部品は、根の LP (前処理の後 2294 行・35733 列・非零 847 万) が約 545 秒で期限に
  止まり、ノード 0・暫定解なし。**hang (止まらない・OOM の直し 7 つ) を外した回だけ、根の LP が 10816 反復・216.6 秒で終わり、
  root heuristics の後で 16 (最適値) を出した。** → 7 つを 1 つずつ外す回を回している (`plan2c.json` → `res2c.jsonl`、0.2.1 のログつきの回も)。
- square47 4T の hang の切り分け (`plan2c.json` → `res2c.jsonl`、種 1、7 つを 1 つずつ外す + v021 のログつき):
  | 外したもの | 根の LP | 暫定解 | max RSS |
  |---|---|---|---:|
  | REFAC_DEADLINE・DL_SLOW・IPM_ORDER_BUSY・IPM_ORDER_DETACH・IPM_HEUR_GDL・TAB_MEMCAP (6 つ、どれも) | 541〜546 秒で期限に止まる | なし | 約 5 GB |
  | **MEMGUARD=0** | 10944 反復・230.3 秒 | 17 (最適 16) | 12.8 GB |
  | (v021、0.2.1) | 8512 反復・175.7 秒 | 16 | 12.7 GB |
  - 既定 (MEMGUARD あり) のログ: `MIP: memory guard: copies not made: FJ 1, race 2 (limit 14.34 GB)`。根の LP の同時実行 (race) の写し 2 つと
    FJ の写し 1 つを、メモリの見積りが上限 14.34 GB (16 GB の台) を越えるとして作らない。その結果、根の LP は残った 1 つの解き方だけで回り、
    600 秒で終わらない。MEMGUARD=0 では写しを作り、実際の最大 RSS は 12.8 GB で上限に収まっていた (0.2.1 も 12.7 GB)。
  - **square47 4T の後退の元は MEMGUARD (248891bd0、11-30 に既定化) の写し 1 つの見積りが大きすぎること** と読む (16 GB の台。rel240 の台も 16 GB)。
- GAP4 (親の知らせ、12-03 12:38): JhRi の訂正で、GAP4=k が効いたのは k (含意) のためでなく、既定の GAP4=rocn の r・o・c・n が外れたためとみられる。
  手順 2 の 22 部品には GAP4 の文字は入っていない (GAP4 の既定は 0.2.1 (74c9e6092) も de61ce3414 も `rocn` で、0.2.1 の後の既定化ではないため)。
  GAP4 の文字ごとの切り分け (puriri 4T 種 1、""・k・ocn・rcn・ron・roc・rocnk) は JhRi (analysis/deep_puriri_20261203) が回し、ここでは回さない。
  GAP4 の既定が同じなのに 0.2.1 では locks が解を出すので、r・o・c・n のどれかが、0.2.1 の後の前処理の変わり方 (行から出る辺 107303 → 99189、
  かけ直し 5 → 6 回) と組み合わさって効いている見込み。

## 7. 試作 ENOMOTO_MIP_MEMGUARD_PRE (既定は空 = 今の見張りのまま。計測の worktree /home/user/es_mg、配る作り)

- 文字: `s` 前処理の後の問題で写し 1 つの見積りを置き直す / `a` 根の LP の競争の見積りを est_ipm + 2·est_lp にする /
  `b` 競争の内点法の数値分解の前に因子 (16·nnz_l) の余地を確かめる / `c` 木の取り置きをなくす (bohle 4T で OOM、使わない) /
  `x` 競争には木の取り置きを当てない / `y` 競争の内点法の各段 (並べ替え・KKT の組み立て・reduce_fixed・IPM) の前に余地を確かめ、
  並べ替えを見捨てたら競争をやめる。`r` も bohle 4T で OOM のため外した。`sabx` は分解の確かめより前に約 8.5 GB 育って OOM、`y` で直った。
- 確かめ: fuzz 7 本 × 2 回 (ふつう・上限 3 億バイト) 誤答 0 (`fuzz_mg.out`)、check_default 一致、cargo test 457 通る。
  120 秒の 10 問 (`res_mg5`・`res_mg6`) は答えが同じ。physiciansched6-2 は 1 回目 38.8 秒 (試作なし 14.7) だったが、3 回ずつで揺れの中。
- 影響のある問題の数え (`plan_mgscan.json` → `res_mgscan.jsonl`、`mgscan_tab.py` で集計): 240 問のうち写し 1 つの見積りが 1.8 GB 以上の 15 問を
  4T・300 秒・種 1 で試作なし (mg0) と sabxy。残り 225 問は見積りが小さく断る見込みがない。段の行は `plan_mgscan2/3` (`res_mgscan2/3`) で取り直した
  (run.py は外の ENOMOTO_ を捨てるので、REG_KEEP を与えたときに ENOMOTO_MIP_MEMGUARD_LOG=1 も立てるようにした)。

  | 問題 | mg0 の断り | sabxy の断り | 根の LP (mg0 → sabxy) | max RSS GB |
  |---|---|---|---|---|
  | square47 | 競争 2・FJ 1 | FJ 1 | 300 秒で終わらず → 209〜228 秒 | 4.9 → 12.1〜12.6 |
  | bohle | 競争 2・sub-MIP 1〜4・worker 1・FJ 1 | sub-MIP 4・worker 1・FJ 1 | 26.8 → 32.6〜34.3 秒 | 8.3 → 11.7〜12.1 |
  | kasavu | 競争 2・FJ 1 | FJ 1 | 17.9 → 44.9〜46.7 秒 (反復 19124 → 37755) | 6.4 → 11.9 |
  | supportcase19 | 競争 2・FJ 1 | FJ 1 | どちらも 300 秒で終わらず | 3.1 → 5.6 |
  | temuka | 競争 2・FJ 1 | なし | 164.4 秒 → 300 秒で行なし | 3.5 → 7.5 |
  | square41 | 競争 2・強分枝 16〜24・sub-MIP 7・worker 1・FJ 1 | なし | 61.0 → 77.1〜87.8 秒 | 2.7 → 6.1〜6.4 |
  | gfd-schedulen180f7d50m30k18 | なし | 競争 1 (`b`: 因子 239.8 GB で分解をやめる) | 74.6 → 69.0〜74.6 秒 | 9.2〜9.5 |
  | 他 8 問 | なし | なし | — | ほぼ同じ |

  - 写しを持てるようになったのは 6 問 (競争の写し 2 つ)、square41・temuka は断りが 0。持てない写しは、残った分で写し 1 つ分 (s) が入らない
    FJ・sub-MIP・worker で、競争の後の使用量の上でまっとうに断っている。`y` の段でやめた回は 15 問ともない。
  - gfd は sabxy だけ競争 1 を断るが、内点法の因子の見積りが 240 GB で、分解をしても持てない (試作なしでは分解せずに単体法が勝っている)。
    根の LP の時間は変わらないので害はない。
  - 300 秒の結果: 状態と目的値は kasavu 751・cygnet・bobin・cuanza・ns1760995・neos-848589 が同じ。square41 は 28 (res_mgscan) と暫定解なし
    (res_mgscan3) で揺れる。square47 の 16 には 600 秒でも届かない (sabxy は 30、根の後の強分枝・sub-MIP の写しが持てない)。
  - 気になる点: 競争を回すと根の LP が延びる問題がある (kasavu 2.5 倍、square41 1.3〜1.4 倍、bohle 1.2 倍)。4 スレッドを競争で分け合うためと
    見るが確かめていない。持てる写しが増えて速くなったのは 300 秒の中では square47 の根の LP だけ。

## 8. 結論 (親 HEAD5 が利用者と相談して決めた、12-04)

- 試作 ENOMOTO_MIP_MEMGUARD_PRE (sabxy) は既定オフのまま残し、今の MEMGUARD を既定とする。sabxy で根の LP の同時実行 (競争) の写しを
  持てるようになっても、300 秒の中で速くなったのは square47 の根の LP だけで、kasavu (17.9 → 約 45 秒)・temuka (164 秒 → 300 秒で終わらず)・
  square41 (61 → 77〜88 秒)・bohle (26.8 → 33〜34 秒) では根の LP が遅くなった。
- 同時実行が巨大な問題で遅くなる件: 4 スレッドのうち内点法 (並べ替え・KKT の分解・クロスオーバー) の側が CPU とメモリ帯域を取り、
  主の双対単体法の反復が遅くなる (kasavu は反復も 19124 → 37755 に増えた。勝った解き方が変わった見込み) と見ているが、確かめていない。
- square47 4T の退行 (0.2.1 は 16、今の既定は 600 秒で根の LP が終わらない) は、記録に残すだけにする。元は MEMGUARD の写し 1 つの見積りが
  前処理の前の問題の大きさ (8.1 GB) によること (§6)。根の後の写し (強分枝・サブ MIP) の調べはしない。
- これで reg4t の調べは一区切り。
