# CP-SAT が解けて当方がまだ解けない 27 問の測り直し (CPSATGAP、2026-12-11)

親 HEAD5 の依頼。CP-SAT は解けて当方 (ENOMOTO) がまだ解けない 27 問を測り直す。あわせて、CP-SAT のどの部品 (作業者) が改善解を
出しているかを調べ、当方に無い部品・弱い部品を問題ごとに当てる。

## 設定

- 版: 当方はブランチの先端 af5166673 の既定 (pip install -e . でビルド)。CP-SAT は ortools 9.15.6755 の既定の設定 (num_workers 4)。
- 4 スレッド・600 秒・種 1〜3。OPENBLAS_NUM_THREADS=1。27 問 × 種 3 × 2 ソルバー = 162 回。
- 同じ (問題, 種) の 2 回は同じ台で続けて回す (順は組ごとに入れ替える)。4 分担 (plan.py → shards.json、LPT、見積りは 1 分担 約 7 時間)。
  分担 0 (Epy2)・1 (Jwng)・2 (Ghq)・3 (Jwvr)。計測中はビルドしない。
- 台本: worker.py と run.py は analysis/cpsat_20261202 から写した。worker.py には、CP-SAT のログの改善解の行
  `#数字 秒 best:値 next:[...] 部品名` から (秒, 値, 部品名) を取る処理 (analysis/cpsatab_20261202/one.py と同じ取り方) を足し、
  結果の `inc` に残す。ログ全体は logs/ に置き、コミットしない。CP-SAT の解は元の問題に代入して確かめる (viol・obj_check)。
- 結果: res_s0〜3.jsonl。

## 結果

(計測の後に書く)
