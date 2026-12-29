# fuzz_enum の seed 10035 が 4T で返らない件 (2026-12-29、HEAD5 の依頼、Ei45)

ACFIX の全列挙 fuzz (`../acfix_20261226/fuzz_enum.py`) の 4T で、seed 10035 が 60 秒で返らなかった (全列挙では optimal 22.0)。
`ENOMOTO_MIP_HO4_ACFIX=0` (前の形) でも既定でも 4T で毎回止まり、1T では 2.8 秒で正しく解けた (`../acfix_20261226/README.md` の 13 節)。

## 結論

- **並列の待ち合いではない。** 本体の 1 スレッドが、前処理の LCG の衝突解析 (`linlearn::LinPool::analyze`) を回り続けていた。ほかのスレッドは仕事待ちで眠っているだけ。
- **時間の上限でも返らない** (`time_limit=5` でも 30 秒たって返らない)。前処理の LCG には解析の期限 (`LIN_DL`) がない。解析の loop の手間の勘定 (`DlCheck::past`) は 1 歩の非零の数しか足さず、下の鎖の走査は入っていなかった。
- **原因:** `Work::latest_before` は、(列, 側) ごとの変更の鎖を最新の変更から前へ、位置 `pos` の前に着くまで毎回たどっていた。解析の 1 歩ごとに、非零ごとにこの鎖を歩き直すので、1 回の解析が「歩数 × 非零 × 鎖の長さ」になる。記録が 40 万件の衝突では、およそ 4e5 × 1e5 の走査になる。
- **直し:** 鎖をやめた。記録の変更を (列, 側) ごとに位置の順に並べた配列 (`off`・`at`) を解析の初めに 1 回作り (記録の長さ + 列の数)、二分探索で引く (1 回 O(log))。
  - 引く位置は前と同じ。手間の勘定 (`lcg_count`) も変えていないので、解析の結果と道筋は同じはず。
  - 決め打ちの時間や回数の上限は足していない。
- 直した版: 10035 は 4T で 1.4 秒 optimal 22.0 (`time_limit` のあり・なしとも)、1T で 2.9 秒。

## 4T だけで出るわけ

1. 4T では、PRECHAIN が前処理の途中で FJ/Local-MIP の 3 スレッドを立てる。そこで見つけた暫定解 22 が前処理の LCG に渡る (`PRECHAIN L: incumbent 2.2e1 to the presolve LCG`)。
2. その打ち切りで、整数の輪 (y は 0..1e5、輪を回ると境界が 1 ずつ縮む) の伝播が延々と境界を押す。衝突解析の記録が 66,677 件、次に 399,999 件になる。
3. round 1 でも、衝突 1 回で 4.2e9 tick を使っていた (予算 5.7e6)。次の回の 399,999 件の衝突で止まった。
4. 1T では PRECHAIN のスレッドがないので、この打ち切りが前処理の LCG に入らない。

## 調べ方

- `repro.py スレッド数 [time_limit] [node_limit] [seed]`: fuzz_enum の `gen` をそのまま使い、fork せずに 1 回解く。
- 止まっているときのスタック (`bt_hang.txt`, gdb `thread apply all bt`、3 回取って同じ所):
  `presolve_mip → prelcg::round → lcg::Engine::solve_under → run_under_inner → linlearn::LinPool::analyze → Work::change_at (→ latest_before) / div_round`
- `/proc/<pid>/task/*/stat`: enomoto-1 だけが R で CPU 時間が伸び続け、残りは futex で S。
- `log_hang_4t.txt`: 止まった回の `ENOMOTO_MIP_LOG=1`。
- 解析の入口と出口に一時の印字を入れて記録の長さを見た (確かめた後に外した)。止まる呼び出しは `end 399999` で入り、loop が 25 秒で 20 万回に届かなかった。

## 版

- 鎖の形は ab5c3f68c5 (2026-12-07、linlearn 段 2) から。0.3.9 (main 8925127018) にも入っている。0.3.9・0.3.8 での実行はまだしていない。
