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

## 直しの検査 (6485a79be6)

- check_default 全部一致 (道筋は基準と同じ)、cargo test 1T 760 通り・4T mip:: 367 通り、pytest 119 通り、`scripts/fuzz_all.sh` 1T・4T 全項目 rc=0・panic 0・bad 0 (smallcoef の bad 7 は以前からの unsolved 7)。
- 全列挙 fuzz 4T `dfte`+ROOTLCG=0 (seeds 10000..10999、10035 を含む): 誤り 0 (642 秒)。
- 全列挙 fuzz 4T 既定 (seeds 40000..40999): seed 40163 が 60 秒の見張りを越えた。止まりではなく遅いだけ。
  - 上限なしでは 4T 83 秒で optimal 34.0 (正しい)。`time_limit=5` では 5.09 秒で time_limit として返る。1T では 1.0 秒。
  - 時間の大半は前処理の LCG の round 2 (`log_40163_4t.txt`)。PRECHAIN の暫定解 34 の打ち切りで、衝突 101,053 回・65.6 秒を使って問題を閉じた。
  - round 2 の予算が 5.559e11 tick と、round 1 (5.987e6) の約 10 万倍だった。round 1 は衝突 1 回で 2.68e9 を使っている。
  - 根は 10035 と同じ (整数の輪で境界が 1 ずつ動き、記録が伸びる)。手間の勘定と予算の決め方は次の節で見る。

## 0.3.9 と二分探索 (HEAD5 の頼みの 1)

- 0.3.9 (main 8925127018) では止まらない。4T `time_limit=5` で、10035 は 0.71 秒・40163 は 0.34 秒で optimal、10035 は上限なしでも 0.69 秒。
  - 鎖の形 (`latest_before`) は 0.3.9 にもある。0.3.9 では round 1 の衝突で単位を 1 つ学び、round 2 は衝突 1 回 (0.67 秒) で終わる。
  - 0.3.10 で直す要はない。ただ、同じ弱さは 0.3.9 にも眠っている。
- 二分探索 (`bisect.log`。`repro.py 4 5 - 10035` が 40 秒で返れば良い):
  - ブランチの first-parent では、merge 19f2150b18 (12-28) が最初の悪い点。その first-parent 側の 24d7afd333 は良い。
  - もう一方の親 (b64e5e1734) の側の src では、**3ef642dda4 (`ENOMOTO_MIP_REORDER` の既定を `h` に、12-28) が最初の悪い点**。
- 3ef642dda4 で `ENOMOTO_MIP_REORDER=0` にすると、10035 は 0.71 秒、40163 は 0.18 秒 (既定 `h` では 10035 が止まり、40163 は 5.22 秒で time_limit)。
- 読み: 並べ直しは誤りの元ではない。行と列の順が変わって衝突の起点が変わり、輪で境界が 1 ずつ動く長い記録の解析に入った。そこでもとからある鎖の走査の二次の重さが表に出た。
  - 10035 の止まりは 6485a79be6 の直しで消えた。40163 の遅さ (直した版でも 4T 既定で 83 秒) は、round 2 の予算と記録の伸びの側にあり、頼みの 2 で見る。

## 0.3.9 に並べ替えた 10035 を渡す (HEAD5 の追加の頼み、REL0310 へ)

- `perm.py スレッド数 time_limit seed 並び`。並びは `id`・`h` (10035 の REORDER h の順を一時の印字で取り出したもの)・乱数の種。0.3.9 は es_memtip に 8925127018 を組んだもの。
- 0.3.9 の 4T・`time_limit=5`、外の見張り 60 秒 (`perm039_10035.txt`):
  - `id` 0.77 秒・`h` 0.50 秒で optimal。
  - 乱数の並べ替え 200 通り: 179 通りが optimal、20 通りが 5.0〜5.36 秒で time_limit (上限は守る)、**1 通り (種 160) が 60 秒で返らない**。
- 種 160: 0.3.9 の 4T で 2 回とも返らず、毎回再現する。0.3.9 の 1T では 0.51 秒、直した版 (6485a79be6 を含む) の 4T では 1.35 秒で optimal 22.0。
- 種 160 の 0.3.9 のスタック (`bt_039_perm160.txt`、15 秒の時点):
  - 本体は `Solver::attach_prechain → prechain::attach → Chain::finish → Chain::stop_join` で、PRECHAIN の 3 スレッドの終わりを待つ。
  - その 3 スレッドは `prechain::worker → fjlcg::PLcg::run → lcg::Engine::run_under → linlearn::LinPool::analyze → Work::change_at`。
  - 止めの合図は解析の中では見ないので、鎖の走査が終わるまで返らない。根は 10035 (ブランチ版) と同じ鎖の二次の走査で、6485a79be6 で消える。
- 5 秒を少し越える time_limit の 20 通りは、上限に当たってから 0.36 秒以内に返っており、誤りとは数えていない。

## 線形の学びに求解の期限と止めの合図を見せる (d8b126c942、HEAD5 の頼みの (1))

- prelcg の 3 か所 (1641・1663・3890 行) は `Params { deadline: None }` で LCG を呼ぶ。そのため前処理では、c-MIR と線形の解析が期限を見なかった。
- `Params::deadline` を渡すと、期限のないときだけ働く「伝播の中の手間の予算の判定 (`gate.over`)」と「手間の予算の 10 倍の壁時計の安全網 (`wall_net`)」が外れる。期限に当たらない走でも道筋が変わるので、渡さない。
- 代わりに `lcg::Engine::run_under_inner` の `DeadlineScope` で、`prm.deadline` がなければ前処理の期限 (`presolve_deadline`、求解の時間の上限) を線形の学び (`LIN_DL`) にだけ見せる。これで 3 か所がまとめて覆える。
- 止めの合図 (`Params::stop`) も `DeadlineScope` で置き (`LIN_STOP`)、`DlCheck::past` が期限と同じ間隔 (手間 2^22 ごと) で見る。
  - 0.3.9 の種 160 では、PRECHAIN の LCG が解析の中で止めの合図を見ず、本体が `Chain::stop_join` で待ち続けた。
- 確かめ:
  - check_default 全部一致。
  - 10035 (4T・tl 5) 1.37 秒、並べ替え 160 1.37 秒、40163 は 5.10 秒で time_limit。
  - P58 1T・種 1・ノード上限 200・時間上限 120 秒で、直す前 (a17fa801d1) と状態・目的値・ノード数・LP の反復が 58 問とも同じ (`res_pathcmp_t1.jsonl`。optimal 29・node_limit 29、時間の上限に当たった走はない)。
