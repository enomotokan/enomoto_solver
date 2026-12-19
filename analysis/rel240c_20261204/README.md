# rel240c: 今の既定を 240 問で PyPI 0.2.1 と比べ直す (2026-12-04)

親 (HEAD5) の依頼 (利用者の依頼)。rel240b (analysis/rel240b_20261203) と同じ形で、240 問・種 1・{1T, 4T}・600 秒。取りまとめ: J4XT。

## 1. 版と設定

- **BUILD = 3ebfad861** (全分担で同じ。run.py が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる)。
  次の 3 つの既定化が入った先端 (git log と docs/improvement_history.md で確かめた):
  - LCGBANK=pi (Gm3w、3ebfad861)
  - LSBOOST=od (EwwjY、fe051d7f7)
  - FEAS_EARLY_SPLIT を既定から外す (H7if、08fbdf3a0。BG_DETERM_WAITCUT・PROBE_SEQ・CUTSEL_PROBE_WORK の既定化も同じ節)
  rel240b の BUILD (d19f4afa3) の後に入った既定化 (candp2 の all など、docs/improvement_history.md の 2026-12-03〜04 の節) も含む。
- BUILD で cargo test 460 通過、check_default 6 問一致 (J4XT の台。qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)。

| 名前 | 中身 |
|---|---|
| `v021_t1`・`v021_t4` | PyPI の enomoto-solver 0.2.1 の既定 (`<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない) |
| `def_t1`・`def_t4` | BUILD の既定 |

## 2. 分担と手順

`plan.py 12` → `shards.json` (960 回、見積り各 8.9 時間、分担 8 は遅い台 GGo5 用に 7.1 時間): 同じ問題の 4 回は同じ分担で続けて回す。
見積りは rel240b の実時間なので、ほぼそのとおりかかる見込み。

| 分担 | 台 |
|---|---|
| 0 | J4XT |
| 1 | FVbj |
| 2 | Fd1i |
| 3 | FnawU |
| 4 | FKBv |
| 5 | GZRx |
| 6 | GcYE |
| 7 | FMjE |
| 8 | GGo5 |
| 9 | Hwbw |
| 10 | HNG2 |
| 11 | Gzru |

各台 (分担 K) の手順 (rel240b の README 3 節と同じ。版と check_default の値だけ違う):
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木 (worktree) を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_rel240c FETCH_HEAD     # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_rel240c
git checkout 3ebfad861 -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat 3ebfad861 -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache     # 問題のファイルを使い回す (なければ自動で取る。fetch は最後の ENDATA を確かめる)
# 3. ビルドと確かめ
pip install -e .                                               # (か maturin develop --release)
python -c "import highspy" || pip install highspy==1.15.1
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」(qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)
# 4. PyPI 0.2.1 を別の venv に入れる (PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
sh scripts/setup_pypi.sh 0.2.1 /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # → .v021env、最後に「v021 0.2.1 …」
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/rel240c_20261204/run.py K         # → analysis/rel240c_20261204/res_sK.jsonl (作業木の中)
python analysis/rel240c_20261204/prog.py                       # 進み
```
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み (区切りごと): 本体のチェックアウトに写して `git add -f` で commit し、fetch + merge の後 push する (rebase・force-push はしない)。
- 台の再起動で機械が変わることがある (行の cpu 欄)。同じ問題の回が 2 台に分かれたら、その問題だけ `--retake=印` で取り直す (rel240b の分担 10)。

## 3. 集計

`python analysis/rel240c_20261204/summ.py`: rel240b の summ.py と同じ形 (比 (ずらし 10 秒、600 秒)、解けた数、v021 だけ・def だけ、
1.25 倍超の遅れ、時間切れの問題の主ギャップと PI、600 秒の越え、誤答、成分分解の疑いの回を PI から外す)。
対は def/v021 と、def/prevdef (prevdef = rel240b の def、前の既定 d19f4afa3。台は違うので揺れを含む)。

## 4. 結果 (12 分担がそろった、2026-12-05 09:30 UTC)

行 960 (240 問 × {v021, def} × {1T, 4T} の全部)。取り直し 4 行: neos-2746589-doon の 4 回 (`--retake=doon0`)。
分担 0 の台の再起動で、1T の 2 回 (2.30 GHz) と 4T の 2 回 (2.10 GHz) が別の機械に分かれたため。4 回とも時間切れで、集計は変わらない。
分担 0 は再起動の前後で機械が変わっている (2.30 → 2.10 GHz)。同じ問題の 4 回は、doon の取り直しのあと、どの問題も同じ機械にそろっている。
集計は `summ.txt` (summ.py、ずらし 10 秒・600 秒)。

- **誤答 0**。
- crash・killed 5 回。どれも v021 で、**def は 0**:
  - neos-3402454-bohle v021_t4 が -9。メモリ不足で、1 回だけ (分担 3 が同じ区切りで終わったので、2 回目は回っていない)。
  - bohle v021_t1 と neos-5114902-kasavu v021 の 2 回は、上限 + 300 秒で打ち切り。
  - rail02 v021_t4 は -9 が 2 回。
  - bohle は rel240b では def も落ちていたが、今回の def は 1T・4T とも時間切れで正常に終わった。
- DEPEQ の秒は今回は測っていない (depeq_scan は回していない)。表の「DEPEQ ≥ 30 秒を除く」行は 240 問全部と同じになる。
- 成分分解の疑いの 9 回は PI から外した。どれも prevdef (rel240b) の行。v021 は MIP-INC の履歴がないので、def/v021 の PI は出ない。
- 600 秒の越え: def の最大は savsched1 1T の +5.2 秒 (rel240b の def は +14.0 秒)、ほかは +1.5 秒以下。v021 の最大は +43.3 秒 (neos-5049753-cuanza)。

### def / v021 (1 より小さければ def が速い)

| スレッド | 集合 | 比 [95% 区間] | 解けた数 v021 → def | v021 だけ / def だけ | 1.25 倍超の遅れ / 0.8 倍未満 | 時間切れの問題の主ギャップ v021 → def (def 勝ち / 負け) |
|---|---|---|---|---|---|---|
| 1T | 240 問 | 0.944 [0.884, 1.008] | 85 → 96 | 6 / 17 | 20 / 30 | 0.3332 → 0.3299 (49 / 35) |
| 1T | M 186 問 | 0.965 [0.895, 1.040] | 77 → 86 | 6 / 15 | 19 / 23 | 0.2365 → 0.2486 (37 / 27) |
| 4T | 240 問 | 0.959 [0.904, 1.018] | 114 → 117 | 6 / 9 | 25 / 33 | 0.2911 → 0.2661 (44 / 31) |
| 4T | M 186 問 | 0.973 [0.905, 1.045] | 103 → 106 | 5 / 8 | 22 / 26 | 0.1963 → 0.1881 (30 / 21) |

- rel240b の new_def/v021 (1T 0.983・4T 1.012) よりよくなった。区間は 1 をわずかにまたぐ。
- v021 だけ解けた問題:
  - 1T: fhnw-binpack4-4 (下)、gmu-35-40、mas74、neos-3627168-kasai、pg5_34、rocI-4-11。
  - 4T: gen-ip054、kasai、neos-4413714-turia、nexp-150-20-8-5、rocII-5-11、supportcase40。
- def だけ解けた問題:
  - 1T: bnatt400 (23.6 秒)、ex10、neos-3046615-murg (63.3 秒)、lectsched-5-obj、bnatt500 (infeasible) ほか 17 問。
  - 4T: murg (13.2 秒)、wachplan、neos-5052403-cygnet、csched008、net12 ほか 9 問。
- 大きく遅れた問題:
  - 1T: fhnw-binpack4-4 14.0 倍、kasai 5.6 倍、neos-3004026-krka 5.4 倍 (0.6 → 47.5 秒)、neos-911970 3.4 倍、timtab1 2.8 倍。
  - 4T: kasai 11.4 倍、krka 6.3 倍、neos-1456979 5.3 倍 (97.6 → 564.5 秒)、tbfp-network 3.0 倍。
- def が解なしで v021 に解がある組: csched008 1T、rd-rplusc-21 1T、neos-3656078-kumeu 4T (rel240b の 5 組とは別の問題)。

### def / prevdef (prevdef = rel240b の def、d19f4afa3。台が違うので揺れを含む)

| スレッド | 集合 | 比 [95% 区間] | 解けた数 prevdef → def | prevdef だけ / def だけ | 1.25 倍超の遅れ / 0.8 倍未満 | 主ギャップ prevdef → def (勝ち / 負け) | PI prevdef → def (勝ち / 負け) |
|---|---|---|---|---|---|---|---|
| 1T | 240 問 | 0.955 [0.902, 1.012] | 96 → 96 | 9 / 9 | 19 / 29 | 0.3193 → 0.3291 (46 / 29) | 0.4011 → 0.4119 (59 / 40) |
| 1T | M 186 問 | 0.952 [0.887, 1.022] | 85 → 86 | 7 / 8 | 16 / 26 | 0.2392 → 0.2512 (36 / 22) | 0.3017 → 0.3247 (38 / 35) |
| 4T | 240 問 | **0.937 [0.891, 0.985]** | 112 → 117 | 2 / 7 | 18 / 30 | 0.2669 → 0.2578 (43 / 31) | 0.3584 → 0.3398 (57 / 35) |
| 4T | M 186 問 | **0.928 [0.871, 0.988]** | 101 → 106 | 2 / 7 | 17 / 24 | 0.1895 → 0.1815 (30 / 19) | 0.2505 → 0.2462 (36 / 28) |

- 4T は区間が 1 を下回る (約 6% 速い、解けた数 +5)。def だけ解けた問題: CMS750_4・gen-ip002・gmu-35-50・lectsched-5-obj・murg・tbfp-network・bnatt500。
- 1T は解けた数が同じ (9 問ずつ入れ替わり)。
  - 時間切れの問題の主ギャップと PI の平均は、少し悪い。ただし勝ち負けの数では def が多い。
  - def だけ解けた問題: bnatt400・bnatt500・comp07-2idx・lectsched-5-obj・murg・neos-631710・rail507・wachplan・chromaticindex1024-7。
  - prevdef だけ解けた問題: fhnw-binpack4-4・triptim1 (230.8 秒)・neos-933966 (324.9 秒)・gmu-35-40・mas74・mushroom-best・pg5_34・rocI-4-11・neos-4413714-turia。
- **目立つ後退** (前の既定より大きく遅い。今回の 3 つの既定化のどれかが原因とみられる。原因はまだ調べていない):
  - fhnw-binpack4-4 1T: 実行不能の証明が 11.2 秒 → 時間切れ (v021 は 33.5 秒。def の 4T は 39.5 秒で証明する)。
  - neos-3004026-krka: 1T 0.6 → 47.5 秒、4T 0.3 → 54.3 秒。
  - fhnw-binpack4-48: 1T 0.2 → 7.2 秒。
  - timtab1 1T 2.3 倍、glass4 1T 2.1 倍、netdiversion 4T 2.4 倍、traininstance6 4T 2.3 倍。
- 目立つ前進:
  - bnatt400 1T: 23.6 秒 (前は時間切れ)。
  - murg: 1T 63.3 秒・4T 13.2 秒 (前はどちらも時間切れ。rel240b の sms=p で解けた問題が、既定で解ける)。
  - CMS750_4 4T: 168.3 秒 (前は時間切れ)。
