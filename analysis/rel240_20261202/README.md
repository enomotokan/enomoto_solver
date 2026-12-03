# rel240: MIPLIB 240 問で PyPI 0.2.1・今の既定・既定の候補を比べる (2026-12-02、親の依頼・利用者の指示)

取りまとめ: GGo5。台本は analysis/combo3_20261126/s2 の写し (組を 3 設定に、v021 を別の venv で動かす形に直した)。

## 1. 設定 (種 1、上限 600 秒、1 スレッドと 4 スレッド) — `cfg.py`

| 名前 | 中身 |
|---|---|
| `v021_t1`・`v021_t4` | PyPI の enomoto-solver 0.2.1 の既定 (`<repo>/.v021env`、wheel は枝 wheels-v021 のもの) |
| `def_t1`・`def_t4` | 固定した版 (2 節) の既定 (COMPSPLIT・MCF_REPAIR・ROOTLP_SCALE_RACE・G5SEQ_SCALE・FORCEQ_INT・OVERRUN_DL・DLSTRICT などが既定) |
| `cand_t1`・`cand_t4` | def + `ENOMOTO_MIP_DEPDROP=s`・`ENOMOTO_MIP_ROWDOM=1`・`ENOMOTO_MIP_GFRST=1`・`ENOMOTO_MIP_VB_RELAX=1` |

候補の値の出どころ: DEPDROP=s は analysis/depdrop3_20261201 (93〜99 行、次のまとめての計測に入れる候補)、ROWDOM は analysis/rowdom_20261201
(`=c` は数えるだけ、`=1` が外す形)、GFRST・VB_RELAX は analysis/bighighs_20261201 の D (analysis/treebound_20261201 §5・§7、どちらも `!= "0"` で入る)。

- 6 設定 × 240 問 = 1440 回。同じ (問題, スレッド) の 3 設定は同じ分担で続けて回す (組、組の中の順は組ごとにずらす)。
- 分担: `python plan.py` → shards.json (16 分担)。見積りは combo3 s2 の既定の wall を 3 設定に使う (計 160 時間)。分担 0 (GGo5、
  ほかの機械より 20〜25% 遅い) は 8.1 時間、ほかは各 10.1 時間。
- 暫定解の履歴: 行の `result.trace` ([[秒, 値], ...]) に、診断 `ENOMOTO_MIP_TRACE_INC` (求解の道筋は変えない、analysis/cpsat_20261202) の
  `MIP-INC` 行を残す (2026-12-02 09:0x に追加。追加前に回し始めた行はない)。0.2.1 にはこの診断がないので v021 の履歴は空 →
  primal integral は cand/def だけで比べ、v021 との比べは主ギャップ (制限時間の時点) で見る。
- 行の `ver` 欄: v021 は `pypi-0.2.1`、def・cand は `cur-<入れた enomoto_solver のチェックアウトのコミット>` (pyproject の版の名前は
  今の版も 0.2.1 のままなので、版の名前では区別しない)。`commit` 欄は台本のあるチェックアウトの HEAD。

## 2. 版と確かめ

- 版: **de61ce3414** (src・python・Cargo・pyproject の最後の変更は ae0653ea5b、DLSTRICT の既定化)。全分担がこの版のソースで回す。
- cargo test (GGo5): 432 通過。
- check_default (GGo5): 既定は 6 問とも一致 (mik-250-20-75-4 3969・markshare_4_0 216850)。cand は exp-1-500-5-5 (ノード 9 → 1)・qnet1
  (4 → 15) の道筋が変わり、目的値は同じ (qnet1 は DEPDROP=s の既知の変化、depdrop3 の 97 行)。
- cand の fuzz (`fuzz_cand.sh`、release019 の 7 本を 4 部品をまとめた形で、de61ce3414): **誤答 0** (fuzz_tiny 400×2・fuzz_highs 300・fuzz_objint 1000×2・fuzz_slack 1000×2、`fuzz_cand.out`)。
- 台本の試し (air05、上限 5〜15 秒、6 設定): v021 は .v021env の 0.2.1、def・cand は今の版で動くことを確かめた。

## 3. 手伝いの子が回す手順 (分担 K)

ほかの仕事と同じ入れ物で回すときは、計測専用の worktree を作る (`pip install -e .` はその入れ物の enomoto_solver をその worktree に向けるので、
同じ入れ物で別の計測やビルドを同時にしない)。

```bash
# 1. worktree を作り、決めた版のソースにする
cd /home/user/enomoto_solver
git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
git worktree add --detach /home/user/es_rel240 FETCH_HEAD
cd /home/user/es_rel240
git diff --stat de61ce3414 HEAD -- src python Cargo.toml Cargo.lock pyproject.toml   # 空なら次へ。空でなければ:
#   git checkout de61ce3414 -- src python Cargo.toml Cargo.lock pyproject.toml
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache   # 問題のファイルを使い回す (なければ自動で取りに行く)
# 2. ビルドと確かめ
cargo test --release --lib                                    # (python のリンクの指定はその機械のいつもの形で)
pip install -e .
python -c "import highspy" || pip install highspy==1.15.1
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」になること (mik-250-20-75-4 3969・markshare_4_0 216850)
# 3. PyPI 0.2.1 を別の venv に入れる (PyPI から enomoto-solver を取らない。wheel は枝 wheels-v021 に 1 つだけ置いてある)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
sh scripts/setup_pypi.sh 0.2.1 /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # → .v021env (worktree の根)、最後に「v021 0.2.1 …」
# 4. 計測 (run_in_background・timeout 7200000。2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
python analysis/rel240_20261202/run.py K                      # → analysis/rel240_20261202/res_sK.jsonl (worktree の中)
python analysis/rel240_20261202/prog.py                       # 進み
```

- 計測の途中でビルドし直さない。worktree の src・python/ を変える取り込みもしない。ソルバーは同時に 1 つ。
- wheels-v021 の枝には何も push しない。開発の枝に wheel を commit しない (.v021env は .gitignore 済み)。
- 結果の取り込み (区切りごと、こまめに): 本体のチェックアウトに写して commit し、取り込んでから push する (fetch + merge のみ)。
  ```bash
  cd /home/user/enomoto_solver
  cp /home/user/es_rel240/analysis/rel240_20261202/res_sK.jsonl analysis/rel240_20261202/
  git add analysis/rel240_20261202/res_sK.jsonl && git commit -m "rel240: 分担 K の途中の結果"
  git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD && git push -u origin ccr-1beed81b-ex0uhq
  ```

## 4. 割り当て

| 分担 | 回す子 | 分担 | 回す子 |
|---|---|---|---|
| 0 | GGo5 | 8 | FMjE |
| 1 | FVbj | 9 | Gw2y |
| 2 | HwBw | 10 | Ei45 |
| 3 | FcsJ | 11 | FinV |
| 4 | GZRx | 12 | EugJ |
| 5 | HEQ1 | 13 | GtSC |
| 6 | GcYE | 14 | J2Uo |
| 7 | FKBv | 15 | HsTC |

## 5. 開始の記録 (2026-12-02)

- 全 16 分担が de61ce3414 のソース (src・python・Cargo・pyproject の diff 空) でビルドし、check_default 全部一致・cargo test 432 通過を確かめてから、
  履歴つきの run.py (a036139296 以降、TRACE_INC 入り) で 0 行から回した。0.2.1 の wheel の sha256 はどの機械も一致。
- 先端の src は de61ce3414 の後に変わった (58b2e6a5e の TRACE_INC の直し・hybrid の試作)。取り込んだ分担は src を de61ce3414 に戻し、
  hybrid.rs を消してからビルドした。このため ver 欄が `cur-<取り込み後のコミット>` (69d213661 など) になる分担があるが、ソースは同じ。
  履歴は de61ce3414 の TRACE_INC (成分に分けて解く経路などで欠けることがある) で、集計では欠けた回を primal integral から外す。
- 古い run.py (履歴なし) で始めた分担 (1・2・4・7・8・11・13・15・5・6) は、1 行も書かれる前に止めて始め直した。
- 分担 3 (FcsJ) と 12 (EugJ) は CONTLP の P の計測を終えてから 09:45〜09:55 UTC に始めた (ほかは 08:45〜09:00 UTC)。

### 5.1 拡張の src の確かめ (13:16 UTC、親の依頼)

ver 欄は `cur-<その python が読む enomoto_solver のチェックアウトの HEAD>` で、分担ごとに 1 種類 (途中で変わった分担はない)。
全 16 分担に、拡張 (.so) の作成時刻・計測開始後の作り直しの有無・今の de61ce3414 との diff を確かめた。**全分担とも、拡張は計測の前に
de61ce3414 と同じ src (diff 空) で作ったもので、計測を始めた後の作り直し (cargo build・pip install -e .・maturin) はなく、今も diff 空・hybrid.rs なし。**
HEAD の名前が違うのは、台本の取り込み (merge・checkout) で HEAD が動いたあと src だけを戻したため。

| 分担 | ver 欄 | .so の時刻 (UTC) | 分担 | ver 欄 | .so の時刻 (UTC) |
|---|---|---|---|---|---|
| 0 GGo5 | de61ce3414 | 08:31:10 | 8 FMjE | 58b2e6a5e | 08:50:05 |
| 1 FVbj | 44bc41dc3 | 08:48:15 | 9 Gw2y | 69d213661 | 08:50:59 (注) |
| 2 HwBw | 90f45614e | 08:51:05 | 10 Ei45 | 69d213661 | 08:51:40 |
| 3 FcsJ | d632fb84a | 09:49:07 | 11 FinV | 58b2e6a5e | 08:49:32 |
| 4 GZRx | 58b2e6a5e | 08:49:07 | 12 EugJ | c4ddb693b | 09:46:27 |
| 5 VB | 886953313 | 08:50:00 | 13 GtSC | 727e5d261 | 08:55:27 |
| 6 GcYE | 58b2e6a5e | 08:50:19 | 14 J2UA | de61ce341 | 08:52:29 |
| 7 FKBv | 727e5d261 | 08:52:27 | 15 HsTC | 727e5d261 | 08:47:20 |

注: 分担 9 は 08:45 にビルドの途中で先端の src に切り替わったが、そのビルドは止め、08:45:38 に src を de61ce3414 に戻してから組み直した
(.so は 08:50:59、その後 check_default 全部一致)。


## 6. DLSTRICT の後退の取り直し (dlfix、親の依頼)

- 分担 0 (GGo5) は 17:0x UTC に 78/78 行を終えた (crash・killed なし)。機械が空いたので、取り直しを分担 1〜15 の終わりを待たずに同じ機械で始めた。
- 版: worktree `/home/user/es_dlfix` = de61ce3414 + 9b093a6aa (cherry-pick だけ、ローカルの commit 2dcc12a28f、push しない)。ver 欄は `cur-2dcc12a28f`。
  cargo test 432 通過、check_default 全部一致。
- 対象: Gm3w の一覧 13 問 (academictimetablesmall・lectsched-5-obj・mzzv42z・n5-3・icir97_tension・neos-5052403-cygnet・physiciansched6-2・
  seymour・physiciansched3-3・supportcase33・seymour1・supportcase12・supportcase19) × 1T/4T × 3 設定 = 78 回 (`retake_dlfix.json`、見積り約 12 時間)。
  v021 も同じ機械でそろえて取り直す。
- `python run.py 0 retake_dlfix.json res_retake_dlfix.jsonl --retake=dlfix` (PYTHONPATH=/home/user/es_dlfix/python) → `res_retake_dlfix.jsonl`。
  集計は summ.py が取り直しの行で元の行を差し替える。`BEFORE=1` で差し替え前も出す。

## 7. 組み替え (18:50 UTC)

分担 13 (GtSC) が終わり、3・9・12 の残り (push 済みの行で 2.5〜3.1 時間) がほかより 2 時間ほど多いので、`takeover.json` で終わりの 12 組ずつを渡した
(分担 12 → GtSC、分担 9 → FinV、分担 3 → J2Uo。手伝いは `run.py K --tail` で res_sK_tail.jsonl へ。持ち主は取り込んで回し直す)。
- 18:50 UTC の直し: 分担 9 は持ち主 (Gw2y) が渡した組の先頭側 5 回まで回し終えていた (res_s9.jsonl 59 行)。手が空いた Gw2y が `run.py 9 --tail` で残り 31 回を回し、FinV は分担 11 だけで終わり。

## 8. 本体の結果 (20:05 UTC、dlfix の差し替えの前、`BEFORE=1 python summ.py` → `summ_before.txt`)

1440 行そろった (分担 3・9・12 の終わりは res_sK_tail.jsonl)。square47 の 1T は取り直し (sq47) で差し替え済み。**誤答 0**。
crash・killed 7 (neos-3402454-bohle の 4 回は 16 GB の台のメモリ不足 -9 が 2 回、neos-5114902-kasavu の v021 2 回は上限 + 300 秒の打ち切り、rail02 v021_t4 は -9 が 2 回)。

| スレッド | 対 | M 186 問の比 [95%] | 240 問の比 [95%] | 解けた数 (240 問) |
|---|---|---|---|---|
| 1T | def / v021 | 0.993 [0.959, 1.029] | 0.968 [0.930, 1.007] | 85 → 95 |
| 1T | cand / v021 | 1.006 [0.967, 1.048] | 0.979 [0.938, 1.021] | 85 → 93 |
| 1T | cand / def | 1.013 [0.992, 1.035] | 1.012 [0.995, 1.028] | 95 → 93 |
| 4T | def / v021 | 1.051 [0.997, 1.107] | 1.024 [0.979, 1.071] | 113 → 109 |
| 4T | cand / v021 | 1.036 [0.977, 1.097] | 1.010 [0.962, 1.060] | 113 → 114 |
| 4T | cand / def | 0.986 [0.943, 1.031] | 0.986 [0.953, 1.021] | 109 → 114 |

細目 (1.25 倍超の遅れ・時間切れの主ギャップ・PI・解なしの組・600 秒越え) は `summ_before.txt`。dlfix の取り直し (13 問 × 6) が終わったら差し替えた後の集計を足す。

## 9. dlfix の取り直しと差し替えた後の集計 (2026-12-03、`python summ.py` → `summ_after.txt`)

- 取り直し 78 回 (13 問 × 1T/4T × 3 設定、GGo5 の台、de61ce3414 + 9b093a6aa = ver `cur-2dcc12a28f`、v021 は 0.2.1) がそろった。途中でコンテナの再起動が 1 回あり、
  そのとき解いていた 1 回は捨てて回し直した (run_retake_dlfix.out)。誤答 0、crash 0。
- 元の行と状態・目的値・時間 (60 秒超) が変わった回 (左が元、右が取り直し。目的値は最小化の向き):
  - academictimetablesmall 4T (時間切れの暫定解): def 1640 → 2638、cand 239 → 1871、v021 1679 → 460 (v021 は同じ版で台だけ違う → 揺れが大きい問題)
  - lectsched-5-obj 4T: 3 設定とも暫定解あり (30〜32) で元とほぼ同じ (元の 600 秒の回にも解はあった。Gm3w の解なしは 60 秒の回)
  - supportcase33 1T: def 453 → 351 秒、cand 370 → 269 秒 (どちらも最適)。seymour1 v021_t1 319 → 249 秒、physiciansched6-2 v021_t4 96 → 20 秒 (台の違い)
  - supportcase12 (時間切れ): 暫定解の値が小さく動いた (def_t1 -7294 → -7321 など)
  - ほかは同じ。
- 差し替えた後の比 (240 問、[95%]) と差し替えの前との差: 1T def/v021 0.966 [0.929, 1.006] (前 0.968)、1T cand/v021 0.977 (0.979)、1T cand/def 1.011 (1.012)、
  4T def/v021 1.029 [0.985, 1.075] (1.024)、M 186 問は 1.058 [1.005, 1.112] (前 1.051 [0.997, 1.107]、区間が 1 を外れた)、4T cand/v021 1.017 (1.010)、
  4T cand/def 0.988 (0.986)。解けた数は前と同じ。
