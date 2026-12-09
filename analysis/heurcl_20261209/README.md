# 解探しに LCG の学んだ節・含意を使う (試作 `ENOMOTO_MIP_HEURCL`、2026-12-09)

親 (HEAD5) の依頼 (利用者の承認): ダイビング・FP・サブ MIP・FJ / Local-MIP が、潜る途中・丸め・近傍の固定で、学んだ節 (衝突の溜め)・含意の表・
LCG の根の固定を伝播に使っているかを一覧にし、使っていない所に足す (新しい印、既定は切)。

## 結論 (2026-12-09、親の判断・利用者の承認で閉じた)

**HEURCL・HEURCL2 は既定は切のまま閉じる。学んだ節は、ヒューリスティクスでは効く前に終わる (最初の解は節が溜まる前の根の前後で見つかり、
ダイビングは根でほぼ尽き、FJ・Local-MIP は渡す区切りが来ない)。学んだ節が効くのは木の刈りと証明の側。** 作ったもの・計測は下の 1〜7 節。

## 1. 調べ: 今どこで何を使っているか (事実、12-09 の `ccr-1beed81b-ex0uhq`)

前提 (analysis/knowstore_20261208 の地図から):
- 学んだ節は木の衝突の溜め `lit_conflicts` (`LitConflictPool`、スレッドごと) にある。木が学んだ節、ほかのスレッドから取り込んだ節、LCG の専用スレッドが
  木へ渡した節、再スタートで持ち越した節 (LCG1 `k`) が入る。印 (Global / Below(U)) は溜めに入れるときに数えるだけで、節ごとには持っていなかった
  (今回、枠ごとの印 `slot_u` を足した。下の 2 節)。
- 「知識の倉庫」(knowstore の設計) は設計だけで、まだ実装はない。節・含意の実体は上の溜めと、下の含意の表。
- 含意の表 `Domain.impl_adj` (0-1 の文字の組。前処理のプロービング・根の目的のプロービング・LEARN2 `t` の節) は定義域の伝播
  (`Domain::propagate`) の中で使われる。
- LCG の根の固定 (LCG の探索役・PRELCG の固定) は大域の境界 (`tighten_global`) に入るので、ノードの定義域から始めるものは全部それを見る。

| 解探し | 場所 | 定義域の伝播 (含意の表を含む) | 学んだ節 (`lit_conflicts`) | LCG の根の固定 (大域の境界) |
|---|---|---|---|---|
| ダイビング 8 種 (分数・ベクトル長・係数・擬似費用・誘導・Farkas・線探索・衝突) | `heuristics.rs` `dive` → `dive_try`・まとめ固定 → `dive_propagate` | 使う | **使わない** (既定は切の `DIVENOGOOD` の `p` だけが溜め全体を使う) | 使う (ノードの定義域から潜る) |
| 目的を外したダイビング | `obj_pscost_dive` → `dive_propagate` | 使う | 同上 | 使う |
| 伝播つきの丸め (FP 2.0 の丸め、simple rounding の道) | `propagate_rounding_from` | 使う | **使わない** | 使う |
| Feasibility Pump | `feasibility_pump` (丸めは上の `propagate_rounding`) | 使う | **使わない** | 使う |
| shift-and-propagate | `shift_and_propagate` | 使う | **使わない** | 使う |
| RENS・RINS の近傍の固定 | `propagated_fixings`・`capped_fixings`・`dive_neighbourhood` (rens_dive)・`heur_subfix` の subfix ダイビング・`heur_scip` の fix-then-submip・`lpbox` | 使う (矛盾する固定は外して続ける) | **使わない** | 使う |
| vbounds01 | `heur_scip.rs` `vbounds01_heur` | 写しの定義域に前処理の衝突の組 (`conflict_edges`) を足して使う | 使わない | 使う (写しの元が今の定義域) |
| サブ MIP の中 | `solve_submip_problem_body` → `solve_problem` | サブ MIP が自分で作る | **渡さない** (`RESTART_LITS` もサブ MIP では読まない。`p.conflict_edges` は問題の写しで渡る。`ENOMOTO_MIP_SUBMIP_CUTS` のときだけ LP のカットを行で渡す) | 境界の写しで渡る |
| FJ (前処理の後の FJ のスレッド) | `mod.rs`・`solver.rs` の FJ・FJ2 | 使わない (行と境界だけの局所探索) | 使わない | 前処理の後の境界だけ (木が始まる前に動くので、LCG の根の固定は見ない) |
| Local-MIP (木の中の役・サブヒューリスティクス) | `LocalMip::new(p, global_lo, global_up)` | 使わない | 使わない | 使う (大域の境界から始める) |

まとめ: 含意の表と LCG の根の固定は、定義域から始める解探しには既に届いている。**学んだ節は、どの解探しも (既定では) 使っていない。**
サブ MIP の中にも渡っていない。

## 2. 作り (`ENOMOTO_MIP_HEURCL=<文字>`、既定は切、`1` = `drns`。src/mip/solver.rs の `heurcl`・`hc_use`・`hc_refresh`・`heur_propagate`)

- **使う節の選び方** (`LitConflictPool::heur_select`):
  - 段: 暫定解がない (または刈りの上限が無限) 間は、印が Global の節だけ。暫定解があれば溜めの全部 (Below(U) を含む)。
    木のノードの伝播と同じ範囲で、解探しも刈りの上限より良い解だけを探すので正しい。
  - 印: 溜めに枠ごとの印 `slot_u` を足した (`add_lit_conflict` が knowscope と同じ `ku` を置く)。置かれない節 (再スタートの持ち越し) は NaN で、
    Global に数えない (安全側)。
  - 絞り方: 候補を溜めの順位 (`reduce_rank` と同じ (使われた回数 + 1) / LBD、同じ順位は年齢の若い方を上) で並べ、`reduce_rank` が残す側の半分
    (切り上げ) だけ。新しい閾値は置かない。
  - 選び直し: 木の溜めに選んだ本数 (最小 1) だけ節が足されたとき (クリークのグラフを学んだ節が倍になったら作り直すのと同じ形)、と段が変わったとき。
    選んだ節は別の溜め (`rebuilt`) に入れ、解探しの伝播はそれで行う (木の溜めの年齢・使われた回数は変えない)。
- **`heur_propagate(start, 場所)`**: 定義域の伝播 (含意の表を含む) の後、選んだ節で伝播する (`start` より後の変更から、伝播の後に定義域も伝播)。
  矛盾なら偽を返し、呼び手は今までの矛盾と同じに扱う (ダイビングは反対側・後戻り、丸めは隣の値・次の候補、近傍の固定はその固定を外す)。
  - `d`: `dive_propagate` (ダイビング 8 種・まとめ固定・目的を外したダイビング)。LP の前に引き返す。
  - `r`: `propagate_rounding_from` (FP 2.0 の丸め) と shift-and-propagate。後の列は締まった定義域の中で丸めるので、丸めた点は節に反しない側へ直る。
  - `n`: RENS・RINS の固定 (`propagated_fixings`・`capped_fixings`)、近傍のダイビング (`dive_neighbourhood`)、subfix、fix-then-submip、lpbox。
- **`s`** (`solve_submip_problem_body`): サブ MIP を解く前に、近傍の境界で全部の文字が成り立つ節があれば解かずに捨てる (状態は実行不能として返す)。
  0-1 列だけで近傍でまだ満たされていない節は、行 Σ(x = 0 の文字) − Σ(x = 1 の文字) ≥ 1 − (x = 1 の文字の数) にして渡す
  (`ENOMOTO_MIP_SUBMIP_CUTS` と同じ足し方)。目的を変えたサブ MIP (`cutoff` あり) には Global の節だけ。
- 衝突解析: 解探しの中の矛盾から学ぶのは今までどおり (丸めの `add_conflict`、`DIVENOGOOD` の `c`)。節の伝播による締めは外からの変更として記録される
  (木の溜めの伝播と同じ) ので、学んだ節は大域で成り立つ。
- **診断 `ENOMOTO_MIP_HEURSTAT=1`** (動きは変えない): 外側の求解の終わりに `HEURSTAT: {"heur": {名前: [呼んだ, 解を出した, 暫定解を更新した]}, "hc": [...]}`。
  ヒューリスティクスの入口 (ダイビングの種類ごと、FP、丸め系、shift-and-propagate、RENS・RINS・rens_dive、subfix、fix-then-submip、vbounds、lpbox、
  Local-MIP のサブヒューリスティクス) を `hs_run` で包んだ。`hc` は [選び直し, 選んだ本数の和, 伝播の呼び出し, 節で矛盾 (引き返し), 締めた境界,
  捨てたサブ MIP, 行で渡した節, 行を渡したサブ MIP, 矛盾のうち d, r, n]。

## 3. 確かめ

- 既定の道筋: check_default 6 問とも基準と一致 (印が切なら伝播は変わらない。`set_last_u`・`hs_run` は数えるだけ)。
- cargo test (`--release --lib`): 483 通過・0 失敗。注: 今の台では `pip install -e .` の後の `cargo test` が pyo3 の記号 (libpython) のリンクで落ちる
  (rustc 1.97 の rust-lld)。別の target の置き場で `RUSTFLAGS="-C link-arg=-L/usr/local/lib -C link-arg=-lpython3.13"` を付けて回した。
- fuzz (`fuzz.sh`、ENOMOTO_* を全部外して `HEURCL=1`、本当の 1T・4T): tiny 400・highs 300・objint 1000・slack 1000・domcol 2000・eqlit 300・
  fixed charge 300 の 7 組 × 2 で、誤答 0 (`fuzz.out`)。働いた数 (HEURSTAT つきで highs 300 を 1T で回し直し): 29 問で伝播 1628 回・節で矛盾 35 回・
  締め 152・行で渡した節 3。fuzz の小さな問題では、最初の解が根で見つかり、節が溜まる前に解探しが終わるので、働く数は少ない
  (objint・eqlit の台本は求解の標準エラーを出さないので数えが取れなかった)。
- P58 1T の 58 問の HEURCL の回で、最適で終えた問題の目的値はすべて miplib2017-v31.solu と一致。

## 4. 計測 (P58、1T、種 1、60 秒、`run.py` → `res1t.jsonl`、`summ.py` → `summ1t.txt`)

| | base | hc (`HEURCL=1`) |
|---|---:|---:|
| 解けた | 40 | 40 |
| 秒 SGM(1) | 12.44 | 12.17 |
| 最初の解あり | 56 | 56 |
| 最初の解の秒 SGM(1) | 1.02 | 1.02 |
| primal integral の平均 | 0.1066 | 0.1106 |

- primal integral の差の大きい組 (hc − base): pk1 +0.096 (暫定解 12 → 22)、markshare_4_0 +0.071、neos-1456979 +0.049 (330 → 417)、timtab1 +0.017 が悪く、
  neos-911970 −0.015、cvs16r128-89 −0.010 などが良い。1 回ずつで、木の道筋 (節で引き返すと乱数・衝突の学びが変わる) の揺れと区別できない。
- ヒューリスティクスごと (58 問の和、[呼んだ, 解を出した, 暫定解を更新した]、base / hc): RENS [42,15,15] / [42,16,16]、rens [56,19,19] / [56,20,20]、
  rins [59,9,9] / [60,10,10]、vbounds01 [44,8,8] / [49,9,9]、randomized_rounding [7749,54,54] / [7708,58,58]、zi_round 54 / 56 回の更新、
  ダイビング 7 種の和 1197 回で更新 3 / 1269 回で更新 1、FP [3,3,3] / [3,3,3]。暫定解の更新の合計 172 → 181 (揺れの範囲)。
- HEURCL の数え (58 問の和): 選び直し 1495 回 (選んだ本数の和 17.6 万)、伝播 269 万回、節で矛盾 280 回 (うち丸め 279、近傍 1、**ダイビング 0**)、
  締めた境界 39711、行で渡した節 26725 本 (572 本のサブ MIP)、節で捨てたサブ MIP 0。
- 読み:
  - ダイビングは 58 問で種類ごとに約 170 回 (1 問 3 回ほど) しか呼ばれず、ほとんどが根 (節がまだ無い) なので、`d` はほぼ働かない。
  - 最初の解はほとんどの問題で 1 秒前後に根の前・根で見つかる (Global の節がまだ無い) ので、最初の解の時刻は変わらない。
  - 効く場所は暫定解の後の丸め・サブ MIP だが、成功の数の差は揺れの範囲。
- 判断: 粗い計測で見込みが見えないので、1T・4T・種 2 つ (FVbj・Fd1i への分担) には進めず、記録で止める (既定は切のまま)。

## 5. FJ・Local-MIP (検討、記録だけ)

- FJ (前処理の後の FJ・FJ2 のスレッド) は木が始まる前に動くので、渡せる節がまだない。木の間の Local-MIP (役・サブヒューリスティクス) は `LocalMip::new(p, 大域の境界)`
  で、行と境界だけを見る。節を「破ってはいけない制約」にするには、0-1 列だけの節を行にして問題の写しに足すことになる (`s` と同じ形)。
  ただし、呼ぶたびに問題全体の写しと Local-MIP の行列の作り直しが要る。一般整数・連続列の境界の文字を含む節は行にできない。今回は作らない。
- サブ MIP に行で渡した節は、サブ MIP の中の FJ・Local-MIP にも行として見える (`s` の副作用として届く)。

## 6. 追加 1: 前処理の LCG (PRELCG=A) の上で (親の依頼 12-09、`resA1t.jsonl`・`resA4t.jsonl`、`summA1t.txt`・`summA4t.txt`)

- 作りの足し: PRELCG の `A` は木の溜めに長さ 1 の節しか入れない (長さ 2 以上は LCG の中だけ)。HEURCL では、前処理の LCG から渡った長さ 2 以上の節
  ([`take_for_solver`] の `cl`) も解探しの候補に混ぜる (`hc_extra`。打ち切り値に頼らずに学んだ (`obj_dep` が偽) なら Global、順位は溜めにない節の
  `S` と同じ 1 / 長さ)。`heur_select` は溜めの節と混ぜて同じ半分の規則で選ぶ。
- P58、種 1、60 秒、A = `PRELCG=A`、Ahc = `PRELCG=A HEURCL=1`:

| | 1T A | 1T Ahc | 4T A | 4T Ahc |
|---|---:|---:|---:|---:|
| 解けた | 39 | 39 | 47 | 47 |
| 秒 SGM(1) | 12.40 | 13.14 | 8.86 | 8.73 |
| 最初の解の秒 SGM(1) | 0.92 | 1.00 | 0.87 | 0.86 |
| primal integral の平均 | 0.1325 | 0.1374 | 0.0767 | 0.0689 |

  - 1T 版 b495fba38 (LINLEARN の戻し 5c7570474 を含み、4T の誤答の直し c8aa3a7dd の前。直しは 4T の oneopt なので 1T には効かない)、4T 版 c8aa3a7dd。
  - ダイビングで節で引き返したのは 1T・4T とも 0 回 (前処理の LCG の節があっても)。引き返しは丸め (1T 267、4T 514) と近傍 (2・18)。
  - 4T の primal integral の差は mzzv42z (−0.257、最初の解 38.4 → 23.1 秒)・qiu・physiciansched6-2 が大きいが、下の 7 節のとおり mzzv42z は
    節の働かない回でも同じだけ動く (4T の道筋の揺れ)。

## 7. 追加 2: FJ・Local-MIP に節を使う (HEURCL2、`f`・`l`、`2` = `drnsfl`。親の依頼 12-09)

- 作り:
  - `f`: 前処理の LCG の回の終わりに、その回に学んだ長さ 2 以上の節を PRECHAIN の連鎖へ渡す (`prechain::lcg_give_clauses`、PRECHAIN の `L` の口)。
    溜めに打ち切り値に頼る節がない回 (`obj_dep` が偽) に学んだ節は Global、打ち切り値の下で学んだ節は Below(その打ち切り値 + 定数項)。
    `obj_dep` が真の間に打ち切り値なしで学んだ節は、どの打ち切り値に頼るか分からないので渡さない (安全側)。
  - 連鎖のスレッドは、節が増えたら区切りで探す問題を作り直す (`prechain::clause_rows`): 使える節 (Global、または連鎖の最良値以上の印の Below)
    のうち 0-1 列の文字だけの節を、短い順に上から k 本、行 Σ(x = 0 の文字) − Σ(x = 1 の文字) ≥ 1 − (x = 1 の数) にして足す。k は作り直すたびに倍
    (1, 2, 4, …。少数から増やす。新しい閾値なし)。Local-MIP は作り直しの区切りでまとめて足す形になる (作り直しで最良を渡し直す)。
    FJ_P3 の問題 (目的の定数が変わりうる) では Global の節だけ。
  - `l`: 木の Local-MIP の役 (`role_lmip_slice`) を、HEURCL の選んだ節の 0-1 の節を行にして足した写しで回す (同じく k を倍に)。
  - 3 (一般整数・連続の文字の見張り) は作っていない: FJ・Local-MIP の手の評価の内側 (fj.rs・localmip.rs の候補の点数) に節の見張りを入れる
    ことになり、今回の計測で行の形すらほとんど効かなかったので見送った。行にできなかった節の数は `hc` の 12 で数える
    (4T の P58 で延べ 6 万。行にした 116 本より桁で多い)。
  - 5 (逆向き: FJ・Local-MIP の行き詰まり → LCG の分枝の優先・phase) は記録だけ: FJ・Local-MIP の最後の点の違反の行の列を phase や VSIDS の
    初期値として LCG に渡す口は、今の暫定解 → phase の口 (`lcg_take_incumbent`) の延長として置ける (違反の行の列の活動度を上げる)。ただし
    FJ が解を出さない問題 (bnatt500・neos-3555904-turama) では最後の点の質が分からず、試す前に「違反の行の列が LCG で決めにくい列か」を数える要がある。
- 確かめ: check_default 6 問一致。cargo test 通過 (push_checked)。fuzz (`HC=2 PRE=A`、本当の 1T・4T、7 組 × 2) 誤答 0 (`fuzz2.out`)。
  働いた数 (4T): domcol で節の行の問題を 264 回 (行 310)、highs で 7 回。
- 計測 (種 1、60 秒、版 6e2001b55、`resF1t.jsonl`・`resF4t.jsonl`):

| | 1T A | 1T Afl | 4T A | 4T Afl |
|---|---:|---:|---:|---:|
| 解けた | 39 | 40 | 48 | 47 |
| 秒 SGM(1) | 12.11 | 11.98 | 8.90 | 8.95 |
| 最初の解の秒 SGM(1) | 0.91 | 0.92 | 0.87 | 0.89 |
| primal integral の平均 | 0.1228 | 0.1231 | 0.0773 | 0.0733 |

  - 1T では連鎖を立てない (1T の PRECHAIN L は最初の LCG の回の前に FJ を短く回すだけ) ので `f` は働かず、木の Local-MIP の役もないので `l` も働かない
    (数え 0)。差は道筋の揺れ。
  - 4T: 連鎖へ渡した節 20470 本、節の行の問題を作った回 71 (行の和 116、14 問)、行にできない節 延べ 6 万。`l` は 0 回 (木の Local-MIP の役に就く
    スレッドがない)。primal integral の差はほぼ mzzv42z (−0.347) だが、mzzv42z は節を渡しても行の問題を 1 回も作っていない
    (連鎖の FJ は 1 回で残りの秒を使い切るまで回り、節を受け取る区切りが来ない)。4T の道筋の揺れ。
- lcgproof 19 問のうち P58 にない 11 問の最初の解 (A、`summLP1t.txt`・`summLP4t.txt`): **遅いのは milo-v12-6-r2-40-1 (1T 39.7 秒・4T 17.3 秒)、
  chromaticindex1024-7 (1T 20.1・4T 8.5 秒、最初の解が最適)、wachplan (7.3・4.9)、ns1208400 (5.0・6.7)、解なしで終わるのは bnatt500・neos-3555904-turama**
  (neos859080 は実行不能)。P58 の中では 10teams (9.0 秒) だけが遅い。A2 (`HEURCL=2`) で最初の解が早くなった問題はない
  (4T で ns1208400 6.7 → 3.8、chromaticindex1024-7 8.5 → 53.4 は 1 回ずつの揺れ)。
- 判断: 見込みが見えないので広げない (既定は切のまま)。効かない主な理由は、(1) 1T では渡す相手 (連鎖) がない、(2) 4T の連鎖の FJ は長く回って
  区切りが少ない、(3) 前処理の LCG の節の多くは 0-1 でない文字を含み行にできない。
- 知識の倉庫 (HEQ1、`src/mip/know.rs`、analysis/knowstore_20261208 の 9 節): 解探しが節・含意を読む口は今後そこにする約束。今の HEURCL は木の溜め
  (`lit_conflicts`) と前処理の LCG の `cl` を直に読んでいる。K2 (0-1 の組) が埋まる段で、`hc_refresh` の読み元を `know::k2_since` に替える
  (段 1 の K2 は空なので、今は替えても読むものがない)。

## ファイル

- `fuzz.sh` → `fuzz.out`・`fuzz_logs/` (HEURCL=1)、`HC=2 PRE=A L=… fuzz.sh` → `fuzz2.out`・`fuzz_logs2/` (HEURCL2) (ログはコミットしない)。`run.py`・`tags.json`・`p58.txt`・`run1t_*.cmd` → `res1t.jsonl`・`run1t_*.out`。`summ.py` → `summ1t.txt`・`summA1t.txt`・`summA4t.txt`・`summF1t.txt`・`summF4t.txt`・`summLP1t.txt`・`summLP4t.txt` (`TAGS="A Afl"` などで印を選ぶ)。
