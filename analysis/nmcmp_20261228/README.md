# native-milp・HiGHS との比べ (79 問、2026-12-28)

- 問題: native-milp の公開の報告が使った MIPLIB の 79 問 (開発に使われた 40 問と、使われていない 39 問)。
- 版: ENOMOTO は 8337328007 (FINALDROP・LAGDD=3・INTPROBE=a・HEURBUD=l の前)、native-milp は公開リポジトリをソースから build したもの、HiGHS は 1.16.1。
- 同じ台 (4 コア) で問題ごとに 3 つを続けて回し、順番は回す。60 秒、相対ギャップ 1e-4、各 1 回。
- native-milp は PolyForm Noncommercial なので、コードは読まず、動かした結果と公開の報告だけを見た。

比は (秒 + 10) の幾何平均で、時間切れは 60 秒と数える。ENOMOTO を 1 とする。

| | 解けた数 (ENOMOTO / native-milp / HiGHS) | native-milp の比 | HiGHS の比 |
|---|---|---|---|
| 4T 79 問 | 59 / 42 / 49 | 1.32 | 1.30 |
| 4T 使われていない 39 問 | 27 / 17 / 24 | 1.39 | 1.24 |
| 1T 79 問 | 53 / 37 / 43 | 1.25 | 1.14 |
| 1T 使われていない 39 問 | 24 / 14 / 21 | 1.37 | 1.15 |

- 既知の答えとの食い違いは 0 (`sum.py` が印を付ける)。control30-3-2-3 の公開の最適値 -17.2566 は、0-1 列が 9.2e-6 だけ整数から外れた点の値で、
  整数を厳密に取った最小は 1.26528 (この問題の行列は全部非負なので、支配されない点だけを残す列挙で求めた)。
- ほかが解けて ENOMOTO が解けないのは、1T・4T とも mod011 (HiGHS だけ)。
- 負けの調べ: opt1217 (analysis/opt1217_20261228)、mod011・graphdraw-domain・cost266-UUE (analysis/lbgap3_20261228)、control30 (analysis/control30_20261228)、
  小さい問題のノードの速さ (analysis/smallnode_20261228)。解のない neos859080・stein45inf は未着手。
- 手元の道 (scratchpad) を書いた台本のままなので、回し直すときは道を直すこと。
