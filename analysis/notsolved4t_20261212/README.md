# 4T で 600 秒より前に止まる件 (2026-12-12、HEAD5 の依頼)

rel240d などの 4T 計測で、600 秒の打ち切りより前に `not_solved` や `time_limit` で止まった問題を調べる。

- `run.py`: savsched_oom_20261211 の run.py の写し。ログから残す行に `WARNING|MEMCAP|MIP_TREE_DIAG|MEMGUARD` を足した。
- `tags.json`: def (既定)・d2 (既定の 2 回目)・dg (`ENOMOTO_MIP_TREE_DIAG=1`)・nolcgdg (dg に `ENOMOTO_MIP_LCGTHREAD=0`)。
- `plan.sh`: memory_limit の直しの確かめ一式 (turia 4T → check_default → fuzz 1T・4T → P58 1T の決定性)。
  `HS116` に highspy 1.16.1 の場所を渡す (基盤の 1.15.1 は fuzz_smallcoef で止まる)。
- 個々の実行のログは `logs/` (git に入れない)。

## 1. neos-4413714-turia 4T の早い `time_limit` (FXuQ の報告)

- 再現 (直す前の先端、種 1、`run1.out`・`res.jsonl`): 120 秒・1 ノードで `time_limit` (暫定解 103.885・下界 43.475)、hwm 10960 MB。
  ログの MEMCAP 行は、上限 12039 MB・最大 RSS 10879 MB で、3 段目 (上限の 0.9) に 0.5 秒目で初めて達していた。
- 原因: MEMCAP の 3 段目は `time_up()` を真にして木探索を止めるので、止まった理由が時間切れと区別されず `time_limit` で返っていた。
  600 秒より前の `time_limit` はこれ。
- 直し: 状態 `memory_limit` (`Status::MemoryLimit`) を足した。
  - `time_up()` が MEMCAP の 3 段目で真を返すときに旗 `MEMCAP_STOPPED` を立てる。旗は外側の solve の始めに下ろす。
  - 外側の solve (sub-MIP でないもの) で MIP の状態が TimeLimit かつ旗が立っていれば `memory_limit` を返す。
    暫定解・下界は今までどおり返す (時間切れと同じ扱いで、名前だけ変わる)。
  - 探索の道筋は変えない (旗を立てるだけ)。
- 確かめ (2aa171722 + この変更、`plan.out`):
  - turia 4T 種 1 600 秒: `memory_limit`、暫定解 103.885・下界 43.475、119.4 秒・1 ノード (直す前と同じ値で状態だけ変わった)。
  - cargo test: 522 件通過。
  - check_default (`ml_check_default.out`): 6 問とも基準と一致。
  - fuzz の一式 1T・4T (`ml_fuzz.out`): smallcoef 以外はどれも bad 0。smallcoef は 1T 133・4T 136 で前と同じ水準 (HiGHS 側の誤り)。
  - P58 × 1T × 種 1 × 60 秒を 2 回 (`res_det.jsonl`): 解けた 46 問のうち 45 問はノード数・目的値とも 2 回で同じ。
    30n20b8 だけ 257 / 133 ノード (どちらも最適 302)。もう 1 度 2 回解くと 133 / 133。
    30n20b8 は前にも実行ごとにノード数のずれた記録があり、この直しは MEMCAP の 3 段目 (数 GB) まで道筋に触れないので、この直しとは関係しない。
- turia が 0.5 秒目で 10.9 GB 使う内訳はこれから調べる (HEAD5 の依頼)。

## 2. ran14x18-disj-8 4T の `not_solved` (rel240d 分担 6、HeYZ の報告)

- 今の先端 (2aa171722) では再現しない。4T 600 秒を 6 回 (`run1.out`):

  | 種 | 既定 (dg) | LCG なし (nolcgdg) |
  |---|---|---|
  | 1 | time_limit 3738 | optimal 3712 (558 秒) |
  | 2 | time_limit 3714 | optimal 3712 (587 秒) |
  | 3 | optimal 3712 (413 秒) | optimal 3712 (460 秒) |

  どれにも WARNING は出ていない。
- rel240d の行 (aa51b5f65・b50c32e2b) の読み:
  - 経過記録は 3712 に達している (nolcg 261 秒、def 409 秒)。それなのに返した目的値は古い 3797・3737 で、返した下界 3712.0000008647667 は共有の最良値と同じ。
  - つまり主スレッドの暫定解が他スレッドの解 (3736・3712) を取り込めないまま終わった。
    木探索の終わりの確かめ (共有の最良値が主スレッドの暫定解より良ければ最適と言わない) が働いて `not_solved` を返した。
    答えが誤っていたのではなく、解の取りこぼし。
- 取りこぼしの道筋 (主スレッドの `try_incumbent` が受け取らない、または inbox に届かない) は続けて追う。
