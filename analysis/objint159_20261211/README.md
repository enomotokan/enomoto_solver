# fuzz_objint 種 159 の 4T の not_solved の調べ (2026-12-11、HEAD5 の依頼、Ei45)

発端: analysis/lcgbank1t_20261210/README.md の末尾の節 (FinV)。4T の fuzz 一式 (`fuzz_t4.out`) で fuzz_objint の種 159 だけが
「not_solved」(目的値 0.10000000000000028、HiGHS は最適 0.1)。種 159 だけを 6 回解き直すと、既定でも 6 回中 4 回 not_solved、
LCGBANK=pieqo6R で 6 回中 2 回。12-09 の treef_20261209/fuzz_def_t4.out では 0 件。

## 1. 再現 (この台では出ない)

台: Intel Xeon @ 2.10GHz・4 コア・15 GB (FinV の台は lcgbank1t の行の cpu 欄で 2.30GHz と 2.10GHz の 2 種)。
`OPENBLAS_NUM_THREADS=1`、`ENOMOTO_*` は全部外し、fuzz.sh と同じく `ENOMOTO_MIP_THREADS=4`・`ENOMOTO_MIP_REL_GAP=1e-9`。
台本 `rep.py` (種 159 を同じプロセスで n 回、`fuzz_objint.ours` と同じ呼び方で解く)。

| 版 | 形 | 結果 |
|---|---|---|
| 先端 c6c01244c | rep.py 10 回 | optimal 10 (目的値 0.10000000000000028、9 回はノード 0・1 回はノード 3) |
| 先端 c6c01244c | rep.py 100 回 | optimal 100 |
| 先端 c6c01244c | rep.py 100 回、4 コアに忙しいループ 6 本を重ねる | optimal 100 |
| 先端 c6c01244c | `fuzz_objint.py 1000 0` (4T) を 3 回 | bad 0 が 3 回 (optimal 967・infeasible 33) |
| 先端 c6c01244c | `fuzz_objint.py 1 159` を別々のプロセスで 20 回 | optimal 20 |
| 先端 c6c01244c | rep.py 50 回、`ENOMOTO_MIP_LCGBANK=pieqo6R` | optimal 50 |
| ef94022c3 (12-11 02:48、FinV の 5+R・6+R の版) | rep.py 30 回 | optimal 30 |

先端と FinV の fuzz (12-11 07:10 のコミット) の間の src の変更は TREEGIVE (既定は切) だけなので、版の違いでは説明しにくい。
not_solved を返す所は src/mip に多数 (solver.rs の `finish(NotSolved)`、mod.rs の 2523・2636 行の「解はあるが証明できない」など) で、
ログなしでは絞れない。FinV の台の fuzz_logs/t4/fuzz_objint.log (コミットしていない) の種 159 の部分と、解き直しに使った命令・版を FinV に頼んだ。

### 1.1 FinV の版では出る

FinV の返事 (ビルド c41d3bcf2、OPENBLAS などの指定なし、ほかの計測なし) を受けて c41d3bcf2 をこの台でビルドすると、`fuzz_objint.py 1 159` を
別々のプロセスで 12 回 → not_solved 3、rep.py 30 回 → not_solved 11。どれもノード 3 で終わり、ログの終わりは次の 2 行:

```
MIP: POLISH_FINAL: the shared best value 9.9999998889e-2 is better than the main thread's incumbent 1.0000000000e-1 at the end of the tree search; deciding at the final polish
MIP: WARNING: the shared best value 9.9999998889e-2 is better than the returned solution 1.0000000000e-1 at the end; not reporting optimality
```

先端で出ないのは、12-10 に既定にした根の PRELCG (c1a45c4d4) が根で解き切るため (先端の 10 回中 9 回はノード 0)。先端でも
`ENOMOTO_MIP_PRELCG=0` (と `ROOTLCG=0`) で木に入れると 30 回中 6〜8 回 not_solved。`ROOTLCG=0` だけでは出ない。木に入る道筋では先端にも残っている。

## 2. 切り分け

二分 (`git bisect run`、作業木で各版をビルドし、`ENOMOTO_MIP_PRELCG=0 ENOMOTO_MIP_ROOTLCG=0` で種 159 を 4T で 20 回、not_solved が 1 回でもあれば悪い):
12-09 の 4T の fuzz で 0 件だった 2d08fc3d5 (良い) から c41d3bcf2 (悪い) まで。

| 版 | 20 回の結果 |
|---|---|
| 379808dd8・ed257fe9c・ae0dddefa・e2ba3b9ca・8b4db3b1c | optimal 20 |
| 88c44084c | not_solved 4 |
| 4fc55d211 | not_solved 8 |
| dd1134632 | not_solved 5 |
| **56f7d1301** (最初の悪い版) | not_solved 5 |

56f7d1301 は「HIGHSFIX 2 組目」(HNG2): DOMCOL の許容・受け入れ時の研磨 (POLISH_NEED)・元の問題での確かめ (ORIGCHK)・整数の LP 解のノードの分枝
(INTNODE_BRANCH)。先端で PRELCG=0・ROOTLCG=0 のうえ印を 1 つずつ外して 30 回ずつ:

| 外した印 | 結果 |
|---|---|
| (なし) | not_solved 8 |
| `ENOMOTO_T_POLISH_NEED=0` | optimal 30 |
| `ENOMOTO_T_MIP_INTNODE_BRANCH=0` | optimal 30 (木に入る形が変わり、この道筋に来ない) |
| `ENOMOTO_T_MIP_ORIGCHK=0` | not_solved 7 |
| `ENOMOTO_T_DOMCOL_WORST_ABS=0` | not_solved 11 |

## 3. 仕組み

1. 従のスレッドが、研磨していない暫定解 (目的値 0.0999999989、許容の中の違反の分だけ低い) を共有の最良値に置く。
2. 主は同じ形の解を受け取る場で研磨し (HIGHSFIX の POLISH_NEED)、0.1 で暫定解にする。従の解は「良くない」として受け取らない
   (`a solution from another thread was rejected (objective 9.9999998026e-2)`)。
3. 木の終わり (solver.rs の `join_workers` の後) で、共有の最良値が主の暫定解より良いので、`POLISH_FINAL` の `g` の形で「最後の研磨の確かめで決める」
   に回す (`rph_sb`)。
4. 最後の研磨 (`finish`) では、主の暫定解に受け入れ時の研磨の印 (`WarmMark::Polished`) があるので研磨し直さず (`Kept`)、研磨の LP の許容の漏れ
   W ([`POLISH_TOL_LEAK`]) は 0 のまま。
5. 最後の守り (共有の最良値と返す解の比べ) の許容は max(1e-9 |z|, W) = 1e-9 で、差 1.1e-9 が越えて NotSolved を返す。

HIGHSFIX の前は、主も研磨しない解を受け取り、最後の研磨で LP を解いて W が付いていたので、この差は許容の中で最適になっていた。
返す値 (0.1) は正しく、誤答ではない (最適を言えないだけ)。

## 4. 直し (`ENOMOTO_T_POLISH_NEED_FINAL`、既定 1、`=0` で前の形)

src/mip/solver.rs の `finish` の最後の研磨: 主の暫定解が受け入れ時に研磨済み (`Polished`) でも、木の終わりに共有の最良値の判定を最後の研磨に回した
とき (`rph_sb` がある) だけは、研磨の LP を解いて W を付ける。`rph_sb` が付くのは、主に届かなかった共有の最良値が主の暫定解より良いときだけなので、
ふつうの回の手間は変わらない。

確かめ ([check.out](check.out)、[check.sh](check.sh)):

- 種 159 (4T): 先端・PRELCG=0・ROOTLCG=0 で 40 回 → optimal 40 (`=0` にすると not_solved 11)。既定で 20 回 → optimal 20。
- cargo test 514 通過。check_default 6 問とも一致 (先端の基準)。
- HIGHSFIX の fuzz 一式 (analysis/highsfix_20261211/fuzz.sh、本当の 1T・4T、比べ先 highspy 1.16.1): smallcoef 以外は 1T・4T とも誤答 0。
  smallcoef は 1T 134 (HIGHSFIX の記録の直した後と同じ)、4T 139。4T は `=0` でも 139 で、入れ替わった 2 種 (860・654) は直しの有無に関わらず
  10 回中 2 回・7 回ずつ外れる 4T の揺れ (どちらの形でも同じ割合)。
- fuzz_objint 1000 本、4T、PRELCG=0・ROOTLCG=0 を 3 回: bad 0 が 3 回。
- 決定性 ([det.py](det.py)、1T、smallcoef の 10 種と objint の 10 種を別々のプロセスで 2 回): 20 種とも状態・目的値・ノード数が一致。
