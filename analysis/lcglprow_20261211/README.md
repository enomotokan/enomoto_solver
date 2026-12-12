# LCGLPROW: 根の LP の下界を LCG に 1 本の行で渡す (RCROW の文字、2026-12-11、GATE = JhRi)

親 (HEAD5) の依頼 (利用者の承認)。依頼の行 (z_LP + Σ rc_j (x_j − x*_j) ≤ U を LCG の線形の伝播に入れ、打ち切り値で右辺を締める) は、
既存の試作 `ENOMOTO_MIP_RCROW` (既定は切、src/mip/rcrow.rs、analysis/rcrow_20261208) とほぼ同じだった。親と相談し、新しい印は作らず
(案 B)、RCROW に文字を足して今の先端で前からの形と並べて測る。

## 1. RCROW の中身 (前から)

- 行: LP の双対 y と d = c − Aᵀy から Σ d_j x_j ≤ U − Σ y_i b_i。境界の双対は d に残すので局所の境界に頼らない。LP に局所のカットや
  問題の外の列があれば作らない。数値は誤差の見積もりを右辺の余裕に足し、2 の冪で整数に丸める (`rcrow::build`)。
- 右辺は (係数, σ, base) で持ち、LCG が区切りの頭で今の打ち切り値に締め直す (`LinPool::retarget`)。knowstore の K3 の形と同じ。
- 入れ先: LCGTHREAD (`Shared.rc_in`) と、1 スレッドの 0 番の LCG (LCGBANK・ROOTLCG、`lcgshare_feed`)。伝播と説明は LINLEARN の溜め。
- 取る元: 根の LP (カットの前と後) と、打ち切り値で刈ったノードの LP。デバッグ解の検算 `linlearn::check_ext` (`ENOMOTO_MIP_LINLEARN_CHECK`)。

## 2. 足した文字 (`ENOMOTO_MIP_RCROW` の値、どの値でも行は作る)

- `r`: 根の LP の行だけ (打ち切り値で刈ったノードの LP からは作らない)。
- `e`: 木の最初の根のノード (深さ 0) の LP からも作る。根の終わりの固定 (被約費用の固定・ROOTLPP など) が入った後の LP。
  ROOTLPP は今の既定では切なので、既定の上では「根の終わりの固定の後」の意味になる。
- 腕: def (既定)、rc (`RCROW=1`、前からの形)、rcre (`RCROW=re`、依頼の形: 根の LP だけ + 根の終わりの後の取り替え)。

## 3. 計測

- l: lcgproof 19 問、1T・4T、種 1・2、300 秒。s: lcg_20261202 の 30 節の 10 問、1T、種 1・2、300 秒。p: P58、1T・4T、種 1〜3、60 秒。
- `python analysis/lcglprow_20261211/plan.py 4` → `shards.json` (見積り計 23 時間、各約 5.9 時間)。計測は `python analysis/lcglprow_20261211/run.py K`
  を `OPENBLAS_NUM_THREADS=1` を付けて回す (HEAD5 の 12-11 の注意: numpy の OpenBLAS の待ちのスレッドが 4T でソルバーと芯を取り合う)
  (結果 `res_sK.jsonl`、行の数え `result.ext` = LINLEARN_EXT: 入れた行・矛盾・締め・締め直し)。

## 4. 分担と各台の手順

- **BUILD = 9346eb1c9** (5cfa6e3c4 の文字を含む先端)。run.py が src の差を確かめ、違えば止まる。highspy 1.16.1。

| 分担 | 台 |
|---|---|
| 0 | GATE (JhRi) |
| 1 | GATE (JhRi、作業木 /home/user/es_hynormw。FMc3 に頼んだが始まらず、HEAD5 と相談して引き取った) |
| 2 | GATE (同上、Fs6Z から) |
| 3 | GATE (同上、GMNf から) |

```bash
# 1. ほかの計測・fuzz・ビルドが動いていないこと (ps aux | grep -E "run.py|run.sh|fuzz|cargo|maturin") を確かめる
# 2. highspy の版: python -c "import importlib.metadata as m; print(m.version('highspy'))" → 1.16.1 (違えば pip install highspy==1.16.1)
# 3. 作業木を作り BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_lcglprow FETCH_HEAD     # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_lcglprow
git checkout 9346eb1c9 -- src python Cargo.toml Cargo.lock pyproject.toml
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache
# 4. ビルドと確かめ (PyPI からは入れない)
env -u RUSTFLAGS -u CARGO_TARGET_DIR maturin build --release && pip install -q --force-reinstall --no-deps $(ls -t target/wheels/*.whl | head -1)
python analysis/protoscreen_20261124/check_default.py           # 「全部一致」(基準は版のときのもの: git checkout 9346eb1c9 -- analysis/protoscreen_20261124/。
#    版の後の ROOTLPP・LCGBANK の既定化で ref_default.json が書き直されたため)
# 5. 計測 (run_in_background、timeout 7200000。上限で止まったら同じコマンドで続きから。計測の間はビルドしない)
OPENBLAS_NUM_THREADS=1 python analysis/lcglprow_20261211/run.py K
# 6. 終わったら結果を本の作業場へ写して commit・push
cp analysis/lcglprow_20261211/res_sK.jsonl /home/user/enomoto_solver/analysis/lcglprow_20261211/
cd /home/user/enomoto_solver && git add -f analysis/lcglprow_20261211/res_sK.jsonl && git commit -m "lcglprow: 分担 K の結果" && bash scripts/push_checked.sh ccr-1beed81b-ex0uhq analysis/lcglprow_20261211/res_sK.jsonl
```

## 5. 結果 (4 分担 1320 行、`python analysis/lcglprow_20261211/summ.py`)

落ちた回 0、食い違い 0 (最適値の違い・最適と実行不能の衝突なし)。実行不能の 24 行は bnatt500 (1T) と neos859080 (4T) で、どれも 3 つの腕がそろって
実行不能 (どちらも MIPLIB で実行不能の問題)。LINLEARN_EXT の bad は全部 0。比は def に対する時間の幾何平均 (ずらし 1 秒) と 95% 区間。

| 組 | 回 | rc (`RCROW=1`) | rcre (`RCROW=re`) | 解けた def / rc / rcre |
|---|---|---|---|---|
| lcgproof 1T 300 秒 | 38 | 0.994 [0.979, 1.009] | 0.991 [0.971, 1.012] | 24 / 24 / 24 |
| lcgproof 4T 300 秒 | 38 | 1.024 [0.967, 1.085] | 0.990 [0.944, 1.037] | 30 / 29 / 30 |
| P58 1T 60 秒 | 172 | 1.010 [0.994, 1.025] | 1.003 [0.996, 1.011] | 129 / 129 / 128 |
| P58 4T 60 秒 | 174 | 1.023 [0.994, 1.052] | 1.010 [0.983, 1.038] | 144 / 144 / 144 |
| §30 の 10 問 1T 300 秒 | 18 | 1.012 [0.929, 1.102] | 0.978 [0.894, 1.069] | 1 / 2 / 2 |

外の行の働き (LINLEARN_EXT の和):

| 組 | rc: 入れた行 / 矛盾 / 締め | rcre: 入れた行 / 矛盾 / 締め |
|---|---|---|
| lcgproof 1T | 123246 / 495 / 13870 | 30 / 236 / 12556 |
| lcgproof 4T | 218607 / 5721 / 2676701 | 94 / 970 / 534920 |
| P58 1T | 35889 / 1008 / 55745 | 96 / 263 / 810558 |
| P58 4T | 140060 / 32959 / 30987790 | 533 / 8608 / 35383212 |
| §30 1T | 1330 / 10 / 10273 | 9 / 0 / 0 |

- rcre は行の数が rc の 1/1000 ほど (根の LP の数本と、根の終わりの後の 1 本) なのに、締めの数は同じ桁で、P58 では rc より多い。
  打ち切り値で刈ったノードから作る多くの行 (rc) は、締めの大半を担っていない。
- 速さはどの組も区間が 1 をまたぐ。rc は 4T でやや遅い向き (lcgproof 1.024・P58 1.023。行が多く、伝播の手間が増える)。rcre は 1T でも 4T でも
  ほぼ 1 で、良くも悪くもない。§30 の 10 問は 18 回しかなく、解けたのは def 1・rc 2・rcre 2 (neos-3627168-kasai の種による振れ)。
- 見立て: 根の LP の下界を 1 本の行で LCG に渡すこと (依頼の形 rcre) は正しく働き、締めにはよく使われるが、時間に効くほどではない。
  既定にする根拠はない (判断は利用者)。rc (前からの形) より rcre のほうが手間が少なく、残すなら rcre の形。

## 6. 既定化 (2026-12-12、利用者の判断・HEAD5 の依頼)

5 節の計測で中立 (lcgproof 1T 0.991・4T 0.990、P58 1T 1.003・4T 1.010) だったので、rcre の形を既定にした。
`ENOMOTO_MIP_RCROW` が未設定なら `re` (根の LP だけ + 根の終わりの後の取り替え)、`0`・`off`・空なら前の形 (切)。`1` などの値はこれまでどおり (src/mip/rcrow.rs の `val`)。

- check_default (`def_check_default.out`): mik-250-20-75-4 のノード数が 20585 → 19437 に変わった (目的値は同じ。2 回解いて同じ) ので
  analysis/protoscreen_20261124/ref_default.json を取り直した。`ENOMOTO_MIP_RCROW=0` を引数で渡すと前の基準と全部一致。
- fuzz の一式 1T・4T (`def_fuzz.out`): smallcoef の BAD 1T 129・4T 133 (既定化の前 129・132、4T のゆれの範囲。中身は
  analysis/smallcoef_20261211/README.md 8 節の分類)。他はすべて bad 0。
- P58 1T 60 秒の決定性 (`def_det_rc.jsonl`、`det.py rc m2`: 新 2 回 + 前 1 回): 時間切れでない 46 問は 2 回でノード数・目的値・状態が
  すべて一致 (30n20b8 も今回は一致)。違ったのは時間切れの 12 問のノード数だけ。両方最適の 43 問で新 / 前の時間の幾何平均 0.983 (ずらし 1 秒)。
- PRELCG の `H` を外す既定化 (analysis/noh_20261212) を merge した版 (`def_check_default_merged.out`): markshare_4_0 のノード数も 365903 → 342452
  (目的値 1 で同じ。2 回解いて同じ) に変わったので基準をもう一度取り直した。この版で `ENOMOTO_MIP_RCROW=0` なら mik 20585・markshare 365903 で、
  RCROW を既定にする前の基準と一致する (2 つの既定化が重なって markshare の探索が変わる)。
- cargo test: push_checked で通過。
