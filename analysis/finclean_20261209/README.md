# 前処理の最後の「仕上げの片付け」の一本化 (試作 `ENOMOTO_MIP_FINCLEAN`) と、大域の境界でのカットの締め直し (試作 `ENOMOTO_MIP_GCUTTIGHT`)。どちらも既定は切

## 0. 結論

- 粗い計測 (P58、1T、種 1、60 秒) では、どちらもほとんど何もしていない。見込みは小さいと見て、1T・4T・種 2 つの計測には進まなかった。
- 仕上げの片付け (F):
  - 変えた問題は 58 問中 7 問だけ。中身は、行に残っていた固定列の項を畳み出すのが 479 行、整数行の右辺の丸めが 16 行、冗長な行の削除が 1 行。
  - 伝播で新しく固定・締まる列は 0、係数の締めも 0。本体の片付けの後の段 (クリーク行の拡張・対称性の固定など) は、伝播・係数の締めに効く変化を残していない。
  - 時間はずらし幾何平均比 0.991 (両方最適の 39 問) で中立。解けた数は 41 → 39 だが、落ちた 2 問 (roll3000 49.3 秒・timtab1 56.9 秒) は上限の手前で、道筋の揺れと見る。
  - 根の下界の変化は道筋による揺れ。上がったのは 30n20b8 の +13 など、下がったのは timtab1・roll3000。
- カットの締め直し (G):
  - プールのカットを締めたのは 19 問で 1509 本 (係数 28317 個)。重複になったのは 73 本。
  - 根の終わりに LP のカットの行を差し替えた数は 0。効いていて飛ばした行が 3 で、ほかは締める余地がなかった。
  - 時間はずらし幾何平均比 1.002 (41 問) で中立。解けた数は同じ。根の下界が変わったのは supportcase26 (+11.2) だけ。
- 確かめ (版 26bc767c5 + この変更):
  - fuzz 16 本 (15 本と fuzz_symrestart 300 問) を両方入れて本当の 1T・4T で回し、誤答 0。
  - check_default は既定で全部一致。両方入れると mik-250-20-75-4 のノード数だけが違う (3615 → 4287、目的値は同じ)。
  - cargo test は通過。
- 確かめの途中で、既定の 4T の誤答 (fuzz_bigbound の rc 種 72、試作とは関係なし) を見つけて HEQ1 に回した。c8aa3a7dd で直った (oneopt が確かめに落ちた解を暫定解に残していた)。再現の台本は `rep72.py`・`rep72log.py`。

親 HEAD5 の依頼 (利用者の承認)。前処理の本体の片付け (伝播・固定列の除去・係数の締め・冗長な行の削除) より後に問題を変える段を洗い出し、
それらの後に仕上げの段を 1 つ置く試作。

## 1. 洗い出し (コードを読んだ結果)

### 1.1 前処理の本体の最後の片付け

- 核の前処理 (`presolve_mip_depth`、src/mip/mod.rs) は、核の縮約 (src/presolve の伝播・foldfixed など) の後に、次の順で片付ける。
  1. `fix_tiny_width_columns("pre1")`
  2. `tighten_coefficients`・`normalize_integer_rows` (係数の締め)
  3. `merge_parallel_rows`
- その後にプロービング・`lp_probe`・DOMCOL などが続く。成果があれば前処理を丸ごとかけ直すので、片付けもやり直される。
- ただし、次の段は境界を書くだけで、かけ直しを起こさない。
  - 最後のプロービング・列挙の固定
  - DOMCOL の少数の固定 (`REPRESOLVE_FRAC` 未満)
  - HNF の round 3
  
  これらの残りを拾うのが ROWCLEAN (`drop_redundant_rows`) で、冗長な行だけを消す。伝播・固定列の畳み出し・係数の締めはしない。
- `presolve_mip` の後の SPARSIFY_LATE・DUALEQ・HNFPRE は、締めた後に `presolve_mip` をかけ直すので、片付けは効いている。
  例外は HNF の round 3 と、HNFSUBST (既定は切) の後。

### 1.2 本体の片付けの後に問題を変える段 (`Presolved::Reduced` の後〜solver に渡すまで、mod.rs)

| 段 | 変えるもの | 既定・範囲 | その後の片付け | 対称性の行との関係 |
|---|---|---|---|---|
| `dual_bound_tightening` | 連続列の境界 (双対の議論) | `fj_p3_force` のときだけ (FJ のスレッドの前処理)。主では動かない | なし | 双対 (最適解の一部を捨てる)。検出より前 |
| `extend_clique_rows` | クリーク行に文字を足す、0-1 列の固定、重複行・支配されたクリーク行を消す | 既定。初回・再スタート後。サブ MIP では切 | 次の ROWCLEAN が冗長な行だけ消す。固定した列の項は行に残る | 推論だけ |
| ROWCLEAN `drop_redundant_rows` | 冗長な行を消す | 既定。サブ MIP では切 | (それ自体が片付け) | 推論だけ |
| `factor_step` | 列・行を足し係数を書き換える | FACTOR、既定は切 | なし | — |
| `sms::add_pos_rows` | 単一機械の位置の行 (妥当不等式) を足す | SMS `p` 既定。初回だけ | なし | 推論だけ |
| `build_prestruct` | 構造 (`pre`) を作るだけ | 既定 | — | — |
| `solver::depdrop_struct` | 従属な等式を消す | DEPDROP `s` 既定。初回・再スタート後 | なし | 推論だけ |
| `rowdom` | 支配される不等式の側を外す | ROWDOM 既定 | なし | 推論だけ (網の行は守る) |
| `dom_implication_rows` | 支配から含意の行を足す | DOMIMPL、既定は切 | なし | 支配 (検出より前) |
| `compsplit::try_solve` | 成分ごとに解き直す (この流れ全体を成分の中で通る) | COMPSPLIT 既定 | 成分の中で通る | — |
| `add_symmetry_rows` (詳しくは下) | 双子の列の併合、PPLEX・ORBPP の固定、SST・lex の行、前処理の LCG の固定を軌道で広げる (PRELCG、切) | 初回は既定。再スタート後は HO6_SYMRESTART (切) のときだけ | ORBPP の静的な固定があったときだけ `orbpp_reprobe` (伝播・プロービング・冗長な行の削除。係数の締めと固定列の畳み出しはない) | 対称性の処理そのもの |
| `prelcg::take_pending_rows` | 軌道で広げた同値の 2 列の等式の行を足す | PRELCG、既定は切 | なし (2 項の等式のまま残る) | 軌道で閉じた行 |
| `hnf_register_final` | 合同式の表を登録するだけ | HNFPRE `full` 既定 | — | — |

`add_symmetry_rows` の中で問題を変えるもの:

- `merge_twin_classes`: 双子の列を併合する (SYM_TWINS 既定)。
- `sym_amo_fix`: SYMAMO、既定は切。
- `prelcg::after_detect`: 前処理の LCG の固定を軌道で広げて境界に書く (PRELCG、既定は切)。
- PPLEX の固定: 既定。
- ORBPP の静的な固定: 既定 `cond`。
- SST・lex の行: SST は目的が全部 0 の問題だけ。lex は NO_SYM_OF のときだけ。

### 1.3 前処理の外・solver の側

- 根の LP の前 (solver.rs): `Domain::new` → `propagate` → `commit_root` で全行を伝播する。
  ただし境界は定義域に入るだけで、`MipProblem` の行・係数は変わらない。
  冗長になった行・固定列の項・締まる係数は、そのまま LP に入る。
- `regprobe::after_first_lp` と `prelcg::after_first_lp`: 前処理の中の `lp_probe` で境界を書くだけ (どちらも既定は切)。
  締めた数は `lp_probe` の戻り値に入らないように見え、ほかに固定がなければ前処理のかけ直しは起きない (ROWCLEAN だけ)。
- TPRE の `b`: P_T の伝播の境界を書く (既定は切)。
- 再スタート (solver.rs): 大域的な境界 (被約費用の固定など打ち切り値によるものを含む) + `fix_tiny_width_columns("restart")` + 行とカットから新しい問題を作る。
  - 対称性の表がなければ、`restart_drop_fixed` で列を詰める。
  - その後 `solve_problem` (restarts+1) で前処理全体 (片付けを含む) を通る。
  - 1.2 の段のうち、再スタートの後も動くのは extend_clique_rows・ROWCLEAN・build_prestruct・depdrop_struct・rowdom・HNFPRE・`sym_of_reverify` (生成元を行の形で確かめ直す)。
  - 引き継ぐもの (RESTART_CUTS・RESTART_LITS・RESTART_PC・RESTART_MCF) は、どれも列の番号で写す。

### 1.4 まとめ

- 本体の片付けの後に問題を変える段のうち既定で動くのは、extend_clique_rows (固定列の項が行に残る)・SMS の行・DEPDROP・ROWDOM・対称性の処理 (PPLEX・ORBPP の固定、双子の併合) の 5 つ。
- そのうち片付けがかかっているのは、ROWCLEAN (冗長な行) と `orbpp_reprobe` (ORBPP の静的な固定があったとき) だけ。
- 固定列の畳み出しと係数の締めは、どれの後にもかかっていない。
- 根の伝播は境界を締めるが、行と係数は変えない。

## 2. 仕上げの段 (`finclean`、src/mip/mod.rs)

- 置き場所: 対称性の処理・`take_pending_rows`・`sym_of_reverify` (再スタート)・DEPDROP `sa` の後で、診断の書き出し・`hnf_register_final`・solver の前。
- 動く範囲: 初回・再スタートの後・成分の子の求解。サブ MIP・`late_skip`・早めの FJ の解があるときは使わない。
- 中身: 次を 1 回とし、固定・係数の締め・右辺の正規化が出たら繰り返す (上限は `orbpp_reprobe` と同じ `ENOMOTO_T_MIP_ORBPP_REPROBE_ROUNDS` = 5 回、`presolve_stop` で止める)。
  1. 全行の伝播 (`Domain`)。整数列の境界と固定は問題に書く。連続列は固定されたときだけ書く (安全な側: 含意された境界を LP に入れない)。
  2. 固定列の項を行から畳み出す。列は残す (列の番号は対称性の表・後処理・再スタートの写しが持つので詰めない)。
  3. 列の境界だけで両辺が満たされる行を消す (`solver::drop_rows`、`pre` を持ち越し網の行の番号を付け替える)。
  4. `tighten_coefficients` と `normalize_integer_rows` (前処理の本体と同じ設定)。
- 使うのは推論だけ。支配・双対の固定は使わない (DOMSYM と同じ考え)。
- MCF の網の行は網が係数を持つので触らない (ROWDOM と同じ守り)。
- 伝播で実行不能と分かったら、何も変えずに渡す (求解が改めて見つける)。
- 新しい閾値はない。前の片付けから何も変わっていなければ何も変えない。
- 診断の行: `MIP: FINCLEAN: …` (verbose のとき)。


## 3. カットの締め直し (`gcut_retighten`、src/mip/separation.rs、親の追加の依頼)

- 締めの式は `retighten_cut` (separation.rs)。`finish_cut_impl` の係数の締め付けと同じ式・同じ条件を、今の大域の境界でかける。
  - 条件: `delta = 最大活動量 − rhs > 1e-6 (1 + |rhs|)`、整数列 (`cut_int`)、使う境界が整数 (TIGHTEN_INTBOUND)、`|c| > delta + 1e-9`。
  - `finish_cut_impl` 自体は触っていない (Fd1i の cutclq と分担を相談して、ぶつからない形にした)。
- 見るのは、前回締め直してから大域の境界が変わった列を含むカットだけ。境界の控え `gct_lo`・`gct_up` は根の LP の前に取る。新しい閾値はない。
- 時点:
  - 根の終わり (根の終わりの再スタートの判断の前): プールと LP のカットの行。
  - 暫定解の更新の後の被約費用の固定の後: 印を立て、木のループの頭でプールだけ締め直す。
- プールで直すもの: 係数・右辺・ノルム・CSR の値・重複判定のキー・写しの番号。カットのプールの伝播は作り直す (`cpp.valid = false`)。
  - 締めた後の形が既にあれば重複とみなし、キーを入れずに年齢を上げて追い出しに任せる。
  - 大域の境界は打ち切り値による固定を含みうるので、知識の印は今の刈りの上限までにする (`add_to_pool` と同じ安全側)。
  - 伝播専用の行は見ない。
- LP の行: 新しい `MipLp::replace_rows` (`TwoStageLp::replace_rows`) で、番号と基底を保ったまま係数と境界を差し替える。LU・DSE の重みは捨て、尺度をかけた写しにも渡す。
- 安全な側の選択:
  - LP の行を差し替えるのは根の終わりだけで、スラックが基底にある (効いていない) 行だけ。効いている行は、基底行列が変わって双対実行可能でなくなりうるので飛ばし、数える。
  - 木の中では、待ち行列のノードが基底を保存しているので LP の行に触らない。締めたプールのカットは、破られれば分離で LP に入る。
- 診断の行: `MIP: GCUTTIGHT <時点>: …` (verbose のとき)。

## 4. 確かめ

| 確かめ | 結果 |
|---|---|
| fuzz 16 本、本当の 1T (`fuzz.sh 1`、`fuzz_t1.out`) | どれも rc=0・誤答 0 |
| fuzz 16 本、本当の 4T (`fuzz_t4.out`) | どれも rc=0・誤答 0 |
| check_default (`check_default.out`、既定) | 全部一致 |
| check_default (`check_on.out`、両方入れる) | mik-250-20-75-4 のノード数だけ違う (目的値は同じ) |
| cargo test | 通過 (push のとき `scripts/push_checked.sh`) |

- fuzz の 16 本: いつもの 15 本と `fuzz_symrestart` 300 問。`mip_fuzz_symmetric` は 15 本に入っている。
- 版: 26bc767c5 (c8aa3a7dd の誤答の直しを含む) + この変更。
- 前の版 (f9772328e) での結果は `old/`。そこでの 4T の fuzz_bigbound の誤答 1 は、既定でも出る c8aa3a7dd の前の誤りだった。

## 5. P58 (1T、種 1、60 秒、`pcmp.py`・`pcmp_sum.py`・`res_p.jsonl`)

同じビルドで、off (既定) / F (`ENOMOTO_MIP_FINCLEAN=1`) / G (`ENOMOTO_MIP_GCUTTIGHT=1`) を比べた。

| | off | F | G |
|---|---|---|---|
| 解けた | 41 | 39 | 41 |
| ずらし幾何平均比 (両方最適) | — | 0.991 (39 問) | 1.002 (41 問) |
| 食い違い | — | 0 | 0 |

- F の違い:
  - 状態が変わった 2 問: roll3000 (49.3 秒 → 時間切れ。正規化 10 行で道筋が変わる)、timtab1 (56.9 秒 → 時間切れ。冗長な行を 1 本消す)。
  - 時間の違い: h80x6320d 32.5 → 44.2 秒、misc07 46.3 → 29.5 秒。
  - 変えた中身: 30n20b8 は 157 行を畳み 3 行を正規化。graph20-20-1rand は 256 行を畳み、5.5 → 4.4 秒。そのほか blp-ar98・dcmulti・misc07。
- G で締めた主な問題 (締めたカット、係数):
  - exp-1-500-5-5: 472 本、1549 個
  - supportcase26: 462 本、634 個 (根の下界 1375.74 → 1386.94)
  - mik-250-20-75-4: 262 本、18879 個
  - h80x6320d: 114 本、6234 個
  - 時間はどれも揺れの範囲。
- 根の下界の変化 (off との比べ):
  - F: 30n20b8 136.6 → 149.8、beavma +7、h80x6320d +4.2、neos-860300 +0.2、blp-ar98 −9.5、roll3000 −125、timtab1 561038 → 508207。F は根の LP に効く変化 (固定・係数) を作っていないので、これらはカットのループの道筋の揺れと見る。
  - G: supportcase26 +11.2 だけ。

## 6. ファイル

- `fuzz.sh`: fuzz 一式 (stageeff の写し + fuzz_symrestart)。ログは fuzz_logs/ (コミットしない)。
- `pcmp.py`・`pcmp_sum.py`・`res_p.jsonl`: P58 の比べ。
- `check_default.out`・`check_on.out`・`fuzz_t1.out`・`fuzz_t4.out`。
- `rep72.py`・`rep72log.py`: 既定の 4T の誤答の再現 (HEQ1 に渡した)。
