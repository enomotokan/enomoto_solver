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

## 2. 切り分け

(再現の形が分かってから)
