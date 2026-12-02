# 0-1 計画 (pseudo-Boolean) 専用の局所探索ソルバーとの比べ (2026-12-02、作業中)

CP-SAT 第 1 段 (analysis/cpsat_20261202/README.md) では、整数だけの問題 (bin+int 87 問) の 4 スレッドで、CP-SAT のほうが暫定解の見つけ方で上だった
(PI 0.306 対 0.427)。そこで、0-1 の局所探索で強いと報告されているソルバー (PB competition や論文で強いもの) を当方の既定と比べ、
学べる仕組みを探す。

## 1. 候補のソルバーとライセンス

| ソルバー | 出典 | ライセンス | 使い方 |
|---|---|---|---|
| NuPBO | Chu・Cai・Luo・Lei・Peng, CP 2023 (github.com/filyouzicha/NuPBO) | LGPL-2.1 | ソースからビルドして比べる (外部の道具として呼ぶだけ。当方のコードには入れない) |
| DeciLS-PBO | Jiang ほか, Frontiers of Computer Science (github.com/jiangluyu1998/DeciLS-PBO) | MIT | ソースからビルド。改善の出力と種の引数を足した (decils_trace.patch) |
| LS-PBO (の改良版) | Lei・Cai・Luo・Hoos, SAT 2021。ParLS-PBO のリポジトリの Code/LS-PBO-improve | 表示なし | 比べに使わない (ライセンスの表示がない。NuPBO が LS-PBO を元にした後継) |
| ParLS-PBO | shaowei-cai-group/ParLS-PBO (並列版) | 表示なし | 使わない (並列で、1 スレッドの比べの外。ライセンスの表示もない) |
| LS-PBO の元のリポジトリ (zhendonglei/LS-PBO) | — | — | 空のリポジトリ |

- どれも同梱のバイナリは使わず、ソースから g++ -O3 でビルドした (静的リンクの指定は外した)。ソースは /home/user/pbls_src (リポジトリの外)。
- NuPBO の入力は wecnf (重み付き CNF に PB の係数を持たせた形)。NuPBO 同梱の opb2wecnf (OPB → wecnf) を使う。

## 2. MPS → OPB (mps2opb.py)

- 0-1 の列はそのまま。上下限のある一般整数は 2 進で 0-1 に直す (幅が 2^20 を超える列・上下限のない列・連続の列があれば変換しない)。
- OPB は整数の係数だけなので、行・目的関数ごとに 10^d (d ≤ 9) をかけて整数にする。ならなければ変換しない。
- 目的値の戻し方と、元の列の値への戻し方を 対応.json に残す。PB の解き手の最後の解は元の MPS の列の値に戻し、元の問題で破れと目的値を確かめる。

## 3. 計測 (run.py・summ.py)

- 問題: cpsat_20261202 の kinds の bin (49 問) と int (43 問) のうち、変換できたもの。
- {当方の既定 1 スレッド, NuPBO, DeciLS-PBO} × 種 1、60 秒。同じ台で回す。参考に CP-SAT の 1 スレッドの行 (cpsat_20261202、別の台) を並べる。
- PB の解き手の時刻は子プロセスの起動から (wecnf の読み込みを含む)。当方は求解の呼び出しから (MPS の読み込みを含まない)。

(結果はこれから)
