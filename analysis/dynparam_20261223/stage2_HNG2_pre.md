# 段 2 (HNG2 の前処理の範囲): 前処理・プロービング・LCG の前処理の回・対称性・HNF など

- 範囲: `stage1_HNG2.md` の B 節と、D 節の前処理の部分 (LP による固定・ORBGRP・ORBPP・TREE2_FORCEQ・ENUM・DOMCOL の組・DEPDROP・代入の値)。
  対象 ○ と ? の値を、同じ判断を決める値の束 14 個にまとめた。規則は README の 3 節。コードは変えていない (読んだだけ)。
- (a) の数え方: 既存の `ENOMOTO_MIP_LOG=1` のログの前処理の行を数えた (台本は置いていない。数えた形は各束に書く)。
  - **N58**: `analysis/noinc_20261222/logs_p58/p58_def_*_s1_*` (P58 全 58 問、1T・300 秒・種 1、版 ec7f03d696)。
  - **T102**: `analysis/treeinc_20261222/logs_p58/p58_(x_)def_*` (49 問・種 1〜3 の 102 本、1T・300 秒)。
  - **T4**: `analysis/treeinc_20261222/logs_p58_t4/*def_*` (30 本、4T)。
  - 再スタートの後の前処理も同じ行を出すので、回数は「前処理の呼び出し」で数え、問題数は別に書く。
- **段 1 の判定の見直し (既定の道で通らないと分かったもの)**。束 13 にまとめた。
  - 前処理の LP による固定 (`lp_probe`、D 節の LP_PROBE_* と PRESOLVE_WORK_LP*): `ENOMOTO_MIP_ROOTLPP` の既定 `twx` の `x` で呼ばれない
    (src/mip/mod.rs:9508-9514、src/mip/solver.rs:6361-6368)。N58・T102 に `MIP: LP probing:` の行は 1 本もない (`root LP basis from the presolve LP probing: none` だけ)。
  - 主の求解の普通のプロービング (`probe`) の中だけの値: 主の求解では PRELCG `P` (既定 `APQJUK`) が `prelcg::probe_replace` に置き換える
    (mod.rs:13259)。サブ MIP では普通の `probe` を通るが、CLQPRB (`!submip`、13432)・同値な組の巡 (`!submip`、13670・13682)・PREPAR の窓 (`!submip`、13734) は
    サブ MIP で切。よって CLQPRB_G_MIN・CLQPRB_S_RHO・PRESOLVE_WORK_EQUIV2・EQUIV2_PWORK_CAP/GIVEUP・PROBE_EQUIV2_MIN_FRAC・PREPAR_*・probe:32 は既定で通らない。
  - LCG のプロービング (`P`) は普通の側と同じ上限の値を `probe_cap_values` (mod.rs:11587) から読む: PROBE0・PROBE・CLQPRB_BASE_MULT・PROBE_PASSES、
    組の本数は `probe_edge_caps` (PROBE_EDGE_CAP_MULT・CLQPRB_EDGE_MULT)。次の巡の 1% は prelcg.rs:3173 の裸の数 (mod.rs:14243 の `probe:0.01` と同じ値の別の場所)。

---

### 1. LCG のプロービング (PRELCG `P`) の手間・予算・巡

含む値:
- `ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE0` 1.15e9 (成果 0 の間の手間の上限、mod.rs:11595 → lcg.rs:1066 `ProbeCap::new`)
- `ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE` 3.0e9 (成果の後の上限。既定の PRBEXT で max(3e9, 2 × 最後に得が出た手間) に延びる、lcg.rs:1087)
- `ENOMOTO_T_MIP_CLQPRB_BASE_MULT` 2.0 (試す回数の予算 = 候補 × 2、mod.rs:11599)
- `ENOMOTO_T_MIP_PROBE_PASSES` 10 (巡の上限、mod.rs:11600 → prelcg.rs:3076)
- 次の巡の閾値 0.01 (その巡の新しい固定が候補の 1% 未満なら止める、prelcg.rs:3173 の裸の数)
- 時計の重み `PRESOLVE_WORK_PROBE_W_*` (2.5・5・68・190) は手間の時計の目盛りで、成果で動かす値でないので束に入れるだけで評価しない。

(a) 頻度:
- N58: LCG のプロービングの呼び出し 113 回。巡の数は 0 巡 4 (使い回し `PREMARG r`)・1 巡 96・2 巡 9・3 巡 2・4 巡 2。**巡の上限 10 には 1 度も当たらない**。
- PROBE0 (成果 0 のまま pwork ≈ 1.15e9 で 1 巡目の途中で止まる) に当たった: air03 (8342 列中 752 列で止まる)・eil33-2 (2 回)・mzzv42z (再スタートの後の回)・
  neos8 (同値な組 646 だけで固定 0)・nw04 の **5 問 6 回**。T102 でも air03・eil33-2・mzzv42z・neos8 の 4 問、T4 は air03・eil33-2・nw04 の 3 問。
- PROBE (成果の後) を越えて延びた: mzzv42z の最初の回 (pwork 5.99e9 = PRBEXT の延長) の 1 問だけ。30n20b8 (1.76e9)・neos-860300 (2.09e9) は上限の前に巡が終わる。
- 1% の規則が止めを決めた回: T102 の 194 回のうち、固定が 1 本以上あって 1% 未満で止まったのは blend2 (226 列中 2 本) の 1 回だけ。
  ほかは「新しい固定 0 (同値・締めだけ)」か「何も増えない」で止まっていて、0.01 を半分・2 倍にしても判断は変わらない。
- 予算 (候補 × 2) で止まった回はログで見分けられない。`P pass` の行に止まった理由を足す印が要る (下)。

(b) 成果を測れるか:
- 成果 (固定・締め・同値な組) は巡ごとに `PRELCG P pass` の行に出て、pwork (手間の時計) で割れる。その場で数えられ、プロービングの判断に帰属できる。
- ただし効きは遅れる: 固定の値打ちは根の LP・カット・木で出る (air03 は成果 0 のまま 3 秒使う。ex9・ex10 は上限を外すと問題がほぼ空になる)。
- 印 (足すなら): `PRELCG P pass` の行に `stopped: cap0|cap1|contingent|edges|none` と、そのときの `contingent` の残りを出す (lcg.rs の `ProbeCap.stopped` の理由)。

(c) 過去の記録:
- `analysis/roottime_20261221/README.md` 7・8 節: 上限を外すと ex9 48 → 26 秒・ex10 203 → 65 秒。上限を得で延ばす PRBEXT を既定化 (P58 1T 1.001・4T 1.017、「P58 では上限まで得が続く問題がない」)。成功 (動的化済み)。
- `analysis/probework_20261120/README.md`: irp は再スタートの度に PROBE0 で成果 0。前の回の成果で省く PRBWORK は、働くのが 203 問中 3 問・得が数秒で計測せずに閉じた (見送り)。PROBE_USELESS (1 回の中の空振りで打ち切る) は不採用。
- `analysis/review2_20261113.md`: プロービングの予算 3 倍 (prb3) は 16 問で +1.0% [−15.2, +20.3]、中立。
- `analysis/prepass1_20261222/README.md`: 1 回あたりの手間は HiGHS と同じで、差は件数 (PRBEXT の下でも伝播 8.4 倍)。

見立て: **中**。PROBE0 に当たるのは 58 問中 5 問で、どれも成果 0 のまま。半分にすれば air03・eil33-2・nw04 で 1〜3 秒縮むかもしれない。
2 倍で得が出る問題は P58 にはない (PRBEXT の記録)。成果 0 の側の上限は「当たり 0 の腕の打ち切り」の形で、ROOTLPP_EARLY の Jeffreys の見込みが使える。
P58 の代表 15 問では差が出にくいので、段 3 に入れるなら ex9・ex10・irp を足す。巡の上限 10 と 1% は低 (当たらない)。

### 2. 含意の組の本数の上限

含む値:
- `ENOMOTO_T_MIP_PROBE_EDGE_CAP_MULT` 10 × 非零 + 1 万 (成果の前の組の本数の上限、mod.rs:11579 → lcg.rs:1072 `with_edge_cap`)
- `ENOMOTO_T_MIP_CLQPRB_EDGE_MULT` 40 × 非零 (成果の後、下限 10 × 非零、+1 万、mod.rs:11580)
- `ENOMOTO_T_MIP_CLQPRB_EDGE_MAX` 600 万 (safe、評価しない)

(a) 頻度 (最後の `P pass` の組の数と、直前の `presolve: rows ... nonzeros` の非零から上限を出して比べた):
- 成果の前の上限 (10 × 非零 + 1 万) に届いた: N58 で 10teams・air03・cvs16r128-89・eil33-2・mzzv42z・neos-1456979・neos8 の **7 問**
  (どれも成果 0 の間。上限に届いた後も列は試し続け、組だけ捨てる)。T102 も同じ顔ぶれ (10teams を除く 6 問)。
- 成果の後の上限 (40 × 非零) に届いた回はない (最大で上限の 0.27)。

(b) 成果を測れるか:
- 組そのものはその場で数えられるが、値打ちは後で出る (クリーク表・衝突の説明・伝播)。後で使われた回数は `PRELCG Q: implied-bound propagations ... explained in conflicts ...`
  の行にあり、CLAUSELEN と同じ「使われた回数 ÷ 入れた本数」の物差しが作れる。ただしどの組が上限で落ちたかの帰属には、落とした本数を数える印が要る
  (`P pass` の行に `edges dropped by the cap N` を足す)。

(c) 過去の記録:
- `analysis/clqprb_20261112.md`: 含意の上限 40 倍・6 秒を決めた (CLQPRB)。CLQPRB の ρ ≥ 2 の判定は成功 (stage2c_history.md)。
- `analysis/scipslow_20261119/README.md` 14 節 (probework_20261120 の引用): air03 の組の 97% は行の上限で衝突グラフから落ちる。

見立て: **中**。当たる頻度は高い (58 問中 7 問) が、当たるのは成果 0 の間で、組を増やしても固定が増えるかは分からない (air03 は増やしても成果 0 の記録)。
使われた回数で測る形は作れるので、段 3 で 2 倍が効く問題があるかだけは見る価値がある。

### 3. プロービングの後の前処理のかけ直し

含む値:
- `ENOMOTO_T_MIP_PRR_MIN_FIXED` 1 (かけ直す固定の本数の下限、mod.rs:10678)
- `ENOMOTO_T_MIP_PROBE_REPRESOLVE_MAX` 2 (かけ直しの回の上限、mod.rs:10680)
- `ENOMOTO_T_MIP_PRR_MIN_ROW_FRAC` 0.1 (かけ直した結果を採る行の減りの下限、mod.rs:10747)
- `ENOMOTO_T_MIP_PROBE_EQUIV_ROUNDS` 2 (同値な組を代入してかけ直す回の上限、mod.rs:10508)

(a) 頻度:
- N58: かけ直しの 1 回目 17 回 (15 問)、2 回目は beavma の 1 回だけ (上限 2 に当たったかは分からない。3 回目に入ろうとした印がない)。
- **行の減りが 10% 未満で結果を捨てた: N58 で 9 回 8 問** (30n20b8・blp-ar98・dcmulti・drayage-25-23・misc07・neos-860300・neos-960392・roll3000)、
  T102 で 13 回 6 問、T4 で 5 問。払ってから捨てる回。
- 閾値の近くにある回 (半分・2 倍で判断が変わる): 減り 9.2% (drayage-100-23)・8.2% (bnatt500)・11.1% (drayage-25-23 で採った回)。
  ほかの捨てた回は 0〜4% (neos-960392 4.2%、misc07 0.0%、neos-860300 0.2%)。
- PREMARG `g` の見込みでかけ直しを払う前に止めた回: N58 で 2 回 1 問 (30n20b8)。
- 同値な組の代入 (EQUIV_ROUNDS) の回はログに出ない (印が要る: `substitute_probe_equiv` の入口で depth と組の数を 1 行)。

(b) 成果を測れるか:
- 成果 (行・列・非零の減り) はかけ直しの直後に `presolve: rows ... -> ...` で数えられ、手間 (ticks) で割れる。払った手間も分かる。
- ただし害は遅れて出る: 採った結果で根の頂点がずれて遅くなる (drayage-25-23)、行の減りが小さくても重い問題では根の LP が軽くなる (review2)。
  行の減りは「根の LP の手間の減り」の代わりの物差しで、目的と同じ向きとは限らない。

(c) 過去の記録:
- `analysis/prr_harm_20261106.md`: 閾値 0.1 と PRR_MIN_FIXED を足した元 (drayage-25-23 の害の手当て。momentum1 は数値の破綻)。
- `analysis/review2_20261113.md`: かけ直し 4 回・閾値 0.03 (prr) は 16 問で −0.9% [−12.5, +11.6]、中立。
- `analysis/longpre_20261202/README.md`: PREMARG `g` (見込みの効率が前処理の限界の効率を下回れば払う前に止める) を既定化。0.1 の判定は
  「手間の判定でなく害への判定」として置き換えないと決めた。`analysis/regress_20261205/kasai.md`: PREMARG `g` が疎化の後のかけ直しを飛ばして kasai が時間切れ (`s` で手当て)。
- `analysis/cutgap_20261123/README.md`: 3 つの値を外して 11 周回すと係数の締めが続く問題がある。

見立て: **高**。捨てる回が 58 問中 8 問とよく当たり、閾値の近くの問題 (drayage 2 問・bnatt500) がある。prr_harm と review2 の記録から、良い値が問題で違う
(drayage-25-23 は採ると害、重い LP の問題は小さな減りでも得) 見込みがある。段 3 では 0.05・0.2 で、行の減りと根の LP の手間・全体の秒を並べる。

### 4. 早めの短いプロービング

含む値:
- `ENOMOTO_T_MIP_PROBE_EARLY_CANDS` 64 (試す 0-1 列の数、mod.rs:14830)
- `ENOMOTO_T_MIP_PROBE_EARLY_FRAC` 0.1 (固定を採ってかけ直す下限、自由な列の割合、mod.rs:14901)

(a) 頻度:
- N58: 58 問で毎回回る (67 回)。採ってかけ直したのは 3 問 (drayage-100-23・drayage-25-23・neos8)。固定が出たのに 10% 未満で捨てたのは 3 問
  (dcmulti 1/503 列、mzzv42z 3/11717 列、**neos-960392 65/1709 列 = 3.8%**)。T102・T4 も同じ顔ぶれ。
- 判断が閾値で変わりうるのは neos-960392 だけ (ほかは 0.6% 以下か、採った問題は 67% など大きい)。

(b) 成果を測れるか: 固定の数はその場で出る。捨てた固定は後の LCG のプロービングで見つかり直すので、帰属は「後のプロービングの手間がどれだけ減ったか」になり、測りにくい。

(c) 過去の記録:
- `analysis/smallprob_overhead_20261028.md`: 早めのプロービングを入れた元 (小さい問題の前処理の固定費)。
- `analysis/neos960392_20261101.md`: 早めのプロービングの 585 固定 (1%) は閾値に届かず使わない、後の普通のプロービングで消す。

見立て: **低**。働く問題が 1 問で、捨てても後で取り直す。

### 5. 支配された 0-1 列の固定

含む値:
- `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` 0.1 (固定を採る下限、自由な列の割合、mod.rs:9614・9011)
- `ENOMOTO_T_MIP_DOMCOL_REPRESOLVE_FRAC` 0.05 (固定の後にかけ直す下限、mod.rs:9647)
- `ENOMOTO_T_MIP_DOMCOL_MAX_PAIRS` 1e6・`DOMCOL_PRED_MAX_PAIRS` 1e6・`DOMCOL_REV_MAX_PAIRS` 5e7 (調べる組の上限、mod.rs:16579・16721・16794)

(a) 頻度:
- N58: 支配の固定が 1 本以上見つかったのは 17 回 10 問、**そのうち 15 回 (10 問) を 0.1 未満で捨てた** (採ったのは 2 回)。
  捨てた割合: binkar10_1 0.3%・eil33-2 0〜1.1%・mik-250-20-75-4 0.6%・physiciansched6-2 0.6〜1.1%・mzzv42z 1.1〜4.3%・neos-3083819-nubu 2.6%・
  fiber 2.9〜3.4%・nw04・nu25-pr12 7.3%・blp-ar98 7.9% (T102・T4 から)。T102 では見つかった 23 回が 23 回とも捨てられた。
- 閾値を半分 (0.05) にすると nu25-pr12・blp-ar98 で判断が変わる。2 倍では、採った回の割合が分からないので印が要る。
- PREMARG `d` で支配の固定を省いた回: N58 で 7 回 6 問。前処理の前の支配の固定 (INTSING `o`、別の道) は air03 (2297 列) など 4 問。
- 組の上限 (MAX_PAIRS 3 つ) に当たったかはログに出ない。印: `presolve: N dominated binaries fixed` の行に、調べた組の数と上限で止めたかを足す。

(b) 成果を測れるか:
- 固定の数はその場で出るが、効きは遅れ、しかも流れの揺れが大きい。nw04 は固定 3.9% で根のカットの流れが変わり 2.35 倍遅い。採るかどうかの判断の成果は
  「その後の全部」で、その判断だけに帰属させにくい。手間の時計で割る相手 (根の LP の手間の減りなど) も、固定が少ないと揺れに埋もれる。

(c) 過去の記録:
- `analysis/vsscip_slow_20261118/tree2/README.md` 4 節: 0.1 を足した元。nw04 3.9%・nu25-pr12 3.6%・fiber 2.4% は害、rail507・fast0507 58%・air03 21% は得、
  「その間に問題がないので if で分ける」。**4T の nw04 は LMBOOST の入り方のずれで 15 → 35 秒** (1T は害なし。1T と 4T で向きが違う印)。
- `analysis/pregd_20261128/README.md`: seymour1 で 0 にする (62 本を固定) と 457.4 秒で遅い。
- `analysis/cpsatpre_20261202/README.md`: 当方が見つけて捨てた問題 29 (irish-electricity 5444 列・blp-ar98・n3div36・rail01 など)、CP-SAT は 23 問で固定。
- `analysis/waihi_20261211/README.md`: istanbul-no-cutoff の 574 列は捨てる。固定しても根の LP は同じ。

見立て: **高** (段 3 で見る価値)。見つかった固定はほぼ毎回この閾値で捨てられていて、判断を決めているのはこの値。記録は問題によって向きが逆
(得: rail507・air03、害: nw04・seymour1)。ただし害の仕組みが「流れの揺れ」なので、良い値が問題ごとに違っても、成果で動かす形 (b) は作りにくい。
段 3 では 0.05・0.2 と既定、1T と 4T の両方で見る (nw04 の 4T の印)。

### 6. 対称性の検出の手間と試行

含む値:
- `ENOMOTO_T_MIP_PRESOLVE_WORK_SYM` 2.5e7・`_SYM_LOG` 1.3e8 (検出の手間の上限、mod.rs:6904)
- `ENOMOTO_T_MIP_SYM_TRIES` 2000 (試す組の上限、mod.rs:7012)
- `ENOMOTO_T_MIP_SYMPRE_PROBE_FRAC` 0.5 (浅い探りに回す割合、symmetry.rs:1260)
- `ENOMOTO_T_MIP_SYM_TWIN_GENS` 500・`SYM_PPLEX_NEW` 100・`SYM_PPLEX_WORK` 5e7・`SYM_SST_GENS` 64・`SYM_SST_WORK` 5e7・`ORBGRP_WORK` 5e7 (生成元・置換の数と手間)
- `ENOMOTO_T_MIP_SYM_TIME` 0.3 秒 (成分分解の同型の検出 compsplit.rs:246 では壁時計がそのまま効く。主の検出では安全網)

(a) 頻度:
- N58: 前処理の後の SYMPRE の探りが **`stopped by the caps` で止まった: 15 回 12 問** (10teams・air03・blp-ar98・h80x6320d・mzzv42z・neos-827175・
  neos-860300・neos-960392・neos8・ns1116954・nw04・physiciansched6-2)。T102 は 9 問、T4 は 5 問。
- 主の検出の最後の行の `work`・`log work` が上限 (2.5e7・1.3e8) に届いた: neos-827175 の 1 問だけ。生成元が見つかったのは 20 問。
- SYM_TRIES・TWIN_GENS・PPLEX・SST・ORBGRP の上限に当たったかはログに出ない。印: 最後の `symmetry:` の行に、どの上限で止まったか (work・log・tries・time) を足す。
- 成分分解の同型の検出 (COMPSPLIT) は mzzv42z・physiciansched6-2 の 2 問で働く。0.3 秒の壁時計で、1T の決定性に響く (動的化より先に手間の時計に直す筋)。

(b) 成果を測れるか:
- 成果 (生成元・軌道の列の数) はその場で数えられ、手間で割れる。しかし値打ちはかなり遅れて出るうえ、多ければ良いとも限らない
  (nw04 は生成元 1 個 7〜8 秒・3 個 12.5〜13.4 秒で、多く見つけると根のカットの経路が変わって遅い)。「見つけた分の効き」を判断に帰属させるのは難しい。

(c) 過去の記録:
- `analysis/highs_only_20261105/G1.md`: fiball は手間の上限で軌道 254 列 (HiGHS 30202 列)。上限を上げると 30202 列を見つけるが 31.6 秒で暫定解は良くならない。
- `analysis/highs_only_20261105/G6.md`: uccase12・unitcal_7 は探索の 1 回目で上限を越え「探さなかった」。上限を外しても細分化の打ち切りで生成元 0。
  細分化を直して (HO6) 2.76 秒で 34 個。58 問では HO6 の全部入りは害 (解けた 42 → 40)。
- `analysis/slow_coll_20261219/neos-933562.md`: SYMPRE が上限で止まるが、上げても生成元は増えない。
- `analysis/symsign_20261106.md`: 行を二重にした分だけ上限に早く届き、試す組が減った。`analysis/sassy_20261110.md`: 探りの割合 0.5 と、使った分を深い探索に足す形 (動的な分け方の一種)。
- `analysis/presolve_work_20261025.md`: `_LOG` を足した元 (nw04)。

見立て: **中**。上限で止まる問題は多い (58 問中 12 問) が、記録では上限を上げても生成元が増えないか、増えても得がない (fiball・neos-933562)、
増えると遅くなる (nw04) 例が並び、効く例 (uccase12) は上限でなく細分化の作りの問題だった。成果で動かす物差しが目的と同じ向きにならない。
段 3 に入れるなら SYMPRE_PROBE_FRAC と WORK_SYM の 2 倍だけ、上の 12 問から。

### 7. オービトープの静的な扱いと REPROBE

含む値:
- `ENOMOTO_T_MIP_ORBPP_MIN_ROWS` 3・`ORBPP_MIN_COLS` 10 (静的に扱うオービトープの大きさの下限、mod.rs:7449・7453)
- `ENOMOTO_T_MIP_ORBPP_REPROBE_ROUNDS` 5・`ORBPP_REPROBE_WORK` 200 × 非零 (静的な固定の後の伝播・プロービングの回と手間、mod.rs:9738・9740)

(a) 頻度:
- N58: ORBPP の行 21 回。静的に扱わなかったオービトープを持つ問題 (`ORBPP 0 of k`) は T102 で 9 問 (misc07・neos-911970・neos8・sp150x300d など)。
  ただし既定の ORBPP `cond` は、小さいオービトープも「REPROBE で固定が増えれば静的」の成果の判定で決めるので、MIN_COLS で外れたのか cond で外れたのかはログで見分けられない。
- REPROBE は N58 で 2 問 (graph20-20-1rand 2 巡・physiciansched6-2 1 巡)。**巡の上限 5 には当たらない**。手間の上限に当たったかはログに出ない。

(b) 成果を測れるか: REPROBE の固定の数はその場で出る (cond はそれで判断している)。静的にしたことの値打ちは木で出る (遅れる)。

(c) 過去の記録:
- `analysis/orbpp_20261121/README.md`: MIN_COLS=3 で misc07 2.3〜2.6 倍速、neos-911970 は遅い。閾値に頼らない cond (REPROBE が 1 本以上多く固定するときだけ静的) を提案し、
  15 問 30 組で 14/9/7 → 13/3/6。既定 `cond` (成果の判定の成功例)。
- `analysis/presolveorder_20261204/README.md` 6 節: REPROBE_WORK で列の番号の前の方で上限を使い切り、後ろの実りのある列に届かない。上限を外すと 5 巡で 3471 列 (54〜101 秒、根に届かない)。

見立て: **低**。大きさの閾値は cond で既に成果の判定に置き換わっている。REPROBE の手間は列の順の問題で、値の問題ではない。

### 8. HNF (整数の等式の Hermite 標準形)

含む値: `ENOMOTO_T_MIP_HNFPRE_WORK` 3e8・`HNFPRE_SECS` 1.0 秒 (hnf.rs:574・576)、HNF で締めてかけ直す回の上限 3 (mod.rs:8745 の裸の数)。

(a) 頻度: N58 で HNFPRE の行 87 回、**諦めた成分 (gave_up) は 0**、回は最大 1 (round 0・1 だけ、上限 3 に当たらない)。締めた列があったのは drayage-100-23 の 1 回。

(b) 成果を測れるか: 固定・締め・合同の数は行に出るので測れるが、当たらないので測る相手がない。

(c) 過去の記録: `analysis/hnfpre_20261107.md` (上限の元)、`analysis/timedep_20261114/inv_D.md` D8 (SECS は壁時計の絶対秒、手間だけにする案、低〜中)、
`analysis/slow2_20261117/README.md` (HNFPRE_REPRE_MIN=10 の試作 wst)。

見立て: **低**。P58 では上限に当たらない。SECS は 1T の決定性のために手間の時計に寄せる (動的化でなく直し) のが先。

### 9. 前処理 (presolve.rs、LP と MIP の共通) の停滞の回数と予算

含む値:
- `ENOMOTO_T_EQPROP_ROUNDS` 2 (presolve.rs:767)、`ENOMOTO_T_DOUBLETON_STRIKES` 1 (presolve.rs:1088)、`ENOMOTO_T_PARALLELCOLS_STRIKES` 2 (presolve.rs:1373)
- `ENOMOTO_T_PRESOLVE_WORK_BUDGET` 200 × 大きさ (presolve.rs:602)、`ENOMOTO_T_FIXPOINT_RELTOL` 1e-3 (presolve.rs:1476)
- `ENOMOTO_T_MAX_FILLIN` 10 (aggregator.rs:327・1105)、`ENOMOTO_T_PRESOLVE_PARALLEL_KEPT_TRIES` 64 (parallelcols.rs:242)

(a) 頻度: MIP のログには前処理全体の `rows A -> B, free columns ..., nonzeros ...` しか出ず、**数えられない**。
印: `run_extended` の外側の回ごとに、段ごとの消した行・列・非零と読んだ非零、止めた理由 (不動点・予算・strike・EQPROP の回の終わり) を 1 行
(既存の診断 `ENOMOTO_PROF_PRESOLVE` の出力に、止めた理由と strike の数を足すのが小さい)。

(b) 成果を測れるか: 段ごとの消した数 ÷ 読んだ非零はその場で数えられ、帰属もはっきりしている (PREMARG と同じ形が使える)。遅れは小さい。

(c) 過去の記録: 2026-09 の LP の前処理の作り (`analysis/presolve_pipeline_20260924_031005.md` で EQPROP の回・MAX_FILLIN の候補の値を並べた、
`analysis/greenbea_20260921_230908.md` で EQPROP の回 2・3 を試した、`analysis/neos_20260926_000736.md` で PARALLELCOLS_STRIKES に触れる)。動的化の試みはない。

見立て: **低〜中**。成果の測り方は一番素直だが、MIP では前処理の本体が軽く (前処理の秒の大半はプロービング・対称性・LCG)、当たる頻度も分からない。
段 3 の前に印で数え、strike や予算で止めた回が多ければ上げる。

### 10. 行の形の上限 (クリーク表・クリークの拡張・持ち上げ・強制等式)

含む値: `ENOMOTO_T_MIP_CLQ_MAX_ROW_LITS` 2000・`CLQ_MAX_ROW_EDGES` 2 万 (clique.rs:67・69)、`ENOMOTO_T_MIP_CLIQUE_EXTEND_MAX` 1000 (mod.rs:8000)、
`ENOMOTO_T_MIP_LIFTSPP_ROWLEN` 64・`LIFTSPP_GROW` 1.0 (liftspp.rs:146・147)、`ENOMOTO_T_MIP_TREE2_FORCEQ_MAXLEN` 1000 (mod.rs:8535)。

(a) 頻度:
- クリークの拡張の全体の上限 (`net ... nonzeros against the cap`): N58 の 82 回で届いた回なし。1 行あたりの上限 1000 に当たったかはログに出ない。
- LIFTSPP: 持ち上げた行があったのは N58 で 1 問 (drayage-25-23)、T102 で 3 問。予算 (GROW) に届いた回なし。ROWLEN で外した行の数はログに出ない。
- CLQ_MAX_ROW_*: CLQTAB の中の互換の展開の範囲だけで、当たる回は出ない。FORCEQ_MAXLEN: TREE2_FORCEQ の足した等式は N58 の 133 回中 132 回が 0 (残り 1 回で 9 本)。
- 印: 各行に「長さの上限で外した行の数」を足す。

(b) 成果を測れるか: 拡張・持ち上げで足した非零はその場で数えられるが、値打ちは根の LP・カットで出る (遅れる)。

(c) 過去の記録: `analysis/clqprb_20261112.md` (クリーク表の上限)、`analysis/typegap_20261214` (LIFTSPP の形の絞り)。動的化の試みはない。

見立て: **低**。全体の上限・予算には当たらない。

### 11. 早めの FJ・Local-MIP (目的が全部 0 の問題の前処理の中)

含む値: `ENOMOTO_T_MIP_FEAS_FJ_EARLY_FRAC` 0.1 (時間上限の割合、上限なしは 10 秒、mod.rs:4049)、`ENOMOTO_T_MIP_FEAS_EARLY_LMIP_THREADS` (threads/4).max(1)
(mod.rs:5781、4T だけ)、`ENOMOTO_T_MIP_FEAS_EARLY_LMIP_SLICE` 0.2 (mod.rs:5810)。

(a) 頻度:
- 働くのは目的が全部 0 の問題だけ: N58 で ns1116954 (上限 29.95 秒のうち 12.87 秒で FJ が見つける)・physiciansched6-2 (上限 0.01〜0.02 秒、前処理の期限で短い) の 2 問。
  T102 の ns1116954 は 10.3〜16.6 秒 (3 種)。T4 の bnatt500 は上限 6.0 秒を使い切って見つからない (**上限に当たった 1 回**)。
- 1T は `budget in ticks true` (手間の時計) で数えている。

(b) 成果を測れるか: 成果は「見つけたか」の 0/1 で、見つけた時点ですべて終わる (最適)。腕 (FJ・Local-MIP) ごとの当たりは数えられ、FJLCG の Thompson と同じ形にできる。
ただし 1 問 1 回で、学習の回数がない。

(c) 過去の記録:
- `analysis/feas_early_lmip_20261102.md`: 良い分け方が問題で逆 (ns1116954 は FJ 4 本が要る、fhnw-binpack4-48・neos-3004026-krka は Local-MIP が解く)。FJ 3 + Local-MIP 1 (fl31) を選んだ。
- `analysis/mittelmann_ready_20261103/threads.md`: 4 以上で 3:1。見つからないときの損は 0.1 × 時間上限 (ns1952667 などで木のノードが 1〜2 割減る)。
- 似た配分の成功例: FJLCG `c` (stage2c_history.md)。

見立て: **中**。良い分け方が問題で違う記録があり、FJLCG の形が当てはまる。ただし P58 に該当が 2〜3 問しかなく、4T だけで効く値 (THREADS) が主。
段 3 は P58 でなく目的 0 の問題の組 (feas_early_lmip の 9 問) でやる別枠。1T と 4T で効き方が違う (1T は FJ と Local-MIP の交互) 印。

### 12. 大きさ・形で方式を選ぶ閾値 (畳み・大きな問題向け・密 QR・研磨)

含む値: `ENOMOTO_T_FOLD_MAX_RATIO` 0.95 (lp_fold.rs:1370)、`ENOMOTO_T_LARGE_PRESOLVE_MIN_ROWS` 1 万行 (presolve.rs:587)、
`ENOMOTO_T_DENSE_DENSITY_THRESHOLD` 0.03 (solver.rs:8955・redundancy.rs:96)、`ENOMOTO_T_MIP_G5SEQ_C` 0.5 × (行+列) (mod.rs:2304)。

(a) 頻度:
- FOLD: T102 の s1 で縮みの割合 0.95〜1.0 で畳まなかった問題が 32 問 (0.953〜0.999)。畳んだ 5 問の割合は 0.06〜0.93。0.95〜0.96 の問題は 7 問
  (assign1-5-8・gt2・neos-911970・mzzv42z・beavma・misc07・ns1116954) で、閾値を 0.96 にすると判断が変わるが、縮みは 4〜5% だけ。
- LARGE_PRESOLVE_MIN_ROWS・DENSE_DENSITY: 問題の大きさ・密度で決まり、当たる・当たらないは問題で固定。G5SEQ_C は最後の研磨の LP の反復の上限で、ログに当たった印はない。

(b) 成果を測れるか: どれも「どちらの方式で解くか」の一度きりの選びで、成果は LP の速さ。解の質の判断ではない。

(c) 過去の記録: `analysis/drcr_20261110.md` (FOLD の割合)、`analysis/seba_presolve_20260923.md` (LARGE_PRESOLVE_MIN_ROWS の Netlib の A/B)、
`analysis/candabl_20261202/README.md`・`analysis/presolve_pipeline_20260924_031005.md` (DENSE_DENSITY)。動的化の試みはない。

見立て: **低**。成果で動かす判断でない (大きさで方式を選ぶ)。

### 13. 既定の道で通らなかった値 (段 1 の見直し、段 3 に回さない)

含む値:
- 前処理の LP による固定: `ENOMOTO_T_MIP_PRESOLVE_WORK_LP` 1.25e9 (mod.rs:11014)・`LP_PROBE_ITER_MULT` 2.0 (+5000、11173)・子の LP の反復 200〜2000 (11174)・
  `LP_PROBE_PASSES` 3 (11175)・`PRESOLVE_WORK_LP_GIVEUP_COLS` 8 (11182)・`LP_PROBE_GIVEUP_TIME_MULT` 1.0・`PRESOLVE_WORK_LP_GIVEUP` 2e7 (11197)・
  `PREPAR_LP_BSZ_MAX` 16 (11284)・`PRESOLVE_WORK_LP_BASIS` 1.5e8 (11506)。
- 主の求解の普通のプロービングの中だけの値: `CLQPRB_G_MIN` 1・`CLQPRB_S_RHO` 2.0・`PRESOLVE_WORK_EQUIV2` 5e7・`EQUIV2_PWORK_CAP` 5e8・`EQUIV2_PWORK_GIVEUP` 1e8・
  `PROBE_EQUIV2_MIN_FRAC` 0.05・`PREPAR_BLOCKS` 4・`PREPAR_BSZ` 8・`PREPAR_BSZ_MAX` 32・`PREPAR_CLONE_MULT` 0.25・`PREPAR_BSZ_WORK_MAX` 64・`PREPAR_EQ_BSZ` 32・probe:32。
- `ENOMOTO_T_MIP_ENUM_ROWS`・`_FAILS` 400・6 (PRELCG の手間の上限 pcap があるときは使わない、stage1 D 節の備考のとおり)。

(a) 頻度: LP による固定は N58・T102 で 0 回 (`MIP: LP probing:` の行なし)。普通のプロービングの行 (`MIP: probing: CLQPRB=...`・`equivalence pass`・`PREPAR`) も 0 回。

(b)・(c): 根の後の LP プロービング (ROOTLPP、STAGEEFF・ROOTLPP_EARLY で既に動的、A 節) が LP による固定の役を持つ。CLQPRB の ρ の判定は成功例
(`analysis/gate2_20261117/clqprb_s`) だが、今は `P` の置き換えで通らない。

見立て: **対象外** (段 1 の表の対象を `×` (既定の道で通らない) に直すのがよい)。

### 14. サブ MIP の前処理のプロービング

含む値: `ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_SUB` 5e8 (mod.rs:13632)、`ENOMOTO_T_MIP_PROBE_WORK` 20 × 非零 + 10 万 (13401)、
`PROBE_PASSES` 10 と次の巡の 0.01 (mod.rs:14243、普通のプロービングの側)、`PROBE_EDGE_CAP_MULT` (サブ MIP の側)。

(a) 頻度: サブ MIP の中のログは出ない (verbose が切)。**数えられない**。印: サブ MIP の前処理の終わりに、プロービングの試した列・固定・pwork・止めた理由を
親のログに 1 行 (サブ MIP の種類ごとに集計して求解の終わりに出す形でもよい)。

(b) 成果を測れるか: サブ MIP 1 本の中の固定は数えられるが、成果 (サブ MIP の解) との帰属は弱い。サブ MIP の手間の配分そのもの (SUBMIPBANK) は失敗例。

(c) 過去の記録: mod.rs:13396 の注 (30n20b8・neos-860300 で PROBE_WORK を決めた)。`analysis/submipbank_20261207` (サブ MIP の門と上限を成果で配る試みは既定に入れない)。

見立て: **低**。数える印を足してから。

---

## 段 3 の候補 (この範囲から)

高の順。どれも「当たる頻度」が既存のログで確かめられたもの。

1. **束 3 プロービングの後のかけ直し (PRR_MIN_ROW_FRAC 0.1 を主に、PROBE_REPRESOLVE_MAX・PRR_MIN_FIXED を添える)**: 58 問中 8 問で払ってから捨てていて、
   閾値の近く (8〜11%) の問題が 3 本ある。記録で良い向きが問題で逆 (drayage-25-23 は採ると害、重い LP の問題は小さな減りでも得)。成果 (行・非零の減り ÷ ticks) は
   その場で測れ、PREMARG と同じ形の損益分岐が作れる。段 3 は 0.05・0.2、問題は上の 8 問と drayage-100-23・bnatt500・mzzv42z。
2. **束 5 支配された 0-1 列の固定 (DOMCOL_MIN_FRAC 0.1、REPRESOLVE_FRAC 0.05)**: 見つかった固定の 9 割が閾値で捨てられ、判断を決めているのはこの値。記録で問題ごとに逆向き
   (rail507・air03 は得、nw04・seymour1 は害)、しかも nw04 は 4T だけで害 (1T と 4T で向きが違う印)。成果で動かす形 (b) は作りにくいので、
   段 3 の結果が「問題で分かれる」なら、次に「固定の割合以外の何で分かれるか」を調べる順になる。問題は N58 の 10 問と rail507・fast0507・seymour1。
3. **束 1 LCG のプロービングの成果 0 の間の上限 (PRESOLVE_WORK_PROBE0 1.15e9)**: 58 問中 5 問で成果 0 のまま上限まで使う。成果は巡ごとに ticks で数えられ、
   ROOTLPP_EARLY と同じ「当たり 0 の腕の見込み」の形が使える。成果の後の側は PRBEXT で既に動的。P58 だけだと差が出にくいので ex9・ex10・irp を足す。
4. **束 2 含意の組の本数の上限 (PROBE_EDGE_CAP_MULT 10)**: 58 問中 7 問で届く (成果 0 の間)。後で使われた回数 (`PRELCG Q`) で CLAUSELEN の形の物差しが作れる。
   2 倍で固定・下界が変わる問題があるかを、束 3 と同じ 15 問で見る (束 1 と同時に動かすと帰属できないので別の腕にする)。
5. (中、別枠) **束 11 早めの FJ・Local-MIP の配分**: 良い分け方が問題で逆の記録があり、FJLCG の Thompson の形が当てはまるが、P58 には 2〜3 問しかない。
   目的 0 の問題の組で、4T で見る。

段 3 に回さないもの: 束 6 (対称性: 上限には当たるが、上げても生成元が増えない・増えると遅い記録が並ぶ。入れるなら SYMPRE_PROBE_FRAC の 2 倍だけ)、
束 4・7・8・10・12 (当たらない・成果の判断でない)、束 9・14 (印で数えてから)、束 13 (既定の道で通らない)。

段 3 の前に足す印 (道筋を変えない、既定は切。stage2.md の計画の 0 の `ENOMOTO_MIP_DYNCOUNT=1` に入れる):
- `PRELCG P pass` の行に止めた理由 (cap0・cap1・予算・組の上限) と上限で捨てた組の数 (束 1・2)。
- 支配の固定の採否の行に、採った回の割合と組の上限で止めたか (束 5)。
- 同値な組の代入のかけ直しの回 (束 3)、presolve.rs の外側の回の止めた理由 (束 9)、対称性の検出の止めた上限 (束 6)、サブ MIP のプロービングの集計 (束 14)。
