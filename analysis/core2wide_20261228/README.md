# core2wide: ENOMOTO_MIP_CORE2=1 の広い確かめ (2026-12-28、HEAD5 の依頼、CORE2 の手伝い、Gkoa)

CORE2 (session_01HrNYnKEcwf6yNuY3rL7ppk) の役 `ENOMOTO_MIP_CORE2=1` を確かめる。既定は off で、4T では専用スレッドを 1 本使う。
LCG で目的の矛盾 (core) を集めて下界を上げる役。commgap_20261228 で残った 33 問のうち、CORE2 が自分で測る 11 問を除いた問題で、既定と並べる。

## 条件

- 版: 9d5589b728 (CORE2 の指定。push 済み)。worktree /home/user/es_c2 で release build。途中で版は替えない。
- 4T・600 秒・種 1、`ENOMOTO_MIP_REL_GAP=1e-4`。既定 (`def`) と `ENOMOTO_MIP_CORE2=1` (`core2`) を同じ台で交互・直列に流す (問題ごとに先後を入れ替える)。
- 台本は `run.py` (commgap_20261228/run.py の写し)。作業表は `jobs_main.json`、結果は `res_main.jsonl`、ログは `logs/` に置く。
- 下界が良くなった問題は種 2 も流す (`jobs_s2.json`、同じ版)。
- 種 1 の 1 回だけなので、採否ではなく候補選びとして読む (CORE2 の注意)。

## 問題の選び方

1. commgap の 41 問のうち、res_cg.jsonl (版 92308572d2、rel_gap 1e-4) で 600 秒以内に終わらなかった 33 問から始める。
2. CORE2 が自分で測る 11 問を除く。除いたのは puriri、academictimetablesmall、kakapo、map16715-04、splice1k1、proteindesign121、map10、brazil3、traininstance2、ns1644855、doon で、残りは 22 問。
3. 目的の列の型を MPS から分けた (`../commgap_20261228/sel_core2.py` → `sel_core2.txt`)。分けは整数・展開・混合の 3 つ。
   CORE2 は「整数とみなせた連続列」も使うため、型だけでは決めない。22 問をそれぞれ 60 秒・`CORE2=1v` で流し (`jobs_probe.json` → `res_probe.jsonl`)、
   ログの `MIP: CORE2: start/end/not applicable` と cores の数で、働くかを見た。
4. 本番に入れたのは次の 2 つにあたる 14 問 (上限 15 問)。
   - 根が遠い群 (commgap README 3a 節): rahue・co-100・nattai。niemur は not applicable なので除いた。
   - 60 秒で cores が 1 以上集まった問題: blp-ic98・csched007・turama・nexp-150・proteindesign122・radiationm18・satellites2-40・satellites2-60-fs・uct-subprob・peg-solitaire-a3・temuka。

### 60 秒の試しの走で外した問題

| 問題 | 外した理由 |
|---|---|
| niemur | not applicable (目的の 2 列が連続で、整数にできない) |
| n3div36・toguru・supportcase42・s250r10・savsched1 | 働いたが、60 秒で cores 0 |
| neos-848589 | **CORE2 で止まらない**。60 秒の上限で、外側の 210 秒で殺された。CORE2 の行は 1 本も出ていない。既定では 60.5 秒で正常に終わる。CORE2 に送った |
| supportcase19 | **CORE2 で 41 秒に memory_limit**。目的の項は 142 万。MEMCAP が 38.4 秒に止めた。既定では 61.2 秒で time_limit、最大 RSS 4264 MB。CORE2 に送った |

既定と比べた 60 秒の走は `res_probe.jsonl` の札 `probe0`。

## 読み方 (CORE2 が分けて記録してほしいと挙げた点)

- 600 秒の終わりの全体の下界と暫定解の差 (def → core2)。解けたか、解けた時間。
- 役の lb が木の下界 (tree) を越えた最初の秒。ログの `MIP: CORE2:` の途中の行で lb > tree となった最初の行から取る。
- rests が多いのに lb が伸びていた問題。これは配分の失敗で、専用スレッドが休みすぎていたことを示す。
- 暫定解が既定より悪くなった問題、ノード数が減った問題。どちらも専用スレッドを 1 本取られた害として読む。
- 正しさ: 下界が既知の最適値 (rel240c の solu.json) を越えたか、解なしと誤ったか、panic・固まりがあったか。見つけたらすぐ CORE2 に知らせる。
