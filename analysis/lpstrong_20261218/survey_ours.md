# ENOMOTO の前処理の在庫 (LP 緩和の下界を締める手法、2026-12-18 時点の作業木を読んだだけ)

- 読んだもの: `src/presolve.rs`・`src/presolve/`、`src/mip/mod.rs` (`presolve_mip` 8395、`presolve_mip_depth` 8505、`solve_problem_inner` の前処理の後段 3824-4700)、`src/mip/` の関係する模組、analysis/presolvegap_20261213・worse_dual3_20261212・cutgap_20261213 の README。ビルド・実行はしていない。
- 既定か試作かの判定: `env_def!("名前", "値")` は未設定で入り `=0`・`off` で切 (src/lib.rs:67-77)。`env_str!` は付けたときだけ入るのが普通だが、**`env_str!` でも未設定を既定入りに書いている所がある** (例: `ENOMOTO_MIP_CLRSYM` は `map_or(true, …)` で既定入り clrsym.rs:26-27、`ENOMOTO_MIP_SMS` は未設定で `p` sms.rs、`ENOMOTO_MIP_PROPROW` は未設定で `s` proprow.rs:28-36、`ENOMOTO_MIP_NO_…` の形は既定入りを切る印)。下の表は各所の判定の式まで読んで書いた。
- 「確」はファイル:行を読んで確かめたこと、「推」は推測 (読んだ範囲からの見立て) を表す。
- **大事な前提 (確)**: 既定では前処理のプロービングは `ENOMOTO_MIP_PRELCG` (既定 `APQJUK`、prelcg.rs:112) の `P` で LCG の `probe_sweep` に置き換わる (mod.rs:12674-12745 で `prelcg::probe_replace` を呼んで return)。そのため **旧来の `probe()` の本体 (mod.rs:12746 以降) にある試作 (`PROBE_STRENGTHEN`・`IMPLAGG`・`PRBDUAL`・`PROBE_CLIQUE`・`SCCEQ` の `p`・`ENUM_PRESOLVE` の列挙・`EQUIV2` など) は、既定の道では通らない**。通るのは `ENOMOTO_MIP_PRELCG=0` (または `P` を外した値) のときと、サブ MIP (ただし多くは `!submip` の条件つき) だけ。

## 前処理の流れ (既定、確)

`solve_mip_inner` (VUBAGG mod.rs:1212、FOLD 1197) → `presolve_mip` (INTSING の `o` で DOMCOL を先に 8417-8441) → `presolve_mip_depth`: 幅の小さい列の固定 8530 → TREE2_FORCEQ / FORCEQ_INT 8553-8569 → 核の前処理 `run_extended_mip` 8604 → 係数の強化・整数行の正規化 8638-8646 → VBLIFT 8649-8683 → 平行な行の併合 8687 (+ 等式ができたらかけ直し 8767) → 早めのプロービング 8822 → (PRECHAIN 8849) → VBCLQ e 8874 → PRELCG の回 8908 → LP による固定 8930 → PRELCG の回 8966 → プロービング 8996 → DOMCOL 9010 → 同値の代入 9081 → (外で) DUALEQ late 3914-3980 → HNFPRE 3984 → クリーク行の拡張 4517 → ROWCLEAN 4520 → SMS 4537 → 構造 4572 → DEPDROP → ROWDOM 4602 → COMPSPLIT 4619 → 対称性 4622 (`add_symmetry_rows` 6454)。

## 1. 係数の強化

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 片側の行の 0-1 列の係数の強化 (SCIP/HiGHS の coefficient tightening、大 M の `x ≤ M y` の M も縮む) | ある | 既定 (切は `ENOMOTO_MIP_NO_COEF_TIGHTEN`) | **片側の行だけ** (等式・範囲の行は扱わない)、行の最大活動量が有限、対象は幅 1 の整数列。縮めた後の係数が 1e-6(1+\|b\|) 以下になる行は飛ばす (`COEF_TIGHTEN_TINY` で縮める) | mod.rs:8638-8646 (呼び)、15168-15276 (本体、片側の判定 15199-15206、tiny 15237) |
| 一般整数列への係数の強化 | ある | 試作 `ENOMOTO_MIP_COEF_TIGHTEN_GENERAL` | 両側の境界が有限な整数列 (右辺は d·u だけ動かす)。gt2 の LP 13460→20146.8、mik-250 で遅く既定にしない (コメント) | mod.rs:8641、15180-15196 |
| 両側の行 (等式・範囲) の係数の強化 | ない | — | `tighten_coefficients` は片側だけ (確)。IMPLAGG・CLQACT も片側だけ | mod.rs:15199-15206、12532-12538 |
| 整数行の正規化 (gcd で割り右辺を丸める) | ある | 既定 (`ENOMOTO_MIP_FZ2_FIX` の `n` で余裕を調整) | 整数列だけ・係数整数の片側の行 | mod.rs:15289、8643 |
| 含意で締めた境界による 0-1 列の係数の強化 (Chen ら / HiGHS PR #3264 の形) | ある | 試作 `ENOMOTO_MIP_IMPLAGG` (旧 `probe()` の道だけ。既定の P の道では通らない) | 片側の行、0-1 列 y の両側の値での残りの最大を `implied_bounds` で締める | mod.rs:12532-12620、14008-14016 |
| クリーク分割を使う行の活動量での係数・境界の締め | ある | 試作 `ENOMOTO_MIP_CLQACT` | 片側の行の 0-1 列の係数 + 連続・一般整数の境界。衝突は前処理後の元の行から作る組だけ (プロービングの含意は使わない)。根の最初の前処理だけ | mod.rs:11924-12057、8816-8818 |
| CBC 型のプロービングによる行の強化 (`strengthenRow`) | ある | 試作 `ENOMOTO_MIP_PROBE_STRENGTHEN` (旧 `probe()` の道だけ) | 行ごとに係数の絶対値の和が最小の置き換え 1 本 | mod.rs:13124-13128、13969-14005、14067 |
| VUB 行の連続列の境界を LP で締めて M を縮める (CBC `tightenVubs`) | ある | 試作 `ENOMOTO_MIP_TIGHTEN_VUBS` | 連続 1 本 + 0-1 1 本の行、候補 200 本・1 秒、根の 1 回だけ | mod.rs:8789-8809、10216-10226 |
| 大 M のパッキング行の分解 (`a y + Σ c x ≤ b` → `x_i + y ≤ 1`) | ある | 試作 `ENOMOTO_MIP_BIGM_SPLIT` | 0-1 列だけ・係数正の ≤ 行で y=0 冗長・y=1 で他が全部 0 のもの (SCIP の knapsack の分解) | mod.rs:1233-1246、9432-9440 |
| 大 M の順序の行から 2・3 循環の節を足す | ある | 試作 `ENOMOTO_MIP_BIGMCYC` | 列は変えない | mod.rs:1248-1262 |

## 2. プロービング

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| プロービングによる固定・境界の締め (既定の道 = LCG の探り) | ある | 既定 `ENOMOTO_MIP_PRELCG=APQJUK` の `P` (`=0` で旧 `probe()`、旧来の道の切りは `ENOMOTO_MIP_NO_PROBING`) | 0-1 列を両側に置いて伝播。**`ENOMOTO_MIP_PRBSIMPLE` の既定 `fcn`** で、片側の伝播の 2 段目 (連続列の固定点) なし・連続列の変化を記録しない (両側共通の連続列の境界と連続列への片側の含意を出さない)・探りの中の短い行の列挙なし (lcg.rs:1604-1615)。並列 `PRBPAR` 既定 (prelcg.rs:2860-2868) | mod.rs:8996-9002、12674-12745、prelcg.rs:2757-2830、lcg.rs:1636 |
| 早めのプロービング (少し探って多く固定できたらかけ直す) | ある | 既定 (切は `ENOMOTO_MIP_NO_PROBE_EARLY_REPRESOLVE`) | 根の前処理、サブ MIP では使わない | mod.rs:8822-8843、14231 |
| 含意 (0-1 どうしの衝突の組 = クリーク表の 2 文字) | ある | 既定 (旧道の切りは `ENOMOTO_MIP_NO_PROBE_IMPLICATIONS`) | `conflict_edges` に入れ、クリーク行の拡張・クリークのカットが使う。本数の上限は非零の 10 倍 + 1 万 (CLQPRB で 40 倍・600 万) | mod.rs:12840-12842、12930-12938、prelcg.rs:2800 |
| 含意を後の列の伝播に使う (HiGHS のクリーク表での伝播) | ある | `ENOMOTO_MIP_CLQPRB` は既定 `1dgrs` (`CLQPRB_DEFAULT_ON = true`)、`PROBE_CLIQUE` は試作。どちらも旧 `probe()` の道の設定 (既定の P の道は LCG の定義域が含意を持つ — 推) | `g`: 既定の形で成果が出たときだけ含意を使う形でやり直す。`r`・`s` で戻す | mod.rs:12066-12083、13099-13105、12850-12910 |
| 0-1 列以外への片側の含意 (implied bound カットの元) | ある | 既定 (`ENOMOTO_MIP_NO_IMPLBD_CONT` で切)。ただし既定の P の道は `PRBSIMPLE` の `c` で**連続列への含意を出さない** (確: lcg.rs:1607)。一般整数への含意は出る (推) | カットで使う (前処理で行を書き換えない) | mod.rs:12843、lcg.rs:2095-2104 |
| 同値な 0-1 列の検出と代入 (x_k = x_j / 1 − x_j) | ある | 既定 (旧道の切りは `ENOMOTO_MIP_NO_PROBE_EQUIV`)。2 巡目 `ENOMOTO_MIP_PROBE_EQUIV2` は既定 `1` (旧道、再スタートでは使わない)。`PROBE_EQUIV_ALL` は試作 | 0-1 列どうしだけ。等式を足して前処理の 2 項等式の消去が代入 | mod.rs:9081 (`substitute_probe_equiv` 9918)、13087-13098、13582、13818-13821、lcg.rs:2070 |
| 0-1 でない列 y の代入 y = a + (b−a)x (HiGHS の probing substitution) | **ない** | 診断 `ENOMOTO_MIP_DEBUG_PROBE_SUBST` で数えるだけ | analysis/prbsubst_20261117: sat_rens では候補 0 本 | mod.rs:13900-13940 |
| プロービングによる持ち上げ (Achterberg ら 2020 の liftingForProbing に当たる: 含意で行に列を足す) | ある | 試作 `ENOMOTO_MIP_LIFTSPP` (`=lp` 前後の LP で門、`=m` min-max の形だけ、`=c` カットとして溜める) | 片側の行 r と、r の正の係数の 0-1 列を含む集合詰めの行 S。S の列で r に無い x_k を α_k = b − (x_k=1 のときの r の最大) で足し、平行な行を併合。toguru の根の LP 1121.0 → 1483.7 (worse_dual3 4 節)。既定の P の道の中で呼ぶ (mod.rs:12684) | liftspp.rs:1-20、mod.rs:12684-12730、3840-3849 |
| プロービングの中の双対の固定 (HiGHS PR #3244) | ある | 試作 `ENOMOTO_MIP_PRBDUAL` (旧道だけ) | 各分岐の伝播の後に双対の固定、両分岐の外包で締める | mod.rs:13129-13131、12438-12530 |
| 根のカットのループの中の遅延プロービング (HiGHS `separateImpliedBounds`) | ある | 試作 `ENOMOTO_MIP_LAZYPROBE` (12-14 に誤って既定入りだった版あり、直し済み: cutgap 12 節) | LP 解で小数の未探索の 0-1 列。前処理ではなく根 | lazyprobe.rs:1-31 |
| 探りを成果に数えるクリーク辺 (全部探る形) | ある | 試作 `ENOMOTO_MIP_PRBCLQ` (`=2`・`2s`・`2v`)。線は止めた (presolvegap 14 節) | nursesched-medium の根 35→58 は全部探るときだけ | lcg.rs:908-923 |
| LP による固定 (前処理の LP プロービング) | ある | 既定 (`ENOMOTO_MIP_LPPROBE_FIX=d` 既定、`ENOMOTO_MIP_NO_LP_PROBE` で切 — 推: 切の印の場所は未確認) | 根の前処理、固定したら前処理をかけ直す | mod.rs:8930-8963、10407、12100-12114 |
| 領域のプロービング (2 領域で覆い、打ち切り値で片方を消す) | ある | 試作 `ENOMOTO_MIP_REGPROBE` | 非厳密 (打ち切り値に頼る) | regprobe.rs:1-34 |
| 含意グラフの強連結成分による同値・固定 | ある | 試作 `ENOMOTO_MIP_SCCEQ` (`p` は旧 `probe()` の道) | 行・プロービングの組・学んだ長さ 2 の節 | scceq.rs:1-30、mod.rs:13844-13870 |

## 3. 行の解の列挙 (HiGHS の Enumeration)

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| PRELCG `P` の巡の中の列挙 | ある | 既定 `ENOMOTO_MIP_PRBENUM=bm` (2026-12-14 既定化)。`k`・`a`・`o`・`c` は試作 | `b`: `PRBSIMPLE` の `n` があっても回し、行の数・空振りの上限・途中の止めを使わず探りと同じ手間の上限だけで止める。`m`: 成果のなかった変わらない行を次回外す。net12 の根の LP 68.40 → 128.29 (presolvegap 9 節) | lcg.rs:1617-1634、1796、mod.rs:14509-14520、14743、14779-14792 |
| 列挙の本体 `enumerate_rows` | ある | 既定の道では上の PRBENUM から。旧道では `ENOMOTO_MIP_ENUM_ADAPT` 既定 `1stz` が `ENUM_PRESOLVE=all` を入れる。`ENUM_WHERE`・`ENUM_EDGES` は試作 | 固定されていない列が**全部 0-1 で 2〜8 本の行** (`MAX_ROW = 8`)。全解の境界の弱い方で締め、行の中で常に同じ・逆の値の組を同値に。旧道の上限つき形は 400 行・空振り 6 行 | mod.rs:14330-14368、14737-14776、13686-13696 |

## 4. クリーク

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| クリーク表 (衝突グラフ) | ある | 既定 | 文字 2j/2j+1。元の行 (長い行は上限 `MAX_ROW_LITS`・`MAX_ROW_EDGES` で辺にしない) + プロービングの含意 `conflict_edges`。カット・拡張・VBCLQ が使う | clique.rs:1-30、mod.rs:12840 |
| クリーク行の拡張 (行の全文字と衝突する文字を足す、HiGHS の clique merging の lifted nonzeros に当たる) | ある | 既定 (切は `ENOMOTO_MIP_NO_CLIQUE_EXTEND`)。足す総量の上限 `ENOMOTO_MIP_CLQEXT_CAP` 既定 (正味の増えで比べる) | 0-1 列だけの「文字の和 ≤ 1」の片側の行。1 行 1000 文字まで。拡張で同じ・含まれる行は消す。サブ MIP は `CLIQUE_EXTEND_SUBMIP` のときだけ。brazil3 の根 2 → 20 (presolvegap 1 節) | mod.rs:7306-7311、7447-7490、4517 |
| 行から先に拡張 | ある | 試作 `ENOMOTO_MIP_CLIQUE_EXTEND_ROWS_FIRST` | mzzv42z 向け | mod.rs:7470 付近 |
| 等式のクリークで全文字と衝突する文字を 0 に固定 | ある | 試作 `ENOMOTO_MIP_CLIQUE_EXTEND_FIX` | | mod.rs:7310、7472 付近 |
| ナップサック行に隠れたクリークを集合詰めの行にして拡張 | ある | 試作 `ENOMOTO_MIP_CLQEXT_KNAP` | 0-1 だけ・係数 ±1 でない行。重みの大きい順の上から k 個 (k ≥ 3)。neos-950242 の根 1 → 4 | mod.rs:7313-7380、7490 |
| 長い行のクリークを行の形のまま持つ | ある | 試作 `ENOMOTO_MIP_CLQROW` | カットの分離側 | clique.rs:21 |
| 集合詰めの行による行の持ち上げ (LIFTSPP) | ある | 試作 (上の 2 節) | | liftspp.rs |
| 変数の下限の行をクリークでまとめる (`z ≥ c_i x_i` → `z ≥ Σ c_i x_i`) | ある | 既定 `ENOMOTO_MIP_VBLIFT=lmg` の `m` (2026-12-14) | x_i がクリークに入る、z は 0-1 でない。waihi の LP 0.37 → 5 | vblift.rs:1-30、mod.rs:8649-8683 |
| カットの係数をクリーク表で締める | ある | 試作 `ENOMOTO_MIP_CUTCLQ` (前処理ではなくカット) | | cutclq.rs:1-57 |
| 目的の上限 + クリーク表の含意による固定 (SCIP pseudoobj) | ある | 既定 `ENOMOTO_MIP_VBCLQ=e` | 打ち切り値に頼る固定 | vbclq.rs:1-10、solver.rs:394-395、mod.rs:8874-8905 |

## 5. ナップサック・GUB

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| ナップサック行の係数の締め (0-1) | ある | 既定 (1 節の係数の強化そのもの) | 片側だけ、列を独立に見る (GUB を見ない) | mod.rs:15177 |
| GUB (クリーク分割) を使うナップサックの係数の締め | ある | 試作 `ENOMOTO_MIP_CLQACT` (前処理)、試作 `ENOMOTO_MIP_CUTCLQ` (カット) | 1 節参照 | mod.rs:11924、cutclq.rs |
| GUB 被覆 | ある | 試作 `ENOMOTO_MIP_GUBCOVER` (カット、c-MIR の候補) | | cutclq.rs:28-32 |
| 前処理での被覆の持ち上げ・ナップサックの持ち上げ | ない (推) | — | 持ち上げた被覆はカットの側 (`extended_cover` cuts.rs:1911、lifted flow cover) にあり、前処理で行を書き換えるものは見つからない | cuts.rs:1911 |
| ナップサックの分解 (大 M) | ある | 試作 `ENOMOTO_MIP_BIGM_SPLIT` | 1 節参照 | mod.rs:9432 |

## 6. 変数上限の分割・まとめ

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| VUB 行の双対の集約 (x_j = y に置き換え) | ある | 既定 `ENOMOTO_MIP_VUBAGG=1` (割合の下限 `ENOMOTO_T_MIP_VUBAGG_MIN_FRAC` は既定 0) | 行 `Σ a_j x_j − M y ≤ 0` (右辺 0、x・y は 0-1、a_j > 0、Σa ≤ M)、x_j の費用 ≤ 0 で上向きの錠がこの行だけ。FOLD・前処理の前、サブ MIP では使わない | mod.rs:1210-1228、9092 (doc 9086-9091) |
| 0-1 の `x ≤ y` による y の項の除去 (HiGHS 1.16 Implied variable bound aggregation) | ある | 既定 `ENOMOTO_MIP_VBLIFT=lmg` の `l` (`g` はまとめが無ければ書き換えを戻す門) | ≤ の形の片側の行、残りの最大活動 M ≤ b − a_y。`x ≤ y` の組は 1 万まで | vblift.rs:1-36、mod.rs:8649-8683 |
| 集約した結びつき `Σ a x ≤ M y + b` を列ごとの `x_k ≤ b_k + (u_k − b_k) y` に分ける (IBAGG 型) | ある | 試作 `ENOMOTO_MIP_IBAGG` (前処理ではなく根のカット) | 0-1 列がちょうど 1 本で残りが全部連続、連続列の下限が有限。u_k は他の行からも取る (施設配置 neos-848589) | ibagg.rs:1-18 |
| 強制行から 2 項等式 `x_k = v0 + (v1 − v0) y` を足す (分割) | ある | 既定 `ENOMOTO_MIP_TREE2_FORCEQ=1` (連続列、行長 1000 まで)、既定 `ENOMOTO_MIP_FORCEQ_INT=1` (整数列にも、3 列以上、境界整数) | 等式行で 0-1 列 y の 0/1 で行が強制されるもの。足した等式は 2 項等式の消去・集約が代入 | mod.rs:8551-8569、7944-7951、8022-8030 |
| 変数上下限の構造の事前計算 | ある | 既定 `ENOMOTO_MIP_PRE_VB=1` (前処理の結果は変えない) | カット・ヒューリスティクス用 | mod.rs:5847-5852 |

## 7. 双対の議論

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 錠の数による双対の固定 (dual fixing) | ある | 既定 (核の前処理の毎回り) | 費用の向きを妨げる行がない列 | presolve.rs:821-838、presolve/dualfix.rs |
| 不等式行の等式化 (DUALEQ) | ある | 既定 `ENOMOTO_MIP_DUALEQ=1` (前処理の最後 late)。`=early` は試作 | 列を良い向きに動かして破れうる行がちょうど 1 本。整数列は行の他が整数で係数・右辺が整数倍のとき。2 項の行が 1 本以上でかけ直し (`ENOMOTO_T_MIP_DUALEQ_NEED2`)、行か自由な列が減ったときだけ採る。根の最初の求解だけ (再スタート・サブ MIP なし) | mod.rs:7804-7814、3908-3980、8531-8539、17396-17398 |
| 核の前処理の中の双対の等式化 (整数列も) | ある | 試作 `ENOMOTO_MIP_DUAL_TIGHT_INEQ` | | presolve.rs:1259-1286 |
| 双対で陰に自由な不等式を等式に (HiGHS の集約の規則) | ある | 試作 `ENOMOTO_AGG_DUALFREE_INEQ` | | presolve.rs:1234-1256 |
| 双対実行可能性の伝播 (含意等式・被約費用の符号) | ある (LP だけ) | LP では既定、**MIP では使わない** (`int_mask().is_none()`) | | presolve.rs:917-920 |
| 連続列の双対の箱による固定 (MIP) | ある | 試作 `ENOMOTO_MIP_DUALPROP` | | presolve.rs:963-966 |
| 双対の推論による境界の締め (整数列も) | ある | 試作 `ENOMOTO_MIP_DUAL_BOUND2`。連続列だけの形は FJ の P3 のときだけ | | mod.rs:8541-8546、15472、15544、4489-4493 |
| 支配される 0-1 列の固定 (dominated binaries) | ある | 既定 `ENOMOTO_MIP_DOMCOL=1` (+ `DOMCOL_PRED`・`DOMCOL_REV`・`DOMCOL_NOPROBE2` 既定)。`DOMCOL_ALL` は試作 | 固定が自由な列の `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` (0.1) 未満なら捨てる、5% 以上でかけ直し。サブ MIP では使わない。INTSING `o` (既定 `1go`) で前処理の前にも先にかける | mod.rs:9003-9060、8417-8441、15753、15879 |
| 一般の支配列 (同じ係数の列、境界有限の一般整数・連続にも) | ある | 既定 `ENOMOTO_MIP_PREGD=pg` (`d` は試作) | `p`: 係数が全く同じ列の組で費用の安い方が支配。`g`: 両側有限の列も文字にして支配を調べる | mod.rs:15800-15815、15879-15884 |
| 核の前処理の DominatedColumns (Andersen & Andersen) | ある (未使用) | 呼ばれていない | | presolve/dominatedcol.rs:1-2 |
| 支配から含意の行 y_k ≤ y_j を足す (CP-SAT) | ある | 試作 `ENOMOTO_MIP_DOMIMPL` | | mod.rs:6185-6191、4618 |
| 強制列の除去 (MIP) | ある | 試作 `ENOMOTO_MIP_FORCING_COL` | 整数列は後処理で丸め | presolve.rs:839-852 |
| 費用 0 のスラック列の除去 | ある | 既定 (切は `ENOMOTO_PRESOLVE_NO_SLACK_COL`) | 有界の連続列 1 行 | presolve.rs:863-875 |
| 費用 0 の連続列の Fourier-Motzkin 消去 | ある | 試作 `ENOMOTO_MIP_FMELIM` | | presolve.rs:886-902 |

## 8. 暗黙の整数

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 主側 (等式行で他が整数・比が整数) | ある | 既定 (カットの整数の印 `cut_int`、切は `ENOMOTO_MIP_NO_IMPLINT`) | 等式 1 本ごと、変化がなくなるまで繰り返す | problem.rs:285-310、solver.rs:9042-9062 |
| 双対側 (1 本の不等式行だけの費用のある列) | ある | 既定 (切は `ENOMOTO_MIP_NO_DUAL_IMPLINT`) | | problem.rs:288-305 |
| 双対側の複数行への拡張 | ある | 既定 `ENOMOTO_MIP_DUAL_IMPLINT_MULTI=1h` (2026-12-14、`h` は HiGHS と同じ範囲) | assign1-5-8 の根の閉じ方 0.092 → 0.337 | problem.rs:323-347、764-776 |
| HiGHS の双対側の規則 (目的の刻み用) | ある | 試作 `ENOMOTO_MIP_HO2_IMPLINT` / `ENOMOTO_MIP_OBJINT` の `h` | 目的の刻み・刈り込み用 | problem.rs:370-377、solver.rs:8930-8937 |
| TU の部分による暗黙の整数 (SCIP 10 presol_implint) | ある | 試作 `ENOMOTO_MIP_IMPLINT_TU2` (旧 `IMPLINT_TU` は削除) | ネットワーク行列・その転置の 2 色塗り | implint_tu.rs:1-67、486-488 |
| 倍率つきの暗黙の整数 (HiGHS `rowPresolve`、x = d z) | 判定はある、使う道はない | 診断 `ENOMOTO_MIP_IMPLINT_SCALE_LOG` だけ (ヘッダの `ENOMOTO_MIP_IMPLINT_SCALE` を読む所は無い) | 列を置き換えない | implint_scale.rs:1-75、solver.rs:9058-9060 |
| 暗黙の整数を前処理で整数列に変える (分枝・集約で整数扱い) | ない (推) | — | 暗黙の整数の印はカットと目的の刻みでだけ使う (solver.rs の使い道を見た範囲) | solver.rs:8930-8977、9042 |

## 9. 行の集約 (aggregator 系)

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 2 項等式の消去 (doubleton) | ある | 既定 | 係数の大きい方を消す。整数列は連続列の側を消し、両方整数なら比・右辺が整数のときだけ (切は `ENOMOTO_PRESOLVE_NO_INT_DOUBLETON`) | presolve/doubleton.rs:1-12、195-201、presolve.rs:1084-1110 |
| 列シングルトンの代入 / 整数列シングルトン | ある | 既定 (`ENOMOTO_MIP_INTSING=1go`) | ピボット比 1e-2 | presolve/colsingleton.rs:120-135、presolve.rs:1113 |
| Aggregator (陰に自由な列の代入、HiGHS `aggregator`) | ある | 既定 v2 (`ENOMOTO_DISABLE_AGGREGATOR` で切、`XROW`・`ROWLOCAL` は別版) | 連続列。ピボット比 `SUBSTITUTION_PIVOT_RATIO = 1e-2` (行の最大との比、既定 `ENOMOTO_AGG_PIVOT_COL=1` で列の最大との比でも可)、fill-in 上限 `MAX_FILLIN = 10` | presolve.rs:1309-1346、aggregator.rs:710-712、1040-1075、params.rs:831-842 |
| 整数列の集約 | ある | 既定 `ENOMOTO_MIP_TREE2_INTAGG=d` (`g` は一般整数、試作) | `d`: 一般整数で、ピボット行の残りが全部 0-1、消す列の出る行が 2 本まで、代入が整数を保つとき (容量 `z = Σ c y` の形) | aggregator.rs:675-695、1046-1061 |
| 長さ 2 の行・列でピボット比を見ずに代入 (HiGHS 同様、AGG_SIZE2) | ある | 試作 `ENOMOTO_AGG_SIZE2=1` | ピボット行か列の長さが 2 のとき (turia 向け) | aggregator.rs:702-708、1062-1066 |
| 平行な列の併合 | ある | 既定 (`ENOMOTO_DISABLE_PARALLELCOLS`) | | presolve.rs:1348-1375 |
| 平行な行の併合 (範囲制約 1 本に、等式ができたらかけ直し) | ある | 既定 (`ENOMOTO_MIP_NO_ROW_MERGE`、`ENOMOTO_MIP_NO_MERGE_REPRESOLVE`) | | mod.rs:8687、8767-8786、16531 |
| 疎化 (等式の倍を引く) | ある | 既定 `ENOMOTO_MIP_PROPROW=s` (非零が減る組み合わせは行を書き換え、連続列だけ減るものは伝播専用の行)。`ENOMOTO_MIP_SPARSIFY` (`=highs`) は試作 | P の道の入口 | proprow.rs:1-36、mod.rs:12678-12682、8697-8712、16219、16330 |
| 伝播向けの経路集約 | ある | 試作 `ENOMOTO_MIP_PROPAGG` (根の後、伝播専用の行) | | propagg.rs:1-23 |
| lasso による集約 | ある | 試作 `ENOMOTO_MIP_LASSOAGG` (カットの経路集約の置き換え) | | lassoagg.rs:1-24 |

## 10. 対称性の前処理での固定

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 静的なオービトープの固定 (SCIP orbitope_pp) + その後のかけ直し | ある | 既定 `ENOMOTO_MIP_ORBPP=cond`、`ENOMOTO_MIP_ORBPP_REPROBE=1` | 0-1・パッキング/分割の行が過半かつ 3 行以上・列 10 以上で静的。10 未満は写しで固定が増えるときだけ (`cond`)。graph20-20-1rand の根 -37 → -11 | mod.rs:6983-7060、9150 |
| 色の入れ替えの対称性を前処理の一番前で固定 | ある | 既定 `ENOMOTO_MIP_CLRSYM` (`env_str!` だが未設定で入) | 分割の行 (長さ 3 以上) から色の組を作る | clrsym.rs:1-27、mod.rs:3754 |
| 対称な双子の整数列の併合 | ある | 既定 `ENOMOTO_MIP_SYM_TWINS=1` | | mod.rs:6057-6059、6071、6736 |
| lex-leader の行 / orbital fixing | ある | 既定は木の orbital fixing (`ENOMOTO_MIP_NO_SYM_OF` で lex-leader の行を足す形) | | mod.rs:5656-5690 |
| 「高々 1 つ」の行に入る軌道を代表 1 列以外 0 に固定 | ある | 試作 `ENOMOTO_MIP_SYMAMO` | | mod.rs:6739-6741、6307 |
| Schreier-Sims の表のカットの行 | ある | 試作 `ENOMOTO_MIP_SYM_SST` | | mod.rs:6857 |
| 畳み込み (色の細分化で畳んで解く) | ある | 既定 `ENOMOTO_MIP_FOLD=rinq`。`ROWFOLD` は試作 (上界用) | 前処理の外で解き方を変える | fold.rs:30、mod.rs:1197、rowfold.rs |

## 11. 拡張定式化・再定式化

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 流れの分割・品種への分解 (multi-commodity の非集約など) | **ない** (推: src に該当の語・処理が見つからない) | — | MCF の構造の検出はカット (cut-set 集約) と構造の記録だけ | mcf.rs:1-20 |
| 単一機械スケジューリングの位置の行 | ある | 既定 `ENOMOTO_MIP_SMS` の `p` (`env_str!` で未設定は `p`)。`q`・`t` (カット) は試作 | big-M の順序の行の対から機械を検出。再スタート後・サブ MIP では足さない | sms.rs:1-30、mod.rs:4533-4547 |
| 格子の簡約基底での書き直し (AHL 2000) | ある | 試作 `ENOMOTO_MIP_HNFPRE_LAT` | 整数列 2〜120 本、境界有限、係数の最大 2 以上の整数等式 | hnflat.rs:1-19、mod.rs:3206 |
| 合同式の出た一般整数列の置き換え x = r + g y | ある | 試作 `ENOMOTO_MIP_HNFSUBST` | 法 1000 まで | hnfsubst.rs:1-14、mod.rs:3993 |
| 共通部分のくくり出し (CP-SAT の LinearOverlap) | ある | 試作 `ENOMOTO_MIP_FACTOR` | | factor.rs:1-24、mod.rs:4524、4607 |
| 強制行の 2 項等式・VUB の分割・大 M の分解 | ある | 6 節・1 節参照 | | |
| 0-1 列の支配の含意の行 | ある | 試作 `ENOMOTO_MIP_DOMIMPL` | | mod.rs:6185 |

## 12. そのほか LP を締める前処理

| 手法 | 有無 | 既定/試作 (環境変数) | 範囲・条件 | ファイル:行 |
|---|---|---|---|---|
| 整数等式の Hermite 標準形 (合同式・固定・実行不能の検出) | ある | 既定 `ENOMOTO_MIP_HNFPRE=full` (`bounds` は前の既定) | 固定されていない列が全部整数で係数が有理数の等式。根の境界を合同式に合わせて詰め、分枝・伝播の丸めにも使う | hnf.rs:1-41、mod.rs:3982-3990、8127 |
| 目的値の格子 (HNF に目的の行を足す) | ある | 既定 `ENOMOTO_MIP_OBJINT=hfcldr` の `l` | 刈り込み・下界の丸め | hnf.rs:13-16、495 |
| 同値な文字の置き換え (LCG の中の SAT の等価文字) | ある | 試作 `ENOMOTO_MIP_EQLIT` | 探索役の中だけ (問題の行は変えない) | eqlit.rs:1-48 |
| 学んだ節の包摂・短縮・vivification | ある | 試作 `ENOMOTO_MIP_CLSIMP` | LCG の節 | clause_simp.rs:1-46 |
| 不等式の側の支配 (ほかの行と境界から出る側を外す) | ある | 既定 `ENOMOTO_MIP_ROWDOM=1` | 等式・MCF の網の行は守る。サブ MIP なし | mod.rs:4600-4604、5707-5720 |
| 従属な等式の除去 | ある | 既定 `ENOMOTO_MIP_DEPDROP=s` | LP を締めるのではなく行を減らす | solver.rs:8708-8716 |
| 冗長な行の除去 | ある | 既定 `ENOMOTO_MIP_ROWCLEAN=1` | 境界だけで両辺が満たされる行 | mod.rs:7390-7399、4520 |
| 前処理の後の伝播・畳み出し・係数の締めのかけ直し | ある | 試作 `ENOMOTO_MIP_FINCLEAN` | 対称性の行を足した後 | mod.rs:4656-4670、9302 |
| 等式行の伝播・反転した不等式の組の等式化 | ある | 既定 (核の前処理) | | presolve.rs:764-819 |
| 根の終わりの大域伝播で固定を増やす | ある | 試作 `ENOMOTO_MIP_FIXMORE` (根) | | fixmore.rs:1-33 |
| 連結成分に分けて解く | ある | 既定 `ENOMOTO_MIP_COMPSPLIT=1f` | LP は締めない | compsplit.rs:35、mod.rs:4619 |
| 幅が許容誤差以下の列の固定 | ある | 既定 | | mod.rs:8530、8632、15060 |

## まとめ (一覧)

### ない手法 (確 = 読んで無いと確かめた、推 = 見つからなかった)
- 0-1 でない列のプロービングの代入 y = a + (b−a)x (確: 診断だけ、mod.rs:13900、analysis/prbsubst_20261117)。
- 両側の行 (等式・範囲) の係数の強化 (確: mod.rs:15199-15206 で片側だけ)。
- 前処理でのナップサックの被覆の持ち上げ・行の書き換え (推: 持ち上げた被覆はカットの側だけ)。
- 流れの分割など、品種・弧への非集約の拡張定式化 (推)。
- 暗黙の整数を整数列に変える (分枝・前処理で整数として扱う) 処理 (推: 印はカットと目的の刻みだけ)。倍率つきの暗黙の整数は判定だけで使う道なし (確)。
- MIP での双対実行可能性の伝播 (確: LP だけ、presolve.rs:919)。核の前処理の DominatedColumns は未使用 (確)。

### 試作のままの手法 (LP を締める向きのもの、環境変数)
- 係数: `ENOMOTO_MIP_COEF_TIGHTEN_GENERAL` (一般整数)、`ENOMOTO_MIP_IMPLAGG`、`ENOMOTO_MIP_CLQACT`、`ENOMOTO_MIP_PROBE_STRENGTHEN`、`ENOMOTO_MIP_TIGHTEN_VUBS`、`ENOMOTO_MIP_BIGM_SPLIT`、`ENOMOTO_MIP_BIGMCYC`。
- プロービング: `ENOMOTO_MIP_LIFTSPP` (liftingForProbing に当たる持ち上げ)、`ENOMOTO_MIP_PRBDUAL`、`ENOMOTO_MIP_LAZYPROBE`、`ENOMOTO_MIP_PRBCLQ`、`ENOMOTO_MIP_REGPROBE`、`ENOMOTO_MIP_SCCEQ`、`ENOMOTO_MIP_PROBE_EQUIV_ALL`、`ENOMOTO_MIP_PROBE_CLIQUE`、PRBENUM の `k`・`a`・`o`・`c`。
- クリーク: `ENOMOTO_MIP_CLQEXT_KNAP`、`ENOMOTO_MIP_CLIQUE_EXTEND_FIX`、`ENOMOTO_MIP_CLIQUE_EXTEND_ROWS_FIRST`、`ENOMOTO_MIP_CLQROW`、`ENOMOTO_MIP_CUTCLQ`、`ENOMOTO_MIP_GUBCOVER`。
- 変数上限: `ENOMOTO_MIP_IBAGG` (根のカット)。
- 双対: `ENOMOTO_MIP_DUALEQ=early`、`ENOMOTO_MIP_DUAL_TIGHT_INEQ`、`ENOMOTO_AGG_DUALFREE_INEQ`、`ENOMOTO_MIP_DUALPROP`、`ENOMOTO_MIP_DUAL_BOUND2`、`ENOMOTO_MIP_DOMIMPL`、`ENOMOTO_MIP_FORCING_COL`、`ENOMOTO_MIP_FMELIM`、`ENOMOTO_MIP_DOMCOL_ALL`、PREGD の `d`。
- 暗黙の整数: `ENOMOTO_MIP_IMPLINT_TU2`、`ENOMOTO_MIP_HO2_IMPLINT`。
- 集約: `ENOMOTO_AGG_SIZE2`、`ENOMOTO_MIP_TREE2_INTAGG=g`、`ENOMOTO_MIP_SPARSIFY`、`ENOMOTO_MIP_PROPAGG`、`ENOMOTO_MIP_LASSOAGG`。
- 対称性: `ENOMOTO_MIP_SYMAMO`、`ENOMOTO_MIP_SYM_SST`、`ENOMOTO_MIP_ROWFOLD`。
- 再定式化: `ENOMOTO_MIP_HNFPRE_LAT`、`ENOMOTO_MIP_HNFSUBST`、`ENOMOTO_MIP_FACTOR`。
- そのほか: `ENOMOTO_MIP_EQLIT`、`ENOMOTO_MIP_CLSIMP`、`ENOMOTO_MIP_FINCLEAN`、`ENOMOTO_MIP_FIXMORE`。

### 注意
- `IMPLAGG`・`PROBE_STRENGTHEN`・`PRBDUAL`・`PROBE_CLIQUE`・`SCCEQ` の `p`・`EQUIV2`・旧道の `ENUM_ADAPT` は旧 `probe()` の中にあり、既定 (`PRELCG` の `P`) では通らない (確: mod.rs:12676-12745 で return)。試すときは `ENOMOTO_MIP_PRELCG=0` などとの組み合わせが要る (推)。
- 既定の探り `PRBSIMPLE=fcn` は連続列への含意・両側共通の連続列の境界を出さないので、implied bound カットの元が減る (確: lcg.rs:1604-1615。既知の悪化 neos-911970)。
