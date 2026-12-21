# subroot: 根の sub-MIP の根の処理を本体と同じ強さにする試作 `ENOMOTO_MIP_SUBROOT` (2026-12-21、利用者の依頼・HEAD5 経由)

依頼: 根の sub-MIP (RENS・RINS など) の部分問題で、根の処理 (前処理・根のカットのループ・根の LP) だけを本体の既定と同じ設定で回す。
木のノード上限・時間の上限・木の中の設定・発見法の手間は今の sub-MIP のまま。腕は 2 つ (どちらも既定は切、新しいスイッチ)。
- `r`: 根だけ強く。
- `rl`: r に加えて、強い前処理の前に本体と同じように軽く LCG を回す (前処理の最初の LCG の回と同じ程度)。部分問題の実行不能
  (打ち切り値より良い解がない) が早く分かれば sub-MIP を打ち切り、固定が増えれば前処理が軽くなる、をねらう。

前の調べ: analysis/subrootcmp_20261221 (H7if、HiGHS の solveSubMip との比べ)、analysis/slow_coll_20261219/hsfast.md 11・12 節 (SUBOUTER)。

## 1. 今の sub-MIP が本体より軽くしている所 (`inventory.md`)

コードを読んで洗い出した (作業木 6a205bb88、ビルド・実行なし)。`ENOMOTO_MIP_SUBMIP_HIGHS` の既定 `-s` (`p`・`c` などが入る) で既に本体と
同じなのは、前処理の `presolve_mip` の引数 `submip` だけを見る段、根のカットのラウンド 25・停滞 10、`cut_agg` などに限られる。

| 区分 | 行 | うち既に同じ | 軽くしている主なもの |
|---|---|---|---|
| (A) 前処理 | 30 | 3 | プロービングの後のかけ直し (`PROBE_REPRESOLVE`、`PRESOLVE_IN_SUBMIP` で止まる)、前処理の後段 (DUALEQ・HNFPRE・ROWCLEAN・SMS・DEPDROP・構造の作り置き・ROWDOM)、早めのプロービング、対称性、PRECHAIN・PRELCG・前処理の早めの FJ |
| (B) 根のカット | 20 | 4 | クリークのカットが 0 本 (`clique_sig_init` を呼ばない)、時間を求解の始めから数え最低ラウンド 0 (本体はループの始めから・最低 8)、カットの選び方の比べ、MPSEP・面の頂点の分離・1 ラウンドの上限を広げる・CUT_STRONG_AUTO・カットのクリーク拡張・SEPA_MCF・固定費用ネットワークの判定・カットの LP の上限 |
| (C) 根の LP | 12 | 2 | 同時実行 (1 スレッドの二段解法だけ)、尺度の調整 (ROOTLP_SCALE)、SAFEBD、早めの被約費用の固定、根の目的の probing、ROOTLPP |

外側の状態に触る所 (同じスレッドの thread_local・共有の static・本体だけの補助スレッド) は `inventory.md` に印を付けた。

## 2. 試作の形 (`src/mip/`、既定は切)

- 印: `MipParams::sub_root`。外側の根 (外側の求解の根、ノード 1 以下、入れ子の深さ 0) から出す sub-MIP に立てる (`heuristics.rs`、別スレッドで解く並列の sub-MIP も)。
  `ENOMOTO_MIP_DEBUG_AS_SUBMIP` で単独に解くときも立てる (書き出した部分問題で確かめる用)。
- `MipParams::light_root()` (= `submip && !sub_root`) と `Solver::root_light()` (= `submip` で、印があって根にいるのでない) を見る所だけを、本体と同じにした:
  - (A) 前処理: DUALEQ・HNFPRE・ROWCLEAN・DEPDROP・構造の作り置き・ROWDOM、`lp_probe_secs` (早めのプロービングとかけ直し。LP による固定そのものは本体も
    既定の ROOTLPP `x` で前処理の中では飛ばす)、プロービングの後のかけ直しとその締め付けの周 (`pre_light()`)・PREMARG `r`・DLSTRICT `s`。
  - (B) 根のカット: クリークのカット、`CUT_CAP_FROM_LOOP` と最低 8 ラウンド、MPSEP、面の頂点の分離 `int2`、1 ラウンドの上限を広げる、
    CUT_STRONG_AUTO、カットのクリーク拡張、SEPA_MCF、固定費用ネットワークの判定、カットの LP の上限 (`cs_outer`・`CUT_LP_CAP_ROBUST`)。
    どれも根 (ノード 1 以下) だけで、木のノードの分離はサブ MIP の形のまま。
  - (C) 根の LP: ROOTLP_SCALE (種類 0 でも)、SAFEBD、早めの被約費用の固定、根の目的の probing。
- 入れないもの (外側と混ざる・スレッドを増やす): PRECHAIN・PRELCG・前処理の早めの FJ・VBCLQ `e`・対称性の検出・カットの選び方の比べ (static の値)・
  裏のカット・ROOTLPP の手伝い・根の LP の同時実行。
- 外側と共有のスレッドごとの欄 (`PRR_APPLIED`・`PRR_LOOP_OWNER`・`PRR_OFF`・`ROOT_LP_FAILED`・`PREMARG_DOM`・`PROBREP_LAST`・クリークのカットの
  初めの点数) は、`sub_root` の求解の間だけ退避して戻す (`mod.rs` の `SubRootTls`)。
- `l` (`mod.rs` の `subroot_lcg_pre`): 前処理の前に部分問題の上で LCG の探索役を 1 回回す。予算は、外側の前処理の最初の LCG の回の予算
  (`prelcg::FIRST_ROUND` に記録) を非零の数の比で縮めたもの (新しい閾値は置かない)。打ち切り値の下で閉じれば (汚れなし・確かめられない葉なし)
  sub-MIP を実行不能で打ち切る。学んだ長さ 1 の節は整数列の境界にする。葉の LP は解かない (連続列の残る葉は確かめられない扱い)。

## 3. 確かめ (予定)

1. 書き出した部分問題 (`sub.py`): subrootcmp と同じ固定の根の sub-MIP を、根の sub-MIP の形で def・r・rl に解き、最適値に届く本数を比べる。
2. 1T・600 秒・種 1 で既定と並べる (`cmp.py`): gapsplit で HiGHS が根の sub-MIP で最適値を見つけた 27 問 (`gap`) と、前の SUBOUTER で遅かった 5 問 (`slow`)。
3. fuzz 一式 1T・4T (`fuzz/fuzz_subroot.sh`)、check_default。
4. 損が小さく得があれば P58 (`cmp.py p58`)。

## 4. 結果

### 4.1 書き出した部分問題 (`sub.py`、`res_sub_FVQq.jsonl`、版 fa381eb44)

subrootcmp で HiGHS の solveSubMip の設定なら同じ固定のままで最適値に届いた 6 問 (qnet1・h80x6320d・neos-1171448・mushroom-best・neos-933966・
neos-4413714-turia) の根の sub-MIP。呼んだ時点で当方がまだ最適値を持っていなかった 36 本を、根の sub-MIP の形 (上限・打ち切り値は記録のまま) で解いた。

- 最適値に届いた本数: def 0・r 0・rl 0 (36 本中)。HiGHS の solveSubMip の設定は 11 本 (subrootcmp の段 A)。
- 1 本ずつでは良くも悪くもなる。

| 問題 #sub | def | r (rl も同じ値) |
|---|---|---|
| qnet1 #1 | 17096.7 (ノード上限) | 16790.7 (最適、サブ問題の中で) |
| neos-1171448 #0 | −308 | −267 |
| neos-1171448 #1 | −243 | **−308** (最適 −309) |
| neos-1171448 #2 | −272 | **−307.2** |
| h80x6320d #0 | 6395.8 | 6394.4 |
| h80x6320d #2・#6 | 6387.9・6382.9 | 解なし・解なし |
| neos-933966 #0 | 323 (最適 318) | 163378 |
| neos-933966 #4 | 281143 | **397** |
| neos-4413714-turia #1・#2 | 解なし (6 秒の枠) | 91.7・89.3 (最適 45.4) |

- 腕 r・rl が打ち切り値より悪い値を返す本がある (h80x6320d #3 は既定が「打ち切り値の下で実行不能」、r は 6405.5)。正しさの問題ではない。
  サブ MIP は打ち切り値を刈り込みにだけ使い、それより悪い実行可能解も暫定解に持つ (既定の形でも同じ。呼び出し側は悪い解を受け取らない)。
  r では根の分離 (h80x6320d #3 では SEPA_MCF。`ENOMOTO_MIP_SEPA_MCF=0` で既定と同じ実行不能に戻る) で道筋が変わり、ノードの上限までに
  実行不能を示せず、持っていた悪い解を返している。
- 見立て: 根の処理を本体と同じにしても、HiGHS の solveSubMip が根で出す最適値には届かない。根の処理の強さは、届かない理由の主因ではない
  (subrootcmp の段 C の qnet1・h80x6320d も、HiGHS の中では発見法を全部切っても根で届いた。違いは根の LP・カットの後の点と、その周りの
  HiGHS の根の発見法 (RENS・RINS の入れ子・手間 0.8) にあると読める)。
