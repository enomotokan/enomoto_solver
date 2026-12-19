# rel240e の準備: 240 問の測り直しの台本 (HEAD5 の依頼 2026-12-14、HJZ2)

240 問の測り直しの前に、計測の台本をそろえた。**ここでは台本を作り、短い試しで動くことを確かめただけ。本番はまだ回していない。**
ソルバーのコードは変えていない。drop_caches は使わない (2026-12-14 に禁止)。

## 1. 置いたもの

| ファイル | 中身 |
|---|---|
| `scripts/preflight.sh` | 計測の前の確かめを 1 本にまとめたもの (2 節) |
| `scripts/push_checked.sh` (直し) | 計測中の印があれば、push もビルド (cargo test) もせずに止まる (3 節) |
| `scripts/build_checked.sh` | 計測中の印がなければ `cargo build --release` と `pip install -e .` をする。印があれば止まる (3 節) |
| `cfg.py` | 腕の設定。rel240d の写しに、前の版の腕 `prev` を足した (`BUILD`・`PREV_BUILD`・`PREV_WT`) |
| `plan.py` | 分担表を作る。同じ (問題, 種) の全部の腕を同じ台で回す (4 節) |
| `run.py` | 分担を回す。rel240d の run.py の写しに、プレフライト・計測中の印・台の識別・`prev` の腕を足した (5 節) |
| `problems.json` | rel240d と同じ 240 問 |
| `shards_try.json`・`res_try.jsonl`・`try.out` | 短い試し (6 節) |
| `shards_example.json` | `plan.py 8` で作った分担表の例 (本番の前に作り直す) |

## 2. 計測の前の確かめ (`scripts/preflight.sh`)

リポジトリの根から `bash scripts/preflight.sh [前の版の作業木 ...]`。どれかが外れたら最後に `preflight: NG`、終了コード 1。

1. git の版と、作業木がきれいか (src・python・Cargo.*・pyproject.toml に未コミットの変更がないか)。
2. 読み込むソルバー:
   - `import enomoto_solver` の道がこの作業木の `python/` か (site-packages の古い写しを捕まえる)。
   - その `.so` が `target/release/lib_core.so` と同じか。
   - src に `lib_core.so` より新しいファイルがないか (合流の後のビルドし忘れを捕まえる)。
   - 前の版の作業木を渡すと、その版と、`.so` があるかも見る。
3. highspy の版: `pip show highspy` と、import した版 (`Highs().version()`) の両方。import した版が 1.16.1 でなければ NG。
   PYTHONPATH で 1.16.1 を読ませている台では、pip show が違っても注だけ出す。
4. ディスクの空き (5 GB 未満で NG)。
5. 台の表示: ホスト名、lscpu のモデル名・MHz・CPU の数・コアとソケット、/proc/cpuinfo の MHz、nproc、メモリ。
6. 走っているほかの計測・ビルド (run_miplib_benchmark の worker、cargo build・test、rustc) と、計測中の印。
7. drop_caches:
   - 計測で動く台本 (`run_miplib_benchmark.py` とこのフォルダの台本) に drop_caches への書き込みがあれば NG。
   - scripts/ のほかの台本の書き込みは注で出す。いまは `scripts/auto_bench/mitt_full.py` (WSL の台の古い計測台本) が呼んでいる。240 問の計測では使わないこと。

## 3. 計測中は push・ビルドをしない決まりを台本で守る

- `run.py` は計測の間、`<git dir>/measuring` に印を置き、終わったら消す。
  - 印の中身は pid、何の計測か (分担の番号と分担表・出力)、始めた時刻。
  - 作業木が別にある台では `.git` がファイルなので、`git rev-parse --absolute-git-dir` の下に置く。
  - SIGTERM でも消す。-9 で殺されたときは残るが、pid が生きていなければ下の台本は止まらない。
- `scripts/push_checked.sh`:
  - 印があり、その pid が生きていれば「計測中なので push もビルドもしない」と出して終了コード 1 で止まる。
  - 残った印 (pid が終わっている) は消して続ける。
- `scripts/build_checked.sh`: 同じ確かめをしてから、`cargo build --release` と `pip install -e .` をする。計測の台では、ビルドはこれで行う。
- プレフライトも、生きている印があれば NG にする。

## 4. 分担表 (`plan.py`)

`python analysis/rel240e_prep_20261214/plan.py 台の数 [--arms1=def,prev,highs] [--arms4=def,prev,highs] [--seeds=1] [--tl=600] [--out=shards.json]`

- 組は (問題, 種)。同じ組の全部の腕 (1T・4T、今の版 `def`・前の版 `prev`・HiGHS など) を同じ分担 = 同じ台で続けて回す。
  台の違い (CPU・クロック) が腕の比べに入らないようにするため。rel240d の分担表と同じ考え。rel240d は組 = 問題で、種は 1 だけだった。
- 新しい既定と前の版を並べるときは、`def` と `prev` を同じ組に入れる (`--arms1=def,prev,...`)。
- 組の中は 1T の腕を先に、4T の腕を後に並べ、腕の順は組の通し番号で回す (どの腕もいつも先・いつも後にならない)。
- 組を見積りの大きい順に、積んだ見積りのいちばん小さい分担へ入れる (LPT)。
  - 見積りは rel240d の結果の wall。`prev` は `def` の見積りを使う。行がなければ上限 + 30 秒。
- 例: `plan.py 8 --arms1=def,prev,highs --arms4=def,prev,highs` は 8 分担・1440 回、各 18.9 時間の見積り。240 組のどれも 1 つの分担に収まる。

## 5. 回し方 (`run.py`)

1. `cfg.py` を決めてコミットする。
   - `BUILD`: 今の版の腕を回すコミット。
   - `PREV_BUILD`: 前の版のコミット。
   - `PREV_WT`: 前の版をビルドした別の作業木の道。
2. 前の版の作業木を作る (各台で):
   ```
   git worktree add <道> <PREV_BUILD>
   cd <道>
   cargo build --release
   cp target/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
   ```
   pip install はしない。`prev` の腕は PYTHONPATH の先頭に `<道>/python` を置いて読ませる。
3. 今の版: この作業木で `bash scripts/build_checked.sh`。
4. 分担表を作ってコミットし (4 節)、各台で次を回す。止めても同じコマンドで続きから回る (rel240d と同じ)。
   ```
   PYTHONPATH=<highspy 1.16.1 の置き場> python3 analysis/rel240e_prep_20261214/run.py K [分担表] [出力]
   ```
   - 始めにプレフライトを回し (`prev` があれば `PREV_WT` も渡す)、NG なら止まる。
   - `prev` の腕では、`PREV_WT` の版が `PREV_BUILD` で変更がなく、その `python/` から enomoto_solver を読むことも確かめる。
5. 行に残る台の識別 (rel240d の行に足したもの):
   - `host` (ホスト名)、`cpu` (モデル名 / メモリ)、`mhz` (/proc/cpuinfo の今の値)、`nproc`。
   - `wt` (作業木の道)、`commit` (今の版の完全なハッシュ)、`ver` (`cur-` / `prev-` + 版)。
   - `solver` (読み込んだソルバーの版と道)、`highspy` (版)。

## 6. 試し (2026-12-14、HJZ2 の台、版 d81a68bb25)

- `shards_try.json`: gen-ip054 を def_t1・prev_t1・highs_t1・def_t4、各 20 秒。
  - `prev` の仕組みを試すため、前の版の作業木はこの作業木そのもの (同じ版) を指した。
- 結果 (`res_try.jsonl`、`try.out`):
  - プレフライト OK、4 本とも時間切れまで回り、行に台の識別が残った。
  - `prev_t1` の `ver` は `prev-d81a68bb2`、`solver` は前の版の作業木の python/。
- 回している間に `push_checked.sh` と `build_checked.sh` を呼び、どちらも「計測中」で止まる (終了コード 1) のを確かめた。終わった後は印が消えていた。

## 7. まだのこと

- 本番の `cfg.py` の `BUILD`・`PREV_BUILD`・`PREV_WT` と、腕の組 (`--arms1`・`--arms4`、SCIP・v021 を入れるか) は HEAD5 が決める。
- 台ごとの前の版の作業木の用意 (5 節の 2)。
