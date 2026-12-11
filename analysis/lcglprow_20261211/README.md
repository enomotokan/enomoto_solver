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
