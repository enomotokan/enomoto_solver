# STAGEEFF: 根の後の重い段を、成果で配る (2026-12-07〜08)

背景は analysis/stuck240_20261207/README.md の 3〜5 節 (型 C「根の後の重い段」)。既定は切 (`ENOMOTO_MIP_STAGEEFF` が無いか `0`/`off`)。

## 1. stuck240 のログで見た段の使い方 (種 1)

| 問題 | 段 | 使った秒 | 得たもの |
|---|---|---|---|
| dano3_3 4T (1T も同じ) | GAP1 u (打ち切り値つき LP プロービング) | 60.3 (上限 = 時間上限の 1 割) | LP 145 本、固定 19、下界は上がらず。木はその後 25 秒で終わる |
| physiciansched6-2 4T | GAP1 u | 59.4 | LP 556 本、固定 7、下界は上がらず (1T は FP が早く最適を出し無関係) |
| tbfp-network 4T | 根の発見法 (ROOTCAP h の枠 877 秒、1 本 351 秒) | 並列 sub-MIP「root reduced cost」が 351 秒使い切って解なし | 主のスレッドは 215〜466 秒待つだけ。locks が 157 秒に 25.89 を出していた |
| mzzv11 4T / uccase12 4T | GAP1 u | 60.1 / 25.9 | — |
| cmflsp50-24-8-8・neos-5188808-nattai・opm2-z10-s4・rmatr200-p5・trento1 | 根の発見法 | 58〜169 | — |

## 2. 作ったもの (src/mip/solver.rs)

- 物差し: 残りの仕事 W = (相対ギャップ g, 暫定解なしなら 1) × (大域の定義域でまだ固定されていない整数列の割合 φ)。成果 = ln(W0/W)。下界の上がり・暫定解の改善・固定が同じ単位に入る。
- 効率は LCGBANK の `o` (eff_share) と同じ形: 腕ごとに「自分の成果 / 自分の秒」。木の腕は、根ではまだ木が無いので「その段の前の求解 (LP・カット・前の発見法)」の成果 −ln W0 と秒 (solve の始まりから) で代える。
- 規則: 段の成果が 0 の間は段の前と同じ秒まで (事前 1/2、LCGBANK と同じ)。成果があれば取り分 share = e_s/(e_s+e_T)、段の秒 > share × (段の秒 + 前の秒) で止める。閾値なし。1T・4T 同じ規則。
- 前の成果が 0 (暫定解なし・固定なし、W0 = 1) のときは比べられないので止めない。
- 既存の上限 (GAP1 u の時間割合、ROOTCAP) は外側の上限として残す。
- 字: `g` = GAP1 u の候補ごとに判定して止める。`h` = 根の発見法のうち軽くないものを飛ばす、と並列 sub-MIP の待ちを 20 ms ごとに判定して `abort_now` で止める。
- ログ: `MIP: STAGEEFF {g|h}: stop after ...`、`MIP: STAGEEFF h: stopping n of m parallel sub-MIPs after waiting ...`、`... skipped (STAGEEFF h)`。
- 触った所: `lp_probe_cutoff` (GAP1 u)、根の発見法の始まりと `heur!` の中、`join_submips` の待ち、ROOTCAP の終わり。Gm3w (sub-MIP の手数、型 A) には知らせ済み。

## 3. 600 秒の比べ (res.jsonl、summary.py)

10 問 × 1T・4T × 種 1・2 × def・gh、計 80 回。比は gh の秒 / def の秒 (解けない方は 600 秒とする)。

| 問題 | 1T 種1 | 1T 種2 | 4T 種1 | 4T 種2 | 何が効いたか |
|---|---|---|---|---|---|
| dano3_3 | 190.5→133.9 | 177.7→122.5 | 162.7→107.5 | 149.2→85.7 | g: GAP1 u が 60 秒→約 4.4 秒で止まる |
| mzzv11 | 66.6→65.0 | 63.3→63.7 | 103.3→44.4 | 102.4→36.7 | g: 4T の GAP1 u 60 秒が 0.4 秒に (種 2 は GAP1 u に入らず) |
| physiciansched6-2 | 27.5→27.8 | 26.6→29.4 | 19.2→18.5 | 25.7→46.6 | 4T 種 2 の損は揺れ (下記) |
| tbfp-network | TL/TL | TL/TL | TL→**341.0** | **419.3**→TL | h の待ちの打ち切り: 勝ち 1・負け 1 (下記) |
| trento1・rmatr200-p5・opm2-z10-s4・neos-5188808-nattai・uccase12・cmflsp50-24-8-8 | TL | TL | TL | TL | 根の発見法は短くなる (rmatr200 4T 150→43 秒、nattai 4T 41〜120→7〜15 秒、trento1 4T 51→14 秒) が、600 秒では解けず。暫定解・下界は上下まちまち |

解けた数: 1T def 6・gh 6、4T def 7・gh 7。幾何平均の比: 1T 0.969、4T 0.883、全体 0.925 (n=40)。

- physiciansched6-2 4T 種 2 (×1.82): gh の回は Local-MIP が 43562.5 を先に出し、既存の S3GAP が RENS を飛ばした (def の回は RENS が最適 43561.5 を出して根で終わった)。STAGEEFF h は止めていない。その後の GAP1 u は成果 0 のまま 14.4 秒 (段の前と同じ秒) で止まった (既定なら最大 60 秒)。4T の揺れで、STAGEEFF の損ではない。
- tbfp-network 4T: 種 1 は待ちを 99 秒で打ち切って木に入り 341 秒で最適 (def は 600 秒で解けず)。種 2 は待ちを 132 秒で打ち切ったが、def では同じ「root reduced cost」sub-MIP が 313 秒に最適 24.163 を出しており、gh は木でそれに届かず時間切れ。**並列 sub-MIP の打ち切りは、もう少しで出る解を捨てることがある** (賭けの両側)。
- cmflsp50-24-8-8 は暫定解が無いので W0 = 1、前の成果 0 で STAGEEFF は働かない (2 節の決まり)。

## 4. P58 の損の確かめ (res_p58.jsonl、p58_summary.py)

analysis/bigbound_20261207/runp58.cmd の 58 問 × 1T・4T × 種 1〜3 × def・gh、60 秒、計 696 回。

| | 解けた def | 解けた gh | ずらし幾何平均 (秒+1) def | gh | 比 |
|---|---|---|---|---|---|
| 1T (174 組) | 125 | 126 | 10.79 | 10.70 | 0.993 |
| 4T (174 組) | 142 | 143 | 7.22 | 7.14 | 0.990 |

問題ごと (種 3 つのずらし幾何平均の比) で 1.15 を超えたもの:
- 10teams 4T ×2.18 (4/5/4 秒 → 5/12/13 秒): def は並列の「root reduced cost」sub-MIP が 3.5 秒で最適 924 を出す。gh は h の成果 0 のまま段の前の秒 (0.73 秒) を超え、待ちを 0.2 秒で打ち切ってその sub-MIP を止め、木で 924 を探し直す。tbfp-network 種 2 と同じ形。1T は 60/60、60/16、9.5/60 秒で揺れが大きい。
- mc11 4T ×1.28: h が RINS などを飛ばし、根の後の暫定解が 11855 でなく 12066。木での詰めが遅れた。
- 速くなった側: h80x6320d 1T ×0.62、blend2・nu25-pr12・rout・pk1・markshare_4_0・neos-3083819-nubu・qnet1 の 4T (×0.67〜0.87)。

P58 では g はほとんど働かず (neos-860300 の 1 回)、働いたのは h。

## 5. まとめと見立て

- **g (GAP1 u)** は勝ちだけ: dano3_3 は 4 回とも ×0.57〜0.70、mzzv11 4T は ×0.36〜0.43。P58 ではほぼ働かないので損もない。
- **h** は根の発見法を短くするが、**並列 sub-MIP の待ちの打ち切り**が賭けになっている。勝ち (tbfp-network 4T 種 1) と負け (tbfp-network 4T 種 2、10teams 4T) が同じ形で出る。止めた sub-MIP がもう少しで解を出すかどうかを、成果 0 の間の事前 1/2 では見分けられない。
- 次の案 (作っていない): (a) `h` を「発見法を飛ばす」と「待ちを止める」に分ける。(b) 待ちを止める代わりに、sub-MIP を走らせたまま木に入る (木の側で後から解を受け取る)。(b) なら tbfp-network 種 2 と 10teams の損は消える見込みだが、スレッドの割り当てに触るので Gm3w (型 A) とぶつかる。
- 細かい点: `stopping 0 of 1 parallel sub-MIPs` (もう終わっていた) の行が出る。動きには影響なし。

## 6. 確かめ

- cargo test 474 件すべて通過、check_default 全部一致 (STAGEEFF を入れたコミットで)。
- 本当の 1T・4T の fuzz (fuzz.sh = analysis/fuzzthreads_20261207/fuzz_default.sh に `ENOMOTO_MIP_STAGEEFF=gh` を足したもの): 15 本とも bad 0・不一致 0、THREADS-SEEN は 1 と 4 (fuzz_t1.out、fuzz_t4.out)。

## ファイル

- run_t.py (analysis/liftexpl_20261207/run_t.py の写し、KEEP に STAGEEFF・GAP1 u・根の発見法・木の始まり)、tags.json、args.sh (600 秒の 80 回)、args_p58.sh (P58 の 696 回)、summary.py、p58_summary.py、fuzz.sh。
- logs/ と fuzz_logs/ はコミットしない。

## 7. `g` を既定にした (2026-12-08、親の依頼・利用者の承認)

- `ENOMOTO_MIP_STAGEEFF` の既定を `g` にした。`0`・`off` で前の形、`gh` などは今までどおり指定で入る。`h` は試作のままで、Gm3w の型 A の結果の後に作り直す。
- 確かめ:
  - cargo test 475 通過。
  - check_default 全部一致。
  - 本当の 1T・4T の fuzzthreads 15 本で誤答 0・不一致 0 (default_g/fuzz_default_t1.out・t4.out)。
- P58 (60 秒、種 1、既定 (`g`) と `off`、res_p58g.jsonl、`python p58_summary.py res_p58g.jsonl off def`):

| | 解けた off | 解けた def | ずらし幾何平均 off | def | 比 |
|---|---|---|---|---|---|
| 1T (58) | 41 | 41 | 10.84 | 10.88 | 1.004 |
| 4T (58) | 48 | 47 | 7.16 | 7.43 | 1.033 |

  - `g` が GAP1 u を止めた回は 0。GAP1 u が回ったのは beavma・exp-1-500-5-5・gt2・khb05250・neos-3083819-nubu で、どれも自分で終わった。
  - 1T は、解けた 41 問のうち 39 問で節点数まで同じ。違った misc07・timtab1 は GAP1 u が回っていない (時間で決まる道の揺れ)。
  - 4T の悪い側 5 問 (mas76 ×2.5・noswot・30n20b8 (解けた→時間切れ)・dcmulti・physiciansched6-2) を種 1〜3 で回し直した (res_p58g_re.jsonl)。結果は両方向に出た。
    - mas76 は 12.1/11.8、10.6/7.5、8.9/12.7 秒 (def/off)。
    - 30n20b8 は、種 2 で off が時間切れ、種 3 で def が時間切れ。
    - 15 組のずらし幾何平均比は 1.112。どの組でも `g` は止めていない (physiciansched6-2 種 2 の GAP1 u は 5.6 秒で自分で終わった)。
  - よって 4T の差は揺れで、`g` は P58 では働かない (中立)。
