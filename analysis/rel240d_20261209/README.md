# rel240d: 統合の一区切りで回す 240 問の比べ直し (準備、2026-12-09)

親 (HEAD5) の依頼。統合が一区切りついた時点で、今の既定を PyPI 0.2.1・HiGHS・SCIP と 240 問で比べ直す。
LCG を全部切った腕 (アブレーション) も並べる。**ここでは台本と分担表を用意し、全腕が動くことを短い試しで確かめただけ。本番はまだ回していない。**

## 1. 腕と条件

- 問題: MIPLIB 240 問 (`problems.json` = analysis/rel240c_20261204 のもの)。種 1、上限 600 秒、1T・4T。
- 腕 (`cfg.py`。名前が _t1 なら 1 スレッド、_t4 なら 4 スレッド):

| 腕 | 中身 | スレッド |
|---|---|---|
| `def` | BUILD の既定 (環境変数なし) | 1T・4T |
| `nolcg` | BUILD の既定から LCG 関係の印を全部切った形 (1.1 節) | 1T・4T |
| `v021` | PyPI の enomoto-solver 0.2.1 の既定。別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの (PyPI からは入れない。rel240c と同じ) | 1T・4T |
| `highs` | HiGHS 1.16.1 (highspy)。`run_miplib_benchmark.py --worker-highs`: threads、`mip_rel_gap = 0`、parallel は既定の choose (1.16 では 4T で木が複数スレッド、1.2 節) | 1T・4T |
| `scip` | SCIP 10.0.2 (pyscipopt 6.3.0、SoPlex 同梱)。`--worker-scip`: 逐次、`limits/gap = 0`、`randomization/randomseedshift = 種` | 1T だけ |

- HiGHS・SCIP の設定は analysis/vshighs_20261117・analysis/vsscip_20261117 (gap240 が使った結果) と同じ worker・同じ値。
  - HiGHS の threads は 1T なら 1、4T なら 4。`ENOMOTO_BENCH_HIGHS_PARALLEL` は付けない (parallel は既定の choose)。
    1.16 では choose で 4T の木が複数スレッドになるので、4T の HiGHS は vshighs (1.15.1、木は 1 本) とは条件が違う (1.2 節)。
  - SCIP は既定で逐次なので 1T だけ。vsscip と同じく、当方の 1T と比べる。
- 1 問あたり 9 回 (1T 5 腕 + 4T 4 腕)、計 2160 回。nolcg を外すなら `plan.py K --no-nolcg` で 1680 回。

### 1.1 nolcg の印

`cfg.NOLCG` = `LCGTHREAD=0`・`LCGBANK=0`・`LCGBANK_FIX=0`・`LCGCONT=0`・`LINLEARN=0`。

コードを読んで決めた (ビルドなし)。読み方の決まりは src/lib.rs。`env_def!` は `0`・`off` で切、`env_str!` は呼ぶ側の書き方で決まる。

- **既定で動く LCG の入口は 2 つ**。探索役 (Engine) を作る道のうち、既定で入っているのはこの 2 つだけ:
  - `LCGTHREAD` (既定 `efizo`): 2 スレッド以上の外側の求解で、LCG の専用スレッドを立てる (lcgthread.rs:83-93)。
  - `LCGBANK` (既定 `pieqo`): 1 スレッドの木の取り分の LCG (hybrid.rs:187-197)。専用スレッドが立たないとき (メモリ不足など) は 4T でもこちらに戻る (solver.rs:25500-25504)。
  - 前例: analysis/lcgproof_20261207/plan.py の `nolcg` もこの 2 つだけを `0` にしている。
- **既定で入っている子の印** (親を切れば働かない。念のため明示して切る):
  - `LCGBANK_FIX` (既定 `ac`、LCGBANK の中だけ)。
  - `LCGCONT` (既定 5) と `LINLEARN` (既定 `1cdrg`): Engine の中だけ。`LINLEARN` は空文字では入ったままなので `0` を置く。
- **切らないもの**:
  - `LCGTBL`: 木の衝突の溜めの印付きの伝播でも読まれる (conflict_pool.rs:1227・1451、既定の `LIT_EXPLAIN=sig`)。`0` にすると LCG と関係ない木の動きまで変わる。
  - `DET1T` の `k`・`DLSTRICT` の `l`・`PARKWAIT`: LCG の部分は親を切れば働かない。印にはほかの部品も含まれる。
  - `KNOW`・`KNOWGUARD`・`CLOSESTOP`・`LIT_EXPLAIN`: LCG 専用ではなく、木全体の仕組み。
- **既定で切の印** (`PRELCG`・`LCG2`・`LCGF`・`HYBRID`・`CORE`・`CUBE` など): 置かない。`0` を置くと入るものがある (`LCG2`・`LCGF`・診断の印の多く)。
  run.py は `ENOMOTO_` の環境変数を全部外してから腕の印を足すので、未設定になる。
- **未確認**:
  - `LCGBANK=0` では、hy_metrics_on による退化度などの数え (solver.rs:16779・21326・24756) も止まる。数えるだけで道筋は変えないと見ている。

### 1.2 HiGHS を 1.16.1 にそろえた (2026-12-10、HEAD5 の依頼・利用者の承認)

- 理由: 1.15.1 には前処理の誤りがある (fuzz_domcol 種 2880 で 5.959 を Optimal と返す。1.16.1 では正しく 5.6298)。
  リリースノートでも 1.16.0・1.16.1 に MIP の正しさの直しが多い (「誤った infeasible」「最適でない解を optimal」の直し、カット・衝突解析・前処理など)。
- 1.16 での並列の扱い (HiGHS のリリースノート v1.16.0 "Parallelism"):
  - 「1.15 で入った並列の MIP ソルバーが既定で有効になった。`parallel` を "off" にしない限り、分枝限定の木を複数のスレッドで探す」。
    なので worker の設定 (threads、parallel は既定の choose) のままで、**4T の HiGHS は木を 4 スレッドで探す** (1.15.1 では 1 本だった)。
    1T は threads = 1 なので逐次のまま。
  - 「HiGHS は動ける物理コアごとに 1 スレッドを使う (OS の affinity mask を守る)」。worker は threads を明示するので上限は 1 か 4。
    4T で実際に何本になるかを `ENOMOTO_BENCH_HIGHS_LOG=1` で 1 問を 4T で解いてログで見た (下)。台の物理コアが 4 より少なければ本数が減りうる。
    - 確かめた (2026-12-10、HEAD5 の台。`lscpu` は 4 vCPU・Socket 1・Core(s) per socket 4・Thread(s) per core 1 で、計測の台と同じ):
      highspy 1.16.1 で threads = 4 の MIP のログは
      `Running HiGHS 1.16.1 (git hash: ae2dc9e)`、
      `Thread count: 4 available cores, 4 logical processors, using up to 4 workers across 4 threads.`。
      **4T は 4 本で回る。** (Gm3w の台では highspy 1.16.1 を入れることが許可されず、HEAD5 の台で確かめた。)
  - `threads`・`parallel`・`time_limit` は 1.16.1 でもあり、意味は同じ (`parallel` は choose (既定)・on・off、`threads` は 0 で自動)。
    `mip_rel_gap` はリリースノートに改名・削除の記述なし (読んだ範囲。オプションの一覧の頁は読めていない)。
- 4T の HiGHS の値は、vshighs_20261117・rel240c (1.15.1、木 1 本) と比べられない。1T の HiGHS も版の違い (誤りの直し・速さ) がある。
- `ENOMOTO_BENCH_HIGHS_PARALLEL=off` を付ければ 4T でも木は 1 本になる (1.15.1 の 4T に近い形。腕として要るなら cfg.py に足す)。

## 2. 手順

1. **BUILD を決める**: 統合が一区切りついた先端のコミットを `cfg.py` の `BUILD` に書き (40 桁)、`plan.py K` で `shards.json` を作ってコミット・push する。
   BUILD で cargo test・`analysis/protoscreen_20261124/check_default.py` が通っていること。
2. 各台 (分担 K) で (rel240c の README 2 節と同じ。版・印だけ違う):
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_rel240d FETCH_HEAD     # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_rel240d
git checkout <BUILD> -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat <BUILD> -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache
# 3. ビルドと確かめ
pip install -e .
pip install highspy==1.16.1                                    # 比較先の HiGHS をそろえる (enomoto-solver ではないので PyPI から入れてよい)
python -c "import highspy, importlib.metadata as m; print(m.version('highspy'))"          # 1.16.1
python -c "import pyscipopt as s; m = s.Model(); print(s.__version__, m.getMajorVersion(), m.getMinorVersion(), m.getTechVersion())"   # 6.3.0 10 0 2
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」
#   注意 (12-11): BUILD b50c32e2b では mik-250-20-75-4 の 6931 ノードが正しい。先端の check_default.py は mik の基準を 6173 に
#   更新しているので「違う」と出るが、ほかが一致し mik が 6931 なら BUILD どおりで回してよい。
#   また、先端を checkout してから BUILD の src を戻すと、BUILD にない blocklns.rs・rowfold.rs・sublcg.rs が src に残る。
#   これらは消してから入れる (git status で src に未追跡が無いことを確かめる)。
# 4. PyPI 0.2.1 を別の venv に入れる (PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
python3 -m venv --system-site-packages .v021env && .v021env/bin/pip install --no-index /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
#   --system-site-packages: 0.2.1 の worker (enomoto_solver.benchmark_highs) は import highspy をするので、system の highspy 1.16.1 を見せる
#   (venv の enomoto_solver 0.2.1 が system の今の版より先に読まれる。run.py が e.__file__ に .v021env があるかを確かめる)。
#   scripts/setup_pypi.sh 0.2.1 <wheel> でもよい (こちらは venv に highspy==1.16.1 を PyPI から入れる)
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/rel240d_20261209/run.py K         # → analysis/rel240d_20261209/res_sK.jsonl (作業木の中)
```
- run.py は始めに、入っている enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が BUILD と同じか (道は `:/src` の形)、
  0.2.1 の venv・highspy 1.16.1・pyscipopt 6.3.0 / SCIP 10.0.2 かを確かめ、違えば止まる。
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み・台の再起動・取り直し (`--retake=印`)・手伝い (`takeover.json`、`--tail`) は rel240c と同じ。
  手伝いは、渡された回を問題の組ごとに終わりから逆順に回す。

## 3. 見積りと台の数

`plan.py K` の見積り (速さ 1 の機械、1 問の 9 回を 1 組として LPT で詰める):

| 腕 | 見積り (時間) | 見積りの出どころ (問題の数、残りは 630 秒) |
|---|---:|---|
| def_t1・nolcg_t1 | 26.9 ずつ | rel240c の def_t1 (240) |
| def_t4・nolcg_t4 | 23.8 ずつ | rel240c の def_t4 (240) |
| v021_t1 / v021_t4 | 28.4 / 24.4 | rel240c の v021 (240) |
| highs_t1 / highs_t4 | 29.8 / 30.2 | highs_t4: vshighs (186)。highs_t1: losses_20261123 (42)、ほかは highs_t4 の値 |
| scip_t1 | 30.8 | vsscip (186) |
| **計** | **245.0** (2160 回) | nolcg を外すと 194.3 (1680 回) |

- 台の数と 1 台あたりの時間 (速さ 1 の機械。2 時間の上限ごとに回し直す手間は入れていない):

| 台の数 | 9 腕 (2160 回) | nolcg なし (1680 回) |
|---:|---:|---:|
| 12 | 20.4 時間 | 16.2 時間 |
| 16 | 15.3 時間 | 12.1 時間 |
| 20 | 12.3 時間 | 9.7 時間 |
| 24 | 10.2 時間 | 8.1 時間 |

- rel240c (4 腕、960 回) は 12 台で 1 台約 9 時間だった。今回はその約 2.3 倍。
- HiGHS・SCIP は 54 問 (Mittelmann 以外) の実時間が分からず 630 秒で見積もった。解ける問題があれば実際は短くなる。
- rel240c の def の見積りは前の版 (3ebfad861) の値。今の既定はそれより速い問題が多いので、少し多めの見積り。

## 4. 試し (版 2e707e01c、2026-12-09)

`shards_try.json` (3 問 × 9 腕、上限 20 秒) → `res_try.jsonl`。markshare_4_0・neos8・bnatt500、1 台 (この台、Gzru)。

- 全 9 腕が動き、行の `ver` は腕ごとに `cur-2e707e01c`・`pypi-0.2.1`・`highspy-1.15.1`・`pyscipopt-6.3.0-scip-10.0.2` になった。
- 版の確かめは通った (今の版・0.2.1 の venv・highspy・pyscipopt / SCIP)。
- 最初の試しでは、v021 が 6 回とも crash した。
  - 原因: 0.2.1 の worker が `import highspy` をするのに、venv に highspy がなかった。
  - 直し: venv を `--system-site-packages` で作り直した (2 節の 4)。
- nolcg で LCG が止まることを確かめた: neos8 を `ENOMOTO_MIP_LOG=1` で回すと、LCG を含む行は def では 1T 3 行・4T 5 行、nolcg では 1T・4T とも 0 行。
- 結果の値 (20 秒): neos8 は全腕で最適 (def 1T 7.6 秒・nolcg 6.7・v021 6.7・HiGHS 4.4・SCIP 2.3 秒)。markshare_4_0 は当方 3 腕だけが解く。bnatt500 は全腕が上限。

## 5. 本番の版と分担 (2026-12-11、J2UA が取りまとめ。HEAD5 の依頼、利用者の指示「240 問の HiGHS・SCIP との計測を開始」)

- **BUILD = b50c32e2b2d1f9d51cad8e2a53ad3f48b50576be** (2026-12-11 07:57 UTC の枝の先端)。
  - cargo test 514 通過 (scripts/push_checked.sh の中で)。
  - check_default 全部一致 (air03 0・neos8 0・exp-1-500-5-5 5・qnet1 5・mik-250-20-75-4 6931・markshare_4_0 365903 ノード。12-10 に取り直した基準)。
- 入っている既定化 (docs/improvement_history.md の 12-10 の節。12-11 の節はまだない):
  - `ORBGRP=m`: 群の構造から完全オービトープを見つける。
  - `LCGTHREAD` の既定を `efizo` → `efizow` にした (0 番のスレッドの成果の勘定)。
  - `CONFBUMP=b`: 衝突の点数の上げ幅を説明の長さで割る。
  - 根の周り: `PRELCG=APQJUK`・`ROOTLCG=lo` (FcsJ、cb5b30442)。`ROOTRESTART2`・`ROOTLPP` は保留で入っていない。
  - HIGHSFIX の 2 組目 (HNG2 の誤答の直し、56f7d1301 ほか) も入っている。
  - **入っていない**: `ROOTLPP=twx` と `LCGBANK=pieqo6R` の既定化 (BUILD の後に FcsJ・FinV が push する予定。HEAD5 の確かめ)。
- **nolcg の印を 2 つ足した**: `PRELCG=0`・`ROOTLCG=0`。
  - 12-10 に既定に入った根の周りの LCG で、どちらも `=0` で前の形に戻る。
  - 1.1 節を書いた 12-09 には既定で切だったので、一覧になかった。
  - 「LCG 関係の印を全部切った形」にするため足した (cfg.NOLCG は 7 個)。
  - HEAD5 の確かめ済み。
- **`OPENBLAS_NUM_THREADS=1`** を run.py が全腕に付ける (HEAD5 の指示)。
- 分担: `plan.py 16` → `shards.json` (16 分担、2160 回、各 15.3 時間の見積り)。
  - 手の空いた台から順に K を渡す。1 台が 2 分担を続けて回すこともある。
  - 台と K の対応は 6 節に書く。
- 決まり:
  - 計測中はビルドしない。push は `scripts/push_checked.sh`。
  - 2 時間の上限で止まったら、同じ版・同じコマンドで続きから回す (`timeout 6900` の形、承認は要らない)。
  - crash・答えの食い違い (最適値の不一致・実行不能の取り違え) は、その時点で HEAD5 と取りまとめ (J2UA) に知らせる。
    比べ先の誤りは、元の問題に代入して確かめ、REFBAD として分ける。

## 6. 台と分担 (取りまとめが書き足す)

| K | 台 | 始め | 終わり |
|---|---|---|---|
| 0 | J2UA (session_01HrNYnJ2UAoWWS6XbXY5bS1) | 12-11 08:00 | 12-12 00:35 (135 行、crash 0、cpu 欄は 1 種) |
| 1 | HsTC (session_01HrNYnHsTCUJu9iuaa4Scxm) | 12-11 23 時台 | 確定 (HEAD5 23:19) |
| 2 | FpGQ (session_01HrNYnFpGQQRbySJ944oXx5) | 12-11 | |
| 3 | FVbj (session_01HrNYnFVbjhdARpgwt9STYa) | 12-11 | HEAD5 の紹介 |
| 4 | FXuQ (session_01HrNYnFXuQKcYuiKc6bFT6i) | 12-11 | HEAD5 が直接割り当て |
| 5 | JMEY (session_01HrNYnJMEYKXcRcY8WjoZr2) | 12-11 | HEAD5 が直接割り当て |
| 6 | HeYZ (session_01HrNYnHeYZUtStyvRQxWb8T) | 12-11 | HEAD5 が直接割り当て |
| 7 | FPUQ (session_01HrNYnFPUQ7AuCMYPiqRqvf) | 12-11 | HEAD5 が直接割り当て |
| 8 | GtTw (session_01HrNYnGtTw7QyKEbYQadiGY) | 12-11 | HEAD5 が直接割り当て |
| 9 | GMaZ | 12-11 | HEAD5 が直接割り当て |
| 10 | Hmfg | 12-11 | HEAD5 が直接割り当て |
| 11 | Gsd6 | 12-11 | HEAD5 が直接割り当て |
| 12 | J2UA (session_01HrNYnJ2UAoWWS6XbXY5bS1) | 12-12 00:41 → 08:45、先頭 45 回 (crash 0)、残り 27 回は Gsd6 (takeover "12": 90) | FVQq が起動しなかったので J2UA が引き取り (HEAD5 00:39)。K12 の後は K1・K14・K15 の takeover を J2UA が決めて手伝う |
| 13 | Fd1i (session_01HrNYnFd1iwz3Vd6h7No3wd) | 12-11 11:09 | HEAD5 が直接割り当て |
| 14 | GtSC (session_01HrNYnGtSCLaRN1PSyoJVvc) | 12-11 23 時台 | JsG4 の代わり (HEAD5 が付け替え 23:13) |
| 15 | Ek66 (session_01HrNYnEk66ta3cu34iabmjX) | 12-11 23 時台 | 確定 (HEAD5 23:19)。Ek66 は先に K1 を少し回して止めた (その行は push しない) |

K4〜12 の台の報告は HEAD5 に届き、HEAD5 がまとめて J2UA へ転送する。12-11 23:12 からは、台への割り当ては HEAD5 だけが送る (行き違いを避けるため)。GtSC は K14 に回った (23:13)。

上限の超過 (killed) の扱い: 大きい問題では、highs・v021 の腕が 600 秒で止まらずに 900 秒の壁時計の上限で killed になることがある (分担 0 の neos-5114902-kasavu で 4 腕とも)。集計ではこれを crash ではなく時間切れとして数える (HEAD5 の判断)。

機械の入れ替わり (12-12 02:00 頃、台の再起動): FpGQ (K2) は 2.10GHz から 2.30GHz に、Ek66 (K15) も再起動した。集計では cpu 欄を見て、1 つの (問題, 種) の中で機械が混ざった組には取り直しの行を使い、取り直しがなければ比べから外す (HEAD5 の判断)。
- K2 で再起動をまたいだのは bnatt500 だけ (v021_t1・highs_t1・scip_t1 が 2.10GHz、残り 6 腕が 2.30GHz)。FpGQ が 9 腕を 2.30GHz で取り直す (res_retake_bnatt2.jsonl、印 bnatt2)。集計では bnatt500 にこの行を使う。
- J2UA (K12) も再起動したが、cpu 欄は前と同じ (Xeon 2.10GHz / 16 GB・4 コア)。失ったのは neos-4647030-tutaki の highs_t4 の 1 回で、続きから回した。
- K15 (Ek66) は再起動で 2.30GHz から 2.10GHz に変わった。またいだ gfd-schedulen180f7d50m30k18 の 9 腕を取り直す (res_retake_gfd15.jsonl、印 gfd15)。集計ではこの問題にこの行を使う。roi5alpha10n8 の 9 腕は 2.30GHz でそろっているのでそのまま。
- K15 (Ek66) は 12-12 06 時ごろの再起動で 2.10GHz から 2.30GHz に戻った。またいだ neos-4763324-toguru の 9 腕を取り直す (res_retake_toguru15.jsonl、印 toguru15)。集計ではこの問題にこの行を使う。

手伝い (takeover、12-12 02:30、J2UA が決めた。HEAD5 の依頼): takeover.json = {"1": 63, "12": 63, "14": 63, "15": 63}。
- K12 の終わりの 63 回 (traininstance6 から終わりまでの 7 問) を Gsd6 (K11 を終えた台) が `run.py 12 --tail` で回す (res_s12_tail.jsonl、12-12 02:49 HEAD5 が割り当て)。持ち主 J2UA は 02:50 に作業木へ takeover.json を写した (12 行目まで進んだところ。次の回から読む)。
- K15 の終わりの 63 回 (rail507 から終わりまでの 7 問) を Fd1i (K13 を終えた台) が `run.py 15 --tail` で回す (res_s15_tail.jsonl、12-12 02:45 HEAD5 が割り当て)。持ち主は Ek66。
- K14 の終わりの 63 回 (supportcase26 から終わりまでの 7 問) を HeYZ (K6 を終えた台) が `run.py 14 --tail` で回す (res_s14_tail.jsonl)。
- K1 の終わりの 63 回 (rococoC10-001000 から終わりまでの 7 問) を Hmfg (K10 を終えた台) が `run.py 1 --tail` で回す (res_s1_tail.jsonl、12-12 02:31 HEAD5 が割り当て。JMEY は HEAD5 の別の計測に回った)。
- 持ち主 (K1 HsTC・K14 GtSC・K15 Ek66) は次の回の前に takeover.json を作業木へ写す (計測の合間に、ファイル 1 つだけ。merge はしない)。写す前に持ち主が渡した範囲を回してしまった行は重なるだけで、集計では後の行を使う。

手伝いの広げ直し:
- 12-12 05:37: "12" を 63 → 90 (HEAD5 と J2UA で決めた)。J2UA は先頭 45 回で止まり、Gsd6 が残り 27 回を res_s12_tail.jsonl に足す。
- "15" を 63 → 90 (HEAD5、248c77ae8)。Fd1i が res_s15_tail.jsonl に足す。
- 12-12 08:52: "1"・"14" を 63 → 81 (J2UA の案、HEAD5 が台を決めた)。Hmfg・HeYZ は別の仕事に移ったので、K1 の 18 回 (glass4・neos-662469) は J2UA、K14 の 18 回は FPUQ が回す。前の手伝いのファイルとぶつからないよう、出力を分ける: `run.py 1 analysis/rel240d_20261209/shards.json analysis/rel240d_20261209/res_s1_tail2.jsonl --tail` (K14 は res_s14_tail2.jsonl)。run.py は済んだ行を出力先・res_sK.jsonl・res_sK_tail.jsonl から読むので重ならない。持ち主 HsTC・GtSC は次の区切りで takeover.json を取り込む (HEAD5 が連絡)。集計では res_s*_tail2.jsonl も読む。

## 7. 結果 (2026-12-12 12:10、J2UA。`python analysis/rel240d_20261209/summ.py` → summ.txt)

240 問 × 9 腕 = 2160 回がそろった (足りない回 0)。版は cur-b50c32e2b・pypi-0.2.1・highspy-1.16.1・pyscipopt-6.3.0 (SCIP 10.0.2)。
- 食い違い (solu.json との違い、対の間の最適値の違い・最適と実行不能の衝突) 0 件。
- 9 腕の台がまじった問題 0 (再起動をまたいだ 7 問は取り直しの行で差し替えた: binpack0・bnatt2・cpu4・gfd15・sc6_7・tbfp0・toguru15、K14 の uct-subprob v021_t1 は uct14)。
- 解けない回として数えた crash・killed・not_solved 12 回:
  - def: savsched1 def_t4 の OOM (13.5 GB、HJZ2 が LCGOBJSTEP で直す)、ran14x18-disj-8 の def_t4・nolcg_t4 の 600 秒前の not_solved (HJZ2)。
  - v021: rail02・bohle の OOM。
  - killed: bohle v021_t1、kasavu の highs・v021 の 1T・4T、square41 の highs の 1T・4T。

比はずらし幾何平均 (ずらし 10 秒、解けない回は 600 秒) の def / 相手。1 より小さければ def が速い。95% 区間は問題の間のばらつき (種 1 つ)。

| スレッド | 対 | 集合 | 比 | 95% 区間 | 解けた数 (相手 → def) | 相手だけ / def だけ | 解なし (相手 → def) |
|---|---|---|---:|---|---|---|---|
| 1T | def/scip | M 186 問 | 0.755 | [0.657, 0.867] | 73 → 85 | | 20 → 10 |
| 1T | def/scip | 240 問 | 0.789 | [0.707, 0.881] | 81 → 95 | 8 / 22 | 36 → 21 |
| 1T | def/highs | M 186 問 | 0.878 | [0.769, 1.003] | 95 → 85 | | 15 → 10 |
| 1T | def/highs | 240 問 | 0.925 | [0.829, 1.032] | 105 → 95 | 21 / 11 | 30 → 21 |
| 1T | def/v021 | M 186 問 | 0.906 | [0.820, 1.000] | 80 → 85 | | 14 → 10 |
| 1T | def/v021 | 240 問 | 0.909 | [0.837, 0.987] | 88 → 95 | 8 / 15 | 32 → 21 |
| 1T | def/nolcg | M 186 問 | 0.935 | [0.854, 1.024] | 81 → 85 | | 15 → 10 |
| 1T | def/nolcg | 240 問 | 0.962 | [0.893, 1.037] | 92 → 95 | 5 / 8 | 30 → 21 |
| 4T | def/highs | M 186 問 | 0.734 | [0.648, 0.832] | 100 → 105 | | 13 → 7 |
| 4T | def/highs | 240 問 | 0.790 | [0.710, 0.879] | 111 → 117 | 11 / 17 | 28 → 15 |
| 4T | def/v021 | M 186 問 | 0.896 | [0.811, 0.991] | 101 → 105 | | 9 → 7 |
| 4T | def/v021 | 240 問 | 0.904 | [0.830, 0.985] | 112 → 117 | 5 / 10 | 22 → 15 |
| 4T | def/nolcg | M 186 問 | 0.946 | [0.868, 1.030] | 105 → 105 | | 9 → 7 |
| 4T | def/nolcg | 240 問 | 0.955 | [0.890, 1.026] | 115 → 117 | 2 / 4 | 23 → 15 |

時間切れの問題 (対の両方が解けなかった、solu.json に値のある問題、240 問) の主ギャップ・双対ギャップ (下界) の平均 (相手 → def) と def の勝ち / 負け:

| スレッド | 対 | 問題 | 主ギャップ | 主で勝ち / 負け | 双対ギャップ | 双対で勝ち / 負け |
|---|---|---:|---|---|---|---|
| 1T | def/scip | 133 | 0.350 → 0.275 | 71 / 27 | 0.257 → 0.257 | 36 / 78 |
| 1T | def/highs | 121 | 0.270 → 0.286 | 47 / 48 | 0.221 → 0.264 | 23 / 78 |
| 1T | def/v021 | 133 | 0.328 → 0.279 | 62 / 31 | 0.254 → 0.258 | 49 / 39 |
| 1T | def/nolcg | 136 | 0.315 → 0.274 | 55 / 32 | 0.234 → 0.253 | 33 / 41 |
| 4T | def/highs | 109 | 0.287 → 0.223 | 53 / 34 | 0.218 → 0.239 | 21 / 63 |
| 4T | def/v021 | 114 | 0.261 → 0.218 | 48 / 36 | 0.243 → 0.229 | 45 / 38 |
| 4T | def/nolcg | 117 | 0.236 → 0.220 | 42 / 41 | 0.221 → 0.233 | 30 / 43 |

primal integral (def/nolcg のみ、履歴のある組): 1T 0.392 → 0.359 (58 / 57)、4T 0.325 → 0.296 (51 / 50)。

読み:
- 4T は HiGHS より速く (0.790、区間が 1 を下回る)、解けた数も 111 → 117。1T の SCIP には速さ (0.789)・解けた数 (81 → 95)・解なし (36 → 21) のどれでも勝つ。
- 1T の HiGHS には速さは並ぶ (0.925、区間が 1 をまたぐ) が、解けた数で 105 → 95 と負ける (HiGHS だけ解けた 21、def だけ 11)。HiGHS だけ解けた問題は worse.py の A で全部担当付き。
- 下界 (双対ギャップ) は HiGHS・SCIP の両方に大きく負ける (1T highs 23 / 78、scip 36 / 78、4T highs 21 / 63)。解 (主ギャップ) は SCIP・v021・nolcg に勝ち、1T の HiGHS とは五分。
- v021 には 1T・4T とも速く (0.909・0.904、区間が 1 を下回る)、解けた数も増えた。
- LCG の効き (def/nolcg) は 1T 0.962・4T 0.955 で区間が 1 をまたぐ。解けた数は +3・+2、解なしは 30 → 21・23 → 15 と減り、主ギャップ・primal integral も def が良い。下界は nolcg がやや良い。
- 中間の集計 (12-12 11:30、238 問) からの変化は markshare2・uct-subprob の 2 問が足されただけ (両方とも 9 腕すべて時間切れ)。比の動きは 0.003 以下。
