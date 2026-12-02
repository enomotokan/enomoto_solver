# square47 の 1T の誤答 (rel240) の原因: 途中で切れた MPS ファイル (2026-12-02)

## 1. 症状

rel240 (analysis/rel240_20261202、600 秒) の分担 8 で、square47 の 1 スレッド・種 1 が def・cand・PyPI 0.2.1 (v021) の 3 つとも
約 11 秒で「optimal、目的値 0、下界 0」を返した (既知の最適値 16)。根の LP は 0.001 秒、最初の解 (目的値 0) は約 10 秒。
分担 13 の 4 スレッドでは、v021 が 16 (下界 9)、def・cand は時間切れで解なし (誤答なし)。

## 2. 原因

ソルバーの誤りではなく、読んだ MPS ファイルが途中で切れていた (見込み。分担 8 の台のファイルは親に確かめを頼んだ)。

- square47 は、目的が Σ x (係数は全部 1)、制約は全部 `= 1` の等式 (c1…)。MPS は ROWS (61591 行) → COLUMNS (〜2748 万行) → RHS → BOUNDS → ENDATA の順。
  COLUMNS の途中で切れると、RHS の節が無いので右辺が全部 0 になり、x = 0 が実行可能で最適値 0 の別の問題になる。根の LP が一瞬で 0 になるのも、
  版に依らず (v021 も) 同じ症状なのも、これで説明がつく。
- 再現: 正しいファイル (1432073554 バイト、27583725 行、最後が ENDATA) を 27,000,000 行目で切ったものを 1 スレッドで解くと、
  「optimal、目的値 0、下界 0」(最初の解 21 秒、ノード 0) になった。正しいファイルでは 24b9bad3c の 1 スレッド・600 秒で時間切れ・解なし
  (最大 RSS 4.9 GB)、誤答は出ない。
- 切れたファイルが残る経路: `scripts/run_miplib_benchmark.py` の `fetch` は、`.mps` が在って大きさが 0 でなければ使い回す。
  展開 (`gzip` → `.mps`) を直接 `.mps` に書いていたので、途中で止まると (ディスク不足・中断) 半端な `.mps` が残り、次の回からもそれを解く。
- 読み込み (`src/mps.rs`) は `ENDATA` の無いファイルを「今までどおり読める」ものとして黙って受け付けていた (テストでもそう約束していた)。

## 3. 直し (既定)

1. `src/mps.rs`: `ENDATA` の無いファイルはエラー `no ENDATA line: the file may be truncated` にする (Python では `ValueError`)。
   切れたファイルは誤答でなく読み込みの失敗 (crash) になる。テスト `rejects_files_without_rows` を書き換え、RHS の前で切れた形も足した。
   README.md・README.ja.md の MPS の説明にも一文足した。
2. `scripts/run_miplib_benchmark.py` の `fetch`: 取得 (`.mps.gz.part`)・展開 (`.mps.part`) を一時ファイルに書いてから `.mps` に名前を変える。
   Mittelmann の台本 (`scripts/run_mittelmann_benchmark.py`) は取得が既に `.part` → rename で、展開は回ごとの作業場所なので変えない。

既に台に残っている切れたファイルは、直した版ではエラーになる (誤答にはならない)。消して取り直せばよい。

## 4. 確かめ

- cargo test 435 通過。
- check_default (analysis/protoscreen_20261124/check_default.py): 6 問とも基準と一致 (`check_default.out`)。
- fuzz (scripts/mip_fuzz_vs_highs.py 1000 問、種 1〜、ENOMOTO_MIP_REL_GAP=1e-9): 誤答 0 (`fuzz.out`)。
- 切れたファイル: 直した版では `ValueError: MPS: no ENDATA line: the file may be truncated`。
- 正しいファイル: 1 スレッド・600 秒は時間切れ・解なし (上)。4 スレッド・600 秒は 5 節。

## 5. 4 スレッド

正しいファイル・4 スレッド・600 秒 (直した版 925e72d2e): 時間切れ・解なし (根の LP が終わらない、LP 反復 29276、最大 RSS 5.0 GB)。
rel240 の def_t4 と同じで、誤答はない。途中で cargo test のビルドが重なった (時間の値は参考にならないが、状態は変わらない)。

## 6. 追加の直し (親の依頼)

- `fetch` は使い回す前に、ファイルの最後の空でない行が `ENDATA` かを確かめ (末尾の 4 KiB だけ読む `_ends_with_endata`)、
  そうでなければ消して取り直す。手元の `.miplib_cache` の 101 問は全部 `ENDATA` で終わっていた。
- 読み込みのエラーに、切れた所 (最後の節と行の数) を出す: `no ENDATA line: the file may be truncated (it ends in the COLUMNS section after N lines)`。
  RHS・BOUNDS などの節の欠けそのものは警告にしない: 正しいファイルで RHS の節の無い問題 (右辺が全部 0) はあり得るうえ、
  切れたファイルは ENDATA が無いので必ずこのエラーになる (節の欠けを見る意味は、ENDATA があるのに途中が欠けた場合だけで、それは取得・展開の中断では起きない)。
