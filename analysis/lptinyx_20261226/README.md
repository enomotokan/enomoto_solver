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

## 2. 1T・600 秒・種 2
(回している途中)
