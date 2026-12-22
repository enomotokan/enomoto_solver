# 1T の判断を壁時計でなく手間で数える試作 `ENOMOTO_MIP_DET1T` の `F`・`G` (2026-12-22、HJZ2、HEAD5 の依頼)

経緯は analysis/v031cmp_20261221/neos6_sp98ir.md の 4〜6 節。sp98ir 1T は、同じ種・同じ版でも、ログの有無や台の負荷で道筋が分かれた
(9171 / 19946 ノード)。最初に分かれた所は、根のカットのループの止め方 CUTFLAT `f` の壁時計の秒だった。

## 1. 試作 (どちらも既定は切。`ENOMOTO_MIP_DET1T=onilkWPF`・`=onilkWPFG` で入れる。1 スレッドのときだけ効く)

- `F` (`det1t_cutflat`、5445e41e1): CUTFLAT の速さの秒 (ラウンドの秒・ループの秒・根の LP の秒) を、このスレッドの手間の秒
  (`ticks::total()` × 1e-9、根の LP は `root_lp_ticks`) で数える。区間の時計の部品 `LapClock` (solver.rs) を共有用に足した。
- `G` (`det1t_guard`): 木の中の再スタートのガード KR (`tree_restart_guard_ok`、既定の TREEEFF `r` の `KR`) の木の秒を
  (今の手間 − 木に入った時点の手間 `tr_tk0`) × 1e-9、根のやり直しの見込みを (`tr_tk0` − この求解の始めの手間 `ticks0`) × 1e-9 で数える。
  `l` の残りの秒は `det1t_left`。判定の式は変えていない。`TRSTAT` の行の `root` も同じ手間の秒を出す。
  neos6_sp98ir.md の 5 節の一覧の 1 位 (GU3W に知らせ済み)。
- 換算の決め打ちの値は足していない (どの比べも同じ単位の秒どうし)。

## 2. 確かめ

- sp98ir 1T・種 1・600 秒 (analysis/v031cmp_20261221/ns/detF/): `F` で 4 本 (ログ・負荷の有無)、`F`+`G` で 3 本 (ログなし、ログあり、
  ログあり+負荷) が、全部 8589 ノードでそろった。`G` の木の秒・残りの見込みは負荷の有無で同じ値 (26.99 秒・324.65 秒) だった。
- check_default (`check_default_FG.out`、`DET1T=onilkWPFG`): 6 問とも基準と一致。
- fuzz 1T (`fuzz_FG_t1.out`、analysis/orbgrp_20261209/fuzz_default_og.sh 1 に `DET1T=onilkWPFG`): 15 本すべて bad 0。
  REFBAD は既知の HiGHS の誤りの 1 件。

## 3. P58 1T (`run_p58.py`、これから)

- 腕: def・F・FG と、FG が解けた問題だけ FG_log (FG にログを付けたもの。ログの有無でノード数がそろうかを見る)。600 秒。
- 種 1 は HJZ2 の台。種 2 は、HwBw と FMc3 が半分ずつ回す (HEAD5 の手配)。同じ (問題, 種) の腕は同じ台で続けて回す。

## 4. P58 1T の結果 (版 7f8f5317d、600 秒、sgm は (秒+10) の幾何平均 − 10、時間切れは 600 秒)

| 種 | 台 | def sgm・解けた数 | F sgm・解けた数 | FG sgm・解けた数 | F/def | FG/def |
|---|---|---|---|---|---|---|
| 1 | HJZ2 | 31.98・50 | 31.74・49 | 31.94・49 | 0.994 | 0.999 |
| 2 | HwBw (0:18)・FMc3 (18:58) | 34.75・48 | 35.13・48 | 34.66・48 | 1.009 | 0.998 |

- crash・誤りは 0。比は (秒+10) の比の幾何平均。どちらの種も ±1% の中で、速さの差は見えない。
- 種 1 の解けた数の差は neos-1456979 の 1 問だけ (def が 515.5 秒で解き、F・FG は 600 秒の時間切れ)。
- def とノード数が違ったのは、def が解けた問題のうち 種 1 で 1 問 (neos-1456979)、種 2 で F 1 問 (eil33-2)・FG 2 問 (eil33-2・swath1)。
  ほかの問題は F・FG とも def と同じノード数で、`F`・`G` の判定が既定と違う道を選ぶことはまれ。
- ログの有無 (FG と FG_log) のノード数: 種 1 は 49 / 49 問、種 2 は 47 / 48 問で一致。違ったのは 30n20b8 種 2 の 1 問 (6505 / 8023)。

## 5. 30n20b8 種 2 の食い違い (`rep30n20b8_s2.tar.gz`、HJZ2 の台で FG を 3 本)

- ログなし 8023、ログあり 1 本目 6505、2 本目 8023。ログの有無でなく、FG でも走りごとに揺れる所が残っている。
- 2 本のログで最初に分かれるのは、根のヒューリスティクスの RENS のサブ MIP (NodeLimit 250 ノード) の手間の内訳の prop で、
  lp・sep・pre・LP 反復は同じなのに prop だけが 15696690 / 15696712 と違う。その後のサブ MIP でも prop の手間だけが少しずつ違う。
- その差が木の中の LCGBANK の取り分 (既に手間で数えている) に入り、LCG が解 402 を見つける点が 167 / 166 番目のノードにずれ、
  そこから木が分かれた。
- つまり次の手がかりは壁時計の判定でなく、サブ MIP の中の伝播の手間の数え方そのものが走りごとに変わる所 (サブ MIP の中の時計の
  打ち切りか、順序の決まらない集まりの回し方など)。DET1T の `k` などは「サブ MIP の外」だけを手間にしているので、サブ MIP の中が候補。

## 6. サブ MIP の中の prop の手間の揺れの原因と試作 `ENOMOTO_MIP_DETORDER` の `e` (HEAD5 の依頼)

- 診断 `ENOMOTO_MIP_PROPTRACE` (ticks.rs、既定は切): 伝播の手間を足すたびに「呼び出し元の場所 足した量 足した後の合計」をファイルに書く。
  `ENOMOTO_MIP_PROPTRACE_AT` = 行番号で、その回の呼び出しの道筋 (backtrace) を標準エラーに出す
  (`CARGO_PROFILE_RELEASE_DEBUG=line-tables-only` で作ると行番号が出る)。40 秒で 1 本 1.5 GB ほどになる。
- 30n20b8 1T 種 2・FG・40 秒 (この時点の枝の先、版 7f8f5317d の後に他の人の変更を取り込んだもの) で 2 本を突き合わせると、
  2 組とも 2362 万回目あたりで、`domain.rs` の活動量の更新 (`update_activity_mark`) の列の順だけが入れ替わっていた (その区切りの合計は同じ)。
  道筋はサブ MIP (根の RENS) の前処理のプロービング → `lcg_probe` → `probe_sweep` → 行の列挙 `enumerate_rows` (PRBENUM) の締め (`tighten_upper`)。
- 原因: 行の列挙は、どの解でも締まる境界を `HashMap<(列, 上か), 値>` に集め、それを回して締める。Rust の HashMap は鍵のハッシュの種が
  プロセスごとに変わるので、締めの順が走りごとに変わる。締めの順で伝播の待ち行列の順が変わり、手間 (と、伝播の手間の上限で途中で
  止まるときは結果) が変わる。壁時計の判定でも、別スレッドの手間の混入でもない。
- 試作 `e` (`ENOMOTO_MIP_DETORDER=e`、既定は切、mod.rs の `detorder`): 締めを (列, 上か) の順に並べてから当てる。換算の値はない。
- 確かめ:
  - 40 秒の記録 2 本: `e` なしは 2 組とも同じ所で分かれた。`e` ありは 2 組とも最後まで同じ (4249 万行、ノード数 137 / 137)。
  - 600 秒 3 本 (うち 1 本はログあり): `e` ありは 1811・1811・1811。ただし今の版では `e` なしも 1811・1811・1811 で、最後まで回したときの
    ノード数の差としては出なかった (取り込んだ変更で道筋が変わり、この種ではたまたま差が木に届かなかった)。
  - check_default (`check_default_E.out`、`ENOMOTO_MIP_DETORDER=e`): 6 問とも基準と一致。
- 手間の数えだけでなく、締めの順で伝播の結果も変わりうる (伝播は行の長さの合計の上限で打ち切るため)。影響は手間を使う判断
  (LCGBANK など) にとどまらない。
- HashMap・HashSet は src の 74 ファイル・474 か所で使われている。全部を目で確かめるのでなく、走りごとに揺れる問題が見つかるたびに、
  この記録の突き合わせで最初の違いを探すのがよい。

## 7. `ENOMOTO_MIP_DETORDER` の `e` を既定にした (親 HEAD5 の判断)

- 並べる順が変わるだけで、前も走りごとにどれかの順を引いていたので、速さの偏りはない (P58 の計測は要らないとの判断)。
  `ENOMOTO_MIP_DETORDER=0` (または `off`) で前の形 (HashMap の順) に戻せる。
- check_default (`check_default_Edef.out`、既定そのもの): 6 問とも基準と一致。
- fuzz (`fuzz_E_t1.out`・`fuzz_E_t4.out`、analysis/orbgrp_20261209/fuzz_default_og.sh の既定そのもの): 1T・4T とも 13 本すべて bad 0。

## 8. HashMap・HashSet の種を固定した型への一括の差し替え (親 HEAD5 の依頼。入れる方向、時機は HEAD5 が知らせる。まだ src には入れていない)

- 部品 (`fixhash/`):
  - `fixhash.rs`: `src/fixhash.rs` に置く。`crate::fixhash::HashMap<K, V>`・`HashSet<T>` は、種を固定した SipHash (`DefaultHasher::new()`、std の
    `RandomState` と同じハッシュ関数) の `DetState` を BuildHasher に持つ std の型の別名。`ENOMOTO_MIP_FIXHASH=0` (または `off`) で種を
    プロセスごとの乱数に戻せる (比べ用)。既存の `ENOMOTO_MIP_DETHASH` (既定で入、一部の走査を鍵の順に並べる) とは別。
  - `apply_fixhash.py`: リポジトリの根で実行すると、`src/fixhash.rs` と `tests/no_std_hash.rs` を置き、`src/lib.rs` に `pub mod fixhash;` を足し、
    src の std の型を差し替える (完全名 565・use 行・`::new()` 282 → `::default()`・`with_capacity` 12 → `with_capacity_and_hasher`・
    `HashSet::from` 2 → `from_iter`)。自前のハッシュ (IdentityU64Hasher) の 5 か所と、BuildHasher を型の引数で受ける `hm_entries` は std の型のまま。
    何度かけても同じ。e300a8c6f の先では 81 ファイル・530 行の増減で、そのまま build が通った (残りのエラーは 0)。
  - `no_std_hash.rs`: `tests/` に置く cargo test。src に std の HashMap・HashSet が戻ったら落ちる。
- 確かめ (worktree で、db7404fe3 の先にかけたもの):
  - check_default (固定の種): 6 問ともノード数が基準と一致。
  - 30n20b8・mas76・swath1、1T・種 2・600 秒、固定の種と `FIXHASH=0` を 3 本ずつ:
    - 既定 (F・G なし): ノード数は 6 本ともそろった (1811 / 72699 / 2302)。ログの違いは、壁時計の CUTFLAT `f` の stall / progress と、
      時刻で出す進み具合の行だけ。
    - FG: ノード数は 6 本ともそろった (1811 / 72699 / 3077)。進み具合の行を除いたログは 6 本とも同じで、サブ MIP の手間の内訳
      (lp・prop・sep) の並びも同じ。
    - つまり `e` を既定にした後のこの 3 問では、ハッシュの順の揺れは固定でも乱数でも表に出ない。固定にする利点は、まだ残っているかも
      しれない揺れを元からまとめて消すこと。
  - 時間 (1T、固定 / 乱数、3 本ずつ): 30n20b8 (FG) 107〜122 / 113〜119 秒、mas76 22〜26 / 22〜27 秒、swath1 37〜39 / 38〜39 秒で重なる。
    足したのは表を作るたびの OnceLock の読み 1 回だけ。
- 入れるときは、その時点の先端に `apply_fixhash.py` をかけ、build の残りのエラーを直し、check_default・fuzz 1T/4T・cargo test を通して push する。

## 9. PRBEXT の回帰 (ns1760995 1T で前処理が時間の上限を越える。GZRx が発見、HEAD5 の依頼)

### 9.1 直し 1: 列の探りで前処理の期限を列ごとに見る (不具合の直し、既定)

- 症状 (この台で再現、1T・種 1・600 秒、`prbext/ns1760995_s1_base.log.gz`): 653.6 秒で返り、根の LP を作れない。
  PRELCG `P` の 1 回目の pass 1 が 473 秒 (17822 列のうち 1600 列、固定 842・組 1900 万本・同値 571)、前処理の 2 回目の pass 1 が 150 秒。
- 原因: 列の探り (`lcg.rs` の `probe_sweep`) は、前処理の止めの合図 (`presolve_stop`、期限はこの求解の時間の上限) を見ていない。
  呼び手 (`prelcg.rs` の `lcg_probe`) は 256 列の塊ごとにしか見ない。この問題は 1 列 0.3 秒ほどなので、塊 1 つで約 90 秒越えていた。
- 直し: `probe_sweep` の列の回りで、列ごとに `presolve_stop()` を見て抜ける (手間の予算で抜けるのと同じ所)。
- 確かめ (`prbext/ns1760995_s1_fix1.log.gz`): 601.4 秒で返る。2 回目の pass 1 は期限で止まり、深さ 2 の前処理は始めない。
  根の LP を作れないのは同じ (直し 2 で扱う)。check_default (`prbext/check_default_fix1.out`): 6 問とも一致。
