# ALNS の試しの段の順: 巡回 (付けない) と番号順に 11 回ずつ (`ENOMOTO_MIP_ALNS_ARMS=0`) の比べ (2026-12-26)

HEAD5 の依頼。いまの既定は `ENOMOTO_MIP_ALNS_ARMS` を付けない形で、`env_def!` が `Some("0")` を返すので試しの段は巡回になる (`=0` と付けると番号順に 11 回ずつ)。
コメントの「既定は 11 回ずつ」と食い違っている (`analysis/packalns_20261225/README.md`)。どちらを正式な既定にするかを決めるための計測。

- 条件: P58、300 秒。1T は種 1 で元の並び・並べ替え q1・q2 の 3 通り (HEAD5 の決まり、`../frac_20261226/permute_mps.py`)、4T は種 1・2、余裕があれば q1 を足す。1T は同じ問題の 2 つの腕を並べて 2 本、4T は直列。腕の順は交互。PACKALNS は切。
- 版: 2026-12-27 の先端 (`pkg_arms2`、c70b8f4080)。
- 回し方: `PKG=/home/user/pkg_arms2 J=2 python3 ../packalns_20261225/run.py jobs_1t.json res.jsonl`、続けて J=1 で `jobs_4t.json` (札 `def` = 付けない、`seq` = `=0`)。集計は `tab.py`。
- 結果: 計測中。
