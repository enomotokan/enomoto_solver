# proofcmp: HiGHS と当方の「証明の力」だけの比べ (HEAD5 の依頼、2026-12-22)

依頼: 最適解を早く見つけても証明で負ける問題 (treeinc_20261222 の途中の結果) について、解探しの差を除いて HiGHS と当方の証明の力を比べ、
差を部品ごとに分け、原因と直し方の案を出す (試作はしない)。

## 0. 測り方 (段 1)

- 版: d5db94f1af (src)。1T・600 秒・種 1〜3、OPENBLAS_NUM_THREADS=1、highspy 1.16.1。同じ (問題, 種) の 2 本は同じ台で続けて回す。
- 解探しの差を除く与え方: **両方に最適解そのものを開始解として与える** (`run.py`)。
  - 解は MIPLIB の解のファイル (`sol/<問題>.sol.gz`)。`sol.py` で 13 問とも目的値が最適値と一致し、行・整数・境界の違反が 1e-6 未満と確かめた。
  - HiGHS: `hworker.py` で `setSolution`。**打ち切り値 (objective_bound) の形は使えない**: 1.16.1 は MIP で
    「The objective_bound option ... is currently interpreted incorrectly in the MIP solver」と警告して inf に戻す
    (treeclose 9.52 の b59 は 1.15.1 の結果)。
  - 当方: 診断用の `ENOMOTO_MIP_START_FILE`。前処理の後の問題で実行可能なときだけ受け取るので、13 問中 7 問
    (kasai・tr12-30・beasleyC3・csched008・misc07・rout・rail507) では捨てる。そのため当方には打ち切り値
    `ENOMOTO_MIP_CUTOFF` = 最適値 + 1e-6·max(1, |最適値|) もあわせて与える。刈り込みは最適解を持つのと同じになるが、
    暫定解が要る部品は当方が自分で最適解を見つけ直すまで働かない (段 2 の (d) で別に見る)。
- 問題 (13 問): HiGHS が速い 9 問 (neos-3627168-kasai・tr12-30・sct2・pg・beasleyC3・neos-1582420・csched008・seymour1・supportcase33)
  と、当方が速い側の 4 問 (misc07・qiu・rout・rail507、gapsplit / treeinc の 1T で当方が速かった問題)。最適値は `probs.json`。
- 分担 (`shards.json`): 種ごとに 1 台 (分担 0 = 種 3、1 = 種 2、2 = 種 1)。
  `python3 analysis/proofcmp_20261222/run.py K <台の名>` → `res_s<K>_<台>.jsonl`・`logs/`。
