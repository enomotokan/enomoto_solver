# ALNS の試しの段の順: 巡回 (付けない) と番号順に 11 回ずつ (`ENOMOTO_MIP_ALNS_ARMS=0`) の比べ (2026-12-26)

HEAD5 の依頼。いまの既定は `ENOMOTO_MIP_ALNS_ARMS` を付けない形で、`env_def!` が `Some("0")` を返すので試しの段は巡回になる (`=0` と付けると番号順に 11 回ずつ)。
コメントの「既定は 11 回ずつ」と食い違っている (`analysis/packalns_20261225/README.md`)。どちらを正式な既定にするかを決めるための計測。

- 条件: P58、1T 種 1・2 → 4T 種 1・2、300 秒、直列、同じ問題の 2 つの腕を続けて回し、腕の順は交互。PACKALNS は切。
- 回し方: `PKG=/home/user/pkg_arms J=1 python3 ../packalns_20261225/run.py jobs.json res.jsonl` (札 `def` = 付けない、`seq` = `=0`)。
- 結果: 計測中。
