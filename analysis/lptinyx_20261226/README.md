# lptinyx: LP の屑を捨てる札の、P58 の外の害と得 (HEAD5 の依頼 2026-12-26、Ei45)

## 0. 何を比べるか
- 札: `ENOMOTO_LU_TINY_HS=1i`・`ENOMOTO_LU_BTRAN_TINY=1` (analysis/lpperiter_20261225/jobs_p58_t4.json の tiny の腕と同じ)。札なし (def) と札あり (tiny)。
- 版: 先端 686a2929f6 (作業木 ../es_memtip、cargo build --release)。
- 問題 28 問 (pick.py → problems.json):
  - HEAD5 が名を挙げた 8 問。
  - 240 問のうち P58 の外で、rel240f の既定の根の LP の秒が長い 20 問。選ぶのに札の結果は見ていない。
- 4T・600 秒・種 1 (jobs_t4_s1.json → res_t4_s1.jsonl)、続けて 1T・600 秒・種 2 (jobs_t1_s2.json → res_t1_s2.jsonl)。
- 同じ問題の 2 腕は続けて直列に解き、先に走らせる腕は問題の番号 + 種の偶奇で入れ替える (mkjobs.py)。
- 回し方: `python3 analysis/lcgol_20261224/run_ab.py <作業表> <結果> ../es_memtip` (最大 RSS を max_rss_mb に記録)。2 時間以内に、組の切れ目で止めて push。
- 表: `python3 analysis/lptinyx_20261226/tab.py <結果>`。

## 1. 4T・600 秒・種 1 (28 問、tab_t4_s1.txt)
- 札あり / 札なしの (秒+10) の比: 0.997 [0.979, 1.011]。
- 解けた数: 札なし 2、札あり 2。
  - s250r10: 札ありだけが 493 秒で解けた。
  - k1mushroom: 札なしだけが 538 秒で解けた。
  - どちらも 600 秒の境目の運と見る。
- 答えの食い違い: なし。
- 根の LP の秒 (札なし → 札あり):
  - 縮んだ問題: neos-2075418-temuka 315 → 84、square41 138 → 87、neos-5104907-jarama 127 → 84、neos-4532248-waihi 75 → 51、supportcase42 22 → 15。
  - 延びた問題: square47 145 → 226、ns1644855 125 → 130。
- 600 秒の時点の解 (札なし → 札あり):
  - 札ありが良い: rail01 -29.1 → -44.8、thor50dday 47395 → 40426、irish-electricity 6.31e6 → 4.25e6、ns1760995 -328 → -476、splice1k1 -181 → -317。
  - 札なしが良い: buildingenergy 33375.7 → 33387.0、opm2-z10-s4 -32317 → -31912。
- 目立った点: neos-5114902-kasavu は、札なしが 600 秒の時点で memory_limit (8695 MB、下界 -inf)、札ありは time_limit (下界 548.3、解 737)。

## 2. 前の形の 1T・600 秒・種 2
1 問目 (neos-2075418-temuka) が済んだ所で止めた (HEAD5 の判断で、根だけの形に切り替えた)。res_t1_s2.jsonl の 2 本だけ。

## 3. 根の最初の LP だけの形 (ENOMOTO_LU_TINY_ROOT=1、HR8R 12-26)、版 76d533034f
- 腕: 札なし (def) と ENOMOTO_LU_TINY_ROOT=1 だけ (表の tiny の列)。札なしも同じ版で回し直した。
- 4T・600 秒・種 1 (28 問: Ei45 が 0〜39 番 → res_root_t4_s1.jsonl、SWEEP-LP が 40〜55 番 → res_root_t4_s1_b.jsonl。表は tab_root_t4_s1.txt):
  - 全体の秒の比 0.998 [0.993, 1.000]、解けた数 2 → 2、食い違いなし。
- 1T・600 秒・種 1 (28 問、res_root_t1_s1.jsonl、表は tab_root_t1_s1.txt):
  - 全体の秒の比 1.001 [1.000, 1.003]、解けた数 1 → 1、食い違いなし。
- 根の LP の秒 (1T、札なし → 根だけ):
  - 縮んだ問題: temuka 460 → 281、square41 453 → 211、bab6 225 → 126、jarama 122 → 72、supportcase10 162 → 105、opm2-z10-s4 139 → 94。
  - 延びた問題: square47 305 → 410、ns1760995 120 → 209。
- 根の LP は temuka 281 → 76 秒 (4T) など縮むが、600 秒の中では下界・解・解けた数に出ない。
- 600 秒の時点の比べ (同じ / 根だけが良い / 札なしが良い、最小化として):
  - 4T 28 問: 下界 16 / 6 / 6、解 11 / 6 / 6。
  - 1T 28 問: 下界 12 / 5 / 10、解 14 / 6 / 2。
  - どちらの向きにもそろわない。
- ほぼ全部の問題が 600 秒の時間切れなので、根の LP の得は全体の秒に表れない。HEAD5 の判断で閉じた (12-27)。根の LP の差の大きい 6 問の種 2・3 は、始めてすぐ止めた (行なし)。
- 途中で台が 2 回再起動し、2.80 GHz から 2.10 GHz の台に替わった。同じ問題の 2 腕は同じ台にそろえ、片方だけ書かれた行は取り除いて解き直した。
- bohle の最大メモリ: 1T の札なしは memory_limit (9183 MB)、根だけは time_limit (8682 MB)。4T はどちらも time_limit (9258 MB と 9175 MB)。
