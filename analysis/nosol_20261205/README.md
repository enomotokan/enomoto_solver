# nosol: rel240c で今の既定が最後まで暫定解を出せなかった 28 問の分類 (2026-12-05)

親 (HEAD5) の依頼 (利用者の承認済み)。rel240c (600 秒・種 1) で、今の既定 (def) が暫定解を出せなかった問題を、理由ごとに分ける。
実行不能の 3 問 (fhnw-binpack4-4・neos-2075418-temuka・neos-3988577-wolgan) は除いた。コードは直していない。調べと分類まで。

## 0. やり方

- **対象 (28 問):** rel240c で def_t1 か def_t4 の少なくとも片方が解なしの問題 (rows.py の `P`)。
  - def_t4 に解があって def_t1 に無い問題 (cmflsp50-24-8-8・csched008・germanrr・irish-electricity・rd-rplusc-21・s100) は 1 スレッドで回した。
  - ほかは 4 スレッドで回した。
- **計測 (run.py → res.jsonl・logs/):**
  - 今の先端 (82d2b716e・96d3b934f。2 つの間の違いは analysis/ だけ) で、600 秒・種 1・既定を 1 回ずつ回した。
  - 環境は `ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_TRACE_INC=1`。
  - 機械は Intel Xeon @ 2.30GHz・16 GB・4 コア。rel240c の分担 8 (physiciansched3-3 など) は 2.10GHz の機械だった。
  - rel240c の先端は cur-3ebfad861 (12-04)。その後に入った既定の変更:
    - LSBOOST の既定を od → o にした (c40352b0a)。
    - 多前線法の MF_STREAM・MF_POOL_GROW を既定 1 にした (7696026c0)。
    - G5SEQ_CONT の直し (ef5408d9b、既定オフ)。
- **ログの読み取り:**
  - parse.py → parse.txt・parse.json: 段ごとの内訳と、解探しの部品。
  - tree.py → tree.txt: 木の中の解探しの反復の割合。
  - 内訳の秒の取り方:
    - 前処理は、外の時計 (solve_mip の入口から) と内の時計 (前処理の後から) の差で取った。差は TRSTAT の行から取り、TRSTAT の行が無ければ終わりの行との差で取った。
    - ほかの段は、内の時計の段の印 (根の LP を解き始めた・根の LP・ROOTCAP・after root heuristics・tree search) の差で取った。
- **ほかのソルバーの記録 (others.py → others.txt):**
  - Mittelmann の 6 ソルバー: analysis/gap_others_20261203。秒は 0.79 で割って手元相当に直した。
  - 手元の HiGHS 4T・SCIP 1T。
  - CP-SAT の 60 秒: analysis/cpsat_20261202。
  - rel240c の v021 (PyPI 0.2.1)。
- **追加の確かめ (lsb.py → lsb.jsonl):** 今回だけ解が出た 4 問を、rel240c のときの既定 `ENOMOTO_MIP_LSBOOST=od` で 200 秒ずつ回した (§3)。

## 1. 結論 (先に)

28 問を 6 つの型に分けた。数字は問題の数。

| 型 | 問題 | 何を直せば解が出そうか |
|---|---|---|
| **R. 実行不能 (2)** | cryptanalysiskb128n5obj14・neos-3402454-bohle | 対象から外すべき (MIPLIB で Infeasible)。直すことはない。obj14 は COPT・Optverse・HiGHS が実行不能を証明している |
| **L. 今回は解が出た (4)** | app1-2・neos-2746589-doon・neos-3656078-kumeu・physiciansched3-3 | 4 問とも Local-MIP が最初の解を出した。doon・kumeu・physiciansched3-3 は、rel240c の後の LSBOOST の既定 od → o で直った (od では 200 秒で解なしと確かめた、§3)。app1-2 は od でも解が出るので揺れ |
| **A. 根から出られず、解探しが一度も回らない (5)** | neos-5104907-jarama・ns1644855・s100 (1T)・square47・supportcase19 | 根の LP・根のカットが 600 秒を使い切り、早い FJ/Local-MIP を含めて解探しが 1 つも走らない。(1) LP を待たずに FJ/Local-MIP を別スレッドで先に回す、(2) カットの上限を「少なくとも 8 回」より優先する、(3) 根の LP を内点法で速くする (ipmprof)、(4) 4T でメモリの守りが FJ と根の LP の同時実行の写しを断る件 (square47・supportcase19) |
| **B. 根の解探しが時間に負ける大きい問題 (3)** | rail01・rail02・gfd-schedulen180f7d50m30k18 | 根の LP とカットが重く (rail02 は根の LP 96 秒 + カット 209 秒)、根の解探しは ROOTCAP で削られる。木は 4 ノードしか進まない。根の LP の速さ (内点法・EFFFIX) と、根の解探しの予算の取り方 |
| **C. 実行可能性が組み合わせとして難しい (9)** | bab2・bab6・cryptanalysiskb128n5obj16・highschool1-aigio・neos-1354092・ns1952667・peg-solitaire-a3・supportcase22・triptim1 | 根も木も回るが、FJ/Local-MIP の違反が残る (最少で 1〜151 行)。RENS の sub-MIP は Infeasible か打ち切り。LCGFJ (全体の LCG で 0-1 の割り当てを作ってから FJ・Local-MIP) が当たりそうなのは crypt16・highschool・peg・ns1952667・bab2/6 (CP-SAT が解く問題を含む)。triptim1 は G5SEQ の後退とは別に 4T でも解なし |
| **T. 1 スレッドでだけ解なし (5)** | cmflsp50-24-8-8・csched008・germanrr・irish-electricity・rd-rplusc-21 | rel240c の def_t4 では解がある。1T では木の中の解探しが LP の反復の 0.3〜3% しかなく (csched008 0.35%・rd-rplusc 2.7%・germanrr 3.1%)、repair が違反 2.4〜20 まで寄せて止まる。v021 の 1T は csched008 (357 秒)・rd-rplusc (175 秒) で解を出しているので、この 2 問は 1T の後退 |

見込みの順の候補 (§5 に詳しく):

1. **根の LP・カットの間に FJ/Local-MIP を別スレッドで回す (型 A・B)。** jarama・ns1644855・square47・supportcase19・s100 は、解探しが 1 つも走らないまま終わっている。CP-SAT は 60 秒で jarama・ns1644855・square47・rail01・rail02 に解を出しており、LP なしの探しで届く問題がある。
2. **根のカットの時間の上限を、「少なくとも 8 回」の決まりより優先する (型 A)。**
   - jarama: カットの 1 回目で、カットを付けた LP の解き直しが時間切れを 4 回繰り返し、約 350 秒を使った。
   - ns1644855: 根の LP の後、カットの回が上限 60 秒に対して 370 秒まで続いた。
3. **4T のメモリの守りの写しの見積り (square47・supportcase19。reg4t の続き)。** 写しを断られて、根の LP は二段解法だけで解いており、FJ の写しも断られている。
   - square47 は内点法 + クロスオーバーだけなら 4T で 118 秒で根の LP が解ける (ipmprof)。
   - supportcase19 は内点法の停滞 (ipmprof の候補 6) も要る。
4. **1T の木の中の解探しの割合 (型 T)。** 暫定解が無いうちは、潜りや Local-MIP の割合を上げる。csched008・rd-rplusc の 1T は v021 からの後退。
5. **LCGFJ (型 C)。** 違反が少数の行に残る 0-1 の問題に当たりそう。
6. **内点法の直し・EFFFIX (型 A・B)。** 根の LP の秒が減る分だけ、解探しに時間が回る。rail01/02・ns1644855・square47・supportcase19・s100・gfd・irish。

## 2. 問題ごとの表

内訳は秒。「+」はその段の途中で 600 秒に達したこと。CP-SAT は 60 秒、Mittelmann の数字は 600 秒相当に直した秒 (>600 は越え)、「解あり×」は 7200 秒で解けないが解はある、「解なし×」は 7200 秒で解なし。

| 問題 | 型 | T | 前処理 | 根の LP | 根のカット | 根の解探し | 根の残り | 木 | ノード | 今回の解 | 違反の最少 (Local-MIP の行) | COPT | CP-SAT 1T・4T | v021 1T・4T |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| app1-2 | L | 4 | 5 | 1 | 66 | 9 | 45 | 475 | 4838 | **-41 (56 秒、Local-MIP)** | — | 11 | なし・なし | なし・なし |
| bab2 | C | 4 | 14 | 12 | 55 | 50 | 4 | 465 | 739 | なし | 151 | 解あり× | なし・なし | なし・なし |
| bab6 | C | 4 | 14 | 9 | 112 | 50 | 6 | 409 | 1722 | なし | 96 | 解あり× | なし・なし | なし・なし |
| cmflsp50-24-8-8 | T | 1 | 1 | 1 | 90 | 36 | 0 | 473 | 7447 | なし | repair 20.0 | 1918(>600) | なし・なし | なし・解 67s |
| cryptanalysiskb128n5obj14 | R | 4 | 87 | 12 | 69 | 51 | 4 | 376 | 44 | なし | 55 | 不能 7799 | —・— | なし・なし |
| cryptanalysiskb128n5obj16 | C | 4 | 97 | 15 | 71 | 60 | 4 | 354 | 62 | なし | 51 | 266 | 解・解 | なし・なし |
| csched008 | T | 1 | 0 | 0 | 0 | 7 | 0 | 593 | 104661 | なし | repair 2.4 | 539 | 解 23s・なし | 解 357s・解 17s |
| germanrr | T | 1 | 5 | 3 | 10 | 23 | 0 | 559 | 20712 | なし | repair 5.0 | 解あり× | なし・なし | なし・解 263s |
| gfd-schedulen180f7d50m30k18 | B | 4 | 51 | 65 | 84 | 129 | 14 | 258 | 4 | なし | 105 | 77 | なし・解 56s | なし・なし |
| highschool1-aigio | C | 4 | 16 | 20 | 86 | 69 | 65 | 344 | 56 | なし | 50 | 1129(>600) | 解 21s・解 10s | なし・なし |
| irish-electricity | T | 1 | 21 | 74 | 18 | 111 | 0 | 376 | 101 | なし | repair 点なし (1412 行) | 2470(>600) | なし・解 10s | なし・解 137s |
| neos-1354092 | C | 4 | 3 | 3 | 43 | 46 | 1 | 503 | 2845 | なし | 234 (local search 40) | 154 | なし・なし | なし・なし |
| neos-2746589-doon | L | 4 | 10 | 3 | 7 | 54 | 1 | 525 | 5203 | **2073.6 (17 秒、Local-MIP)** | — | 11 | なし・解 32s | なし・なし |
| neos-3402454-bohle | R | 4 | 52 | 24 | 290 | 181 | 0 | 53 | 1 | なし | 11 | 解なし× | —・— | なし・なし |
| neos-3656078-kumeu | L | 4 | 8 | 4 | 146 | 8 | 165 | 269 | 5 | **-12928.6 (57 秒、Local-MIP)** | — | 解あり× | 解 26s・解 2s | なし・解 25s |
| neos-5104907-jarama | A | 4 | 18 | 129 | 453+ | — | — | — | 0 | なし | (回らず) | 解なし× | なし・解 40s | なし・なし |
| ns1644855 | A | 4 | 9 | 321 | 270+ | — | — | — | 0 | なし | (回らず) | 13 | なし・解 28s | なし・なし |
| ns1952667 | C | 4 | 18 | 0 | 9 | 32 | 0 | 540 | 5314 | なし | 33 | 38 | なし・なし | なし・なし |
| peg-solitaire-a3 | C | 4 | 3 | 1 | 3 | 10 | 1 | 583 | 5709 | なし | 5 | 23 | なし・なし | なし・なし |
| physiciansched3-3 | L | 4 | 24 | 23 | 131 | 63 | 129 | 231 | 24 | **3280505 (104 秒、Local-MIP)** | — | 2572(>600) | なし・解 19s | なし・なし |
| rail01 | B | 4 | 12 | 25 | 248 | 98 | 59 | 158 | 4 | なし | 40 | 261 | なし・解 13s | なし・なし |
| rail02 | B | 4 | 19 | 96 | 209 | 96 | 114 | 65 | 4 | なし | 40 | 249 | なし・解 37s | なし・なし |
| rd-rplusc-21 | T | 1 | 13 | 0 | 9 | 11 | 0 | 567 | 23678 | なし | repair 0.78 | 48 | なし・なし | 解 175s・解 62s |
| s100 | A | 1 | 31 | 547 | 21+ | — | — | — | 0 | なし | (回らず) | 解あり× | なし・なし | なし・解 35s |
| square47 | A | 4 | 57 | 542+ | — | — | — | — | 0 | なし | (回らず) | 解あり× | 解 44s・解 29s | なし・解 380s |
| supportcase19 | A | 4 | 58 | 542+ | — | — | — | — | 0 | なし | (回らず) | 48 | なし・なし | なし・なし |
| supportcase22 | C | 4 | 6 | 5 | 166 | 88 | 58 | 277 | 4 | なし | **1** | 解なし× | なし・なし | なし・なし |
| triptim1 | C | 4 | 15 | 15 | 33 | 58 | 6 | 473 | 4 | なし | 123 | 9 | なし・なし | なし・なし |

- 「今回の解」の秒は solve_mip の入口からの秒 (res.jsonl の first_solution_time)。
- 「違反の最少」は、早い FJ/Local-MIP の `least violated rows` (4T)。1T では Local-MIP が単独の行を出さないので、`repair` の残りの違反 (量) を書いた。
- rel240c の def の 4 設定との比べ (rows.py):
  - def_t4 にだけ解がある: cmflsp (100 秒)・csched008 (19 秒)・germanrr (11 秒)・irish (403 秒)・rd-rplusc (106 秒)・s100 (169 秒)。この 6 問を 1T で回した。
  - v021 に解があり def に無い: csched008 1T・rd-rplusc 1T・square47 4T・kumeu 4T。

## 3. 型 L: 今回は解が出た 4 問 (rel240c との違い)

- rel240c の def は、1T・4T とも 4 問すべて解なしだった。今回の 4T では 4 問とも、Local-MIP が最初の解を出した。最初の解の時刻 (内の時計) と、その後の更新:
  - app1-2: 51 秒に -41 を出し、これが最適値。COPT は 11 秒。
  - doon: 6.7 秒に 3945 を出し、RINS・木で 2073.6 まで下げた。
  - kumeu: 48.6 秒に -12003 を出し、Local-MIP の更新が続いて -12928.6 まで下げた。
  - physiciansched3-3: 79.7 秒に 3278505 を出した。
- rel240c の後で、Local-MIP にかかわる既定の変更は LSBOOST の od → o (DDFW の寄付 d を外す。c40352b0a、12-05) だけ。
- 確かめ (lsb.py → lsb.jsonl、LSBOOST=od・4T・種 1・200 秒、同じ機械・同じ先端):

  | 問題 | od (rel240c の既定) 200 秒 | o (今の既定) 600 秒の最初の解 |
  |---|---|---|
  | neos-2746589-doon | 解なし | 17 秒 |
  | neos-3656078-kumeu | 解なし | 57 秒 |
  | physiciansched3-3 | 解なし | 104 秒 |
  | app1-2 | 63 秒に -26 (FP の段 3 の LS) | 56 秒に -41 |

- 読み:
  - doon・kumeu・physiciansched3-3 の 3 問は、LSBOOST の d を外したことで解が出るようになった。d を外した理由は krka・binpack4-48 の後退だったが、この 3 問では外した方が良い。
  - app1-2 は、od でも解が出る。rel240c で解なしだったのは、揺れか機械の違い (rel240c は別の機械) と見る。
  - rel240c の v021 は、app1-2・doon・physiciansched3-3 でも解なし、kumeu の 4T だけ 25 秒で解。

## 4. 型ごとの所見

### R. 実行不能 (2 問)

- **cryptanalysiskb128n5obj14:**
  - MIPLIB の状態は Infeasible。COPT (7799 秒相当)・Optverse (1744)・HiGHS(M) (4594) が実行不能を証明している。
  - 今回の 600 秒では、Local-MIP が違反 55 行で止まり、木は 44 ノード。
- **neos-3402454-bohle:**
  - MIPLIB の状態は Infeasible (hard)。Mittelmann の 6 ソルバーはどれも 7200 秒で解なし。
  - 4T では、メモリの守りが強分枝・サブ MIP・従のスレッド・FJ・内点法・同時実行の写しを全部断っている (288 万行)。
  - 根のカットに 290 秒、FP は ROOTCAP で 146 秒まで回り、木は 1 ノード。
- 2 問とも、解なしの数からは外すべき。初めに除いた 3 問と合わせて、rel240c の 240 問の実行不能は 5 問になる。

### A. 根から出られない (5 問)

| 問題 | 前処理の後の大きさ | 止まった所 | ほかのソルバー |
|---|---|---|---|
| neos-5104907-jarama | 25.4 万行・18.6 万列・非零 105 万 | 根の LP 129 秒 → カットの 1 回目で、カットを付けた LP の解き直し (CUTLPCAP a) が TimeLimit を 4 回 (カットを 715・357・178・89 本に減らしながら)、最後に 44 本で解けて 479 秒。2 回目は 100 秒で TimeLimit | 全ソルバーが 7200 秒で解なし。CP-SAT 4T は 40 秒で解 |
| ns1644855 | 3.1 万行・3.0 万列・非零 210 万 | 根の LP 321 秒 (二段解法 17.8 万反復。内点法は因子が上限 1 億を越えて使えない、ipmprof) → カットの 1 回目 70 秒・2 回目 118 秒 (上限 60 秒を「少なくとも 8 回」で越える) → 3 回目の分離中に 600 秒 | COPT 13 秒。CP-SAT 4T 28 秒 |
| s100 (1T) | 1.4 万行・33.5 万列・非零 130 万 | 根の LP 547 秒 (二段解法 18.9 万反復) | v021 4T 35 秒、def_t4 169 秒 |
| square47 (4T) | 2294 行・3.6 万列・非零 847 万 | 根の LP が 542 秒で終わらず。メモリの守りが同時実行と FJ の写しを断る (`copies not made: FJ 1, race 1`) | CP-SAT 29〜44 秒。v021 4T 380 秒。内点法 + クロスオーバーだけなら 4T で 118 秒 (ipmprof) |
| supportcase19 (4T) | 1.1 万行・143 万列・非零 429 万 | 同上 (FJ 1・race 1 を断る)。単独の内点法も 200 反復で収束しない (ipmprof の候補 6) | COPT 48 秒。IPX は 529 秒 |

- 5 問とも、早い FJ/Local-MIP を含めて解探しが 1 つも走っていない。tree.txt の heur_iters・dive_iters は 0。
  - 早い FJ/Local-MIP は、ns1952667 のように前処理の中で回る問題もある。しかし多くの問題では、根の解探しの段 (FP の段 3 の LS) で初めて回る。
  - そのため、根の LP やカットが終わらないと回らない。
- square47 と supportcase19 は、reg4t (analysis/reg4t_20261202 §6〜9) で調べた 4T の後退そのもの。
  - 原因はメモリの守りの写し 1 つの見積り。前処理の前の大きさで 8.1 GB と見積もっている。
  - 試作 MEMGUARD_PRE (sabxy・q) は既定オフのまま。
  - q (G5SEQ に落とす) も、1 反復が重いため、内点法へ切り替わる前に期限が来て直らなかった。
  - 今の G5SEQ_CONT の直し (時間の上限で内点法へ門を開ける、既定オフ) が、この 2 問に効くかは見ていない。
- jarama は、カットを付けた LP の解き直しが TimeLimit を繰り返す。そのたびに、本数を半分にして解き直す。
  - 1 回が約 60〜100 秒で、カットの段の上限 (60 秒) の確かめは、回の頭でしか効いていない。

### B. 根の解探しが時間に負ける大きい問題 (3 問)

- **rail01・rail02:**
  - 根のカットに 248・209 秒かかった。8 回を回り切るまで続く。
  - 根の解探しは ROOTCAP の予算 77・76 秒に削られた。rail02 では次の部品が「skipped (ROOTCAP budget)」で回っていない: vector length diving・coefficient diving・local search・repair。
  - 早い FJ/Local-MIP は 4 秒 (上限 6 秒) で違反 40 行のまま止まった。
  - RENS は固定率 0.80 で Infeasible だった。
  - 木は 4 ノード。
  - 行はほとんど等式 (rail01: E 45509・L 1334)。集合被覆ではないので、自明な解は無い。
  - COPT は 250〜260 秒相当で最適まで解く。CP-SAT 4T は 13・37 秒で解を出す。
- **gfd-schedulen180f7d50m30k18:**
  - 前処理 51 秒・根の LP 65 秒・カット 84 秒・根の解探し 129 秒で、木は 4 ノード。
  - RENS の固定率は 0.00。LP の解が整数の値をほとんど取らない。
  - Local-MIP は違反 105 行で止まった。
  - COPT は 77 秒、CP-SAT 4T は 56 秒で解を出す。
- 3 問とも、根の LP・カットの秒を減らすか、根の LP と並んで FJ/Local-MIP を長く回すのが筋。rail01/02 の根の LP は、ipmprof の内点法の改善の対象でもある。

### C. 実行可能性が組み合わせとして難しい (9 問)

根の段は 1〜2 分で抜け、木も回る。それでも違反が残る問題。

- **supportcase22:**
  - Local-MIP の違反は 1 行まで減った。
  - RENS は固定率 0.93 で 191 秒回して見つからない。
  - 木は 4 ノード (26 万行)。
  - Mittelmann の全ソルバーも 7200 秒で解なしなので、難しさは本物。
- **peg-solitaire-a3:**
  - 違反は 5 行まで減った。
  - 木は 5709 ノードで、解探しは LP の反復の 1.5%。
  - COPT 23 秒・Optverse 362 秒。HiGHS・SCIP は解なし。
- **crypt16:**
  - 違反は 51 行で、60 秒の上限まで回った。
  - LCGBANK のヒットは 0/6。
  - CP-SAT は 1T・4T とも 60 秒で解を出す。COPT 266 秒。
  - 0-1 の XOR の形の問題で、LCGFJ の第一の候補。
- **highschool1-aigio:**
  - 違反は 50 行。
  - CP-SAT は 10〜21 秒、Optverse は 23 秒で解を出す。HiGHS(M) も解あり。
  - LCGFJ の候補。
- **ns1952667:**
  - 早い FJ/Local-MIP は前処理の中で 16 秒回し (上限 60 秒)、違反 33 行で止まった。
  - LCG に 254 秒を使ったが、ヒットは 0/42。
  - COPT 38 秒。
- **neos-1354092:**
  - Local-MIP の違反は 234 行だが、根の local search では 40 行まで減った。
  - RENS は 500 ノードで打ち切り。
  - COPT 154 秒、SCIPCO は解あり。
- **bab2・bab6:**
  - 違反は 151・96 行。
  - repair も 152〜156 の違反を残す。
  - Mittelmann では 5〜6 ソルバーが解を持つ (7200 秒の中で)。
- **triptim1:**
  - G5SEQ_SCALE_CAP の後退 (1T の時間) とは別に、4T でも解なし (v021 も解なし)。
  - Local-MIP の違反は 123 行。根の LP は 15 秒で解けているので、根の LP の後退は 4T では効いていない。
  - COPT 9 秒・Optverse 43 秒。
- 9 問とも、tree.txt の解探しの反復の割合は 1.5〜30%。ALNS-CP は暫定解が無いと回らない (calls 0)。
- LCGBANK は問題によって 0〜42 回回ったが、ヒットは全部 0。

### T. 1 スレッドでだけ解なし (5 問)

- 4T では解が出る (rel240c の def_t4): csched008 19 秒・germanrr 11 秒・rd-rplusc 106 秒・cmflsp 100 秒・irish 403 秒。
- 1T では、根の解探しの後は木だけになる。木の中の解探しの割合:

  | 問題 | ノード | 解探しの反復の割合 |
  |---|---:|---:|
  | csched008 | 10.5 万 | 0.35% |
  | rd-rplusc | 2.4 万 | 2.7% |
  | germanrr | 2.1 万 | 3.1% |
  | cmflsp | 7447 | 10.5% |
  | irish | 101 | 27% |

- repair の残りの違反は小さい: rd-rplusc 0.78・csched008 2.4・germanrr 5・cmflsp 20。
- csched008 と rd-rplusc は、v021 の 1T では解が出ている (357 秒・175 秒)。1T の後退。
  - どの部品が v021 では解を出していたかは、v021 のログが無いので見ていない。
- irish の 1T は根の LP に 74 秒かかり、repair は 1412 行の違反で点を出せない (TimeLimit)。4T でも 403 秒かかる、重い方の問題。

## 5. 見込みの順の候補

| 順 | 候補 | 当たりそうな問題 | 根拠 | 関係する仕事 |
|---|---|---|---|---|
| 1 | 根の LP・カットを待たずに、FJ/Local-MIP を別スレッドで回し続ける (4T)。1T でも、根の LP の前に早い FJ/Local-MIP を一度回す | jarama・ns1644855・square47・supportcase19・s100・rail01・rail02・gfd (8 問) | 型 A は解探しが 0 回。CP-SAT が LP なしで 60 秒で解く問題が 5 問 (jarama・ns1644855・square47・rail01・rail02) | square47・supportcase19 は、メモリの守りが FJ の写しも断っている。FJ の写しの見積りを分けるのが先 |
| 2 | 根のカットの時間の上限を「少なくとも 8 回」より優先する。カットを付けた LP の解き直しにも、段の残りの時間を上限として渡す | jarama・ns1644855・rail01・rail02 | jarama はカットの 1 回目に 350 秒。ns1644855 は上限 60 秒に対して 370 秒。rail はカットに 209〜248 秒 | EFFFIX (結果を変えずに速くする) とは別。根の境界が弱くなる害があり得る |
| 3 | 4T のメモリの守りの見積り (前処理の後の大きさで見積る、MEMGUARD_PRE の s) | square47・supportcase19 | reg4t §6〜9。square47 は 4T で根の LP が終わらない (0.2.1 は 16) | MEMGUARD_PRE、G5SEQ_CONT |
| 4 | 暫定解が無い間は、1T の木の解探し (潜り・Local-MIP) の割合を上げる | csched008・rd-rplusc・germanrr・cmflsp | 解探しの反復が 0.35〜3%、repair の違反が小さい。csched008・rd-rplusc は v021 から後退 | — |
| 5 | LCGFJ | crypt16・highschool・peg・ns1952667・supportcase22・bab2/6 | 0-1 で違反が数行〜数十行に残る。CP-SAT が crypt16・highschool を解く | docs/backlog.md:603 |
| 6 | 根の LP の内点法の直し (多前線法の分解の速さ、因子の上限、停滞) | ns1644855・square47・supportcase19・rail01・rail02・s100・gfd・irish | ipmprof: square47 の分解 100 秒、ns1644855 は因子が上限を越えて内点法を使えない、supportcase19 は停滞 | ipmprof_20261204、EFFFIX |

- G5SEQ (triptim1): 1T の時間の後退の直しでは、4T の解なしは直らない見込み (4T の根の LP は 15 秒で済んでいる)。
- LSBOOST の o: 型 L の 4 問は、今の既定ですでに解が出ている。うち 3 問は d を外したことによる (§3)。

## 6. ファイル

- rows.py: 対象の 28 問と、rel240c の全行の辞書。
- run.py → res.jsonl・logs/*.log.gz: 600 秒の計測。
- parse.py → parse.txt・parse.json: 内訳と部品。
- tree.py → tree.txt: 木の中の解探しの割合。
- others.py → others.txt・others.json: ほかのソルバーの記録。
- lsb.py → lsb.jsonl: LSBOOST=od の確かめ。
