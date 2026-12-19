# DWSCAN の文献の要点 (読むだけ、2026-12-11)

調べた担当 (この台の下請け) の要約を、数字の出典つきで写す。dagstuhl・rwth-aachen (GCG の公式マニュアル・Gamrath の修士論文) などは
この環境のネットワークで読めず、optimization-online の preprint と GitHub の scipopt/gcg の doc・src で読んだ。確かめられないものはそう書く。

## 1. Bastubbe・Lübbecke・Witt (SEA 2018) — https://optimization-online.org/2018/02/6485/

- 制約 18 本以下の小さな 20 問 (bpp・彩色・cpmp・cflp・gap・vrp、MIPLIB3 の flugpl・mod008・p0033)。凸包にする制約の部分集合を 2^|I| 通り全部 GCG で解いた (100 万超の緩和、約 100 時間)。
- 出る下界の値は少ない (bpp1: 4096 通りで 5 種、vrp1: 262144 通りで 20 種)。多くの組み方は LP と整数最適値の中間、ギャップをほぼ閉じる組は少数。bpp・彩色・vrp では大半が LP と同じ (最弱)。
- 効く: ナップサック (KNA)・ビンパッキング (BIN) の制約を凸包にしたとき。効かない: 集合分割・パッキング・被覆、基数制約、不変ナップサックを 1 本だけ凸包にしても上がらない (Geoffrion の結果どおり)。
- Bergner らの 38 問への拡張では、1 本だけ凸包にして下界が上がる制約があったのは 12 問。
- 「DW の下界が LP より強かった割合」「ブロック数・つなぐ行の数との関係」の数値は報告されていない (図だけ)。

## 2. Bergner・Caprara・Ceselli・Furini・Lübbecke・Malaguti・Traversi (Math. Prog. 149, 2015) — https://optimization-online.org/2012/09/3614/

- MIPLIB2003 の 23 問 + MIPLIB2010 の 16 問 = 39 問 (密度 0.05〜5%、非零 2 万以下、離散変数 20% 以上、構造が既知の問題は除く)。
- hMETIS のハイパーグラフ分割で約 1500 の分解: つなぐ列なし (row-net、k=2〜20)、つなぐ行・列の両方 (k=2〜9 程度)、つなぐ行の少ないもの。
- スコアは枠 (つなぐ行・列) の面積の割合。小さいほどギャップをよく閉じ、速い。ブロックが密なほど閉じるギャップは減る。
- 根で閉じたギャップの平均 (表 3): MIPLIB2003 で DWR auto 62.5%・全分解の最良 77.2%・CPLEX 12.2 の根 (カットあり) 68.6%。MIPLIB2010 で 50.3%・55.7%・34.3%。
- DW の下界が CPLEX の根を上回った: 2003 で 16/23、2010 で 11/16 (同じ値がほかに 4)。DWR auto が LP を全く改善しなかった: 10/39 (aflow40b, glass4, harp2, opt1217, tr12-30, gmu-35-40, m100n500k4r1, neos-686190, pigeon-10, rococoC10)。
- 90% 以上閉じた例: fiber, p2756, mkc, set1ch, pp08a, vpm2, rout, noswot, mcsched, reblock67, mine-90-10, macrophage など。
- 同じ下界に届く時間で DW が CPLEX より速かったのは 3 問だけ (rout, noswot, mcsched。CPLEX が数千〜数百万の節点を要した問題)。CPLEX の 100 倍以内は約 52〜56%。最適まで解き切る比較はしていない。

## 3. Gamrath・Lübbecke (SEA 2010) と GCG — https://optimization-online.org/2010/03/2556/

- GCG 0.7 (分解は利用者が与える)。cpmp (ブロックは同一でない): SGM で GCG 220 秒・SCIP 294 秒、時間切れ 9 対 19 (ナップサック専用の価格付けで 84 秒・時間切れ 1)。
- ビンパッキング (同一ブロックを集約、Ryan–Foster 分枝): 540 問を合計 90 分未満。各大きさの全問を、SCIP が最初の 1 問を解くより短い時間で解く。
- 段の形の資源配分 (人工的に 32 行・64 行ずつブロック化): 70 問で SCIP 5 問・GCG 56 問を解き、約 4 倍速い。

## 4. Khaniyev・Elhedhli・Erenay (IJOC 30(3), 2018)、Kruber・Lübbecke・Parmentier (CPAIOR 2017) (要旨だけ)

- Khaniyev ら: 分割の代わりにモジュラリティのコミュニティ検出 (ブロック数を前もって決めない)。MIPLIB2003/2010 で既存の最良と同程度の下界に、多くはより短い時間で届く。構造が見つかった割合は確かめられない。
- Kruber ら: 「GCG がこの分解で SCIP に勝つか」を学習で予測。スライドの要約では 131 問 (構造あり 99・なし 32) のうち GCG が勝ったのは 34 (本文では確かめられない)。
- 関連: Basso・Ceselli (MPC 2023) が MIPLIB の分解 3.1 万個をデータとして公開。

## 5. GCG の検出の考え方

- 制約を master (つなぐ行) かブロックに、変数をブロック・つなぐ列・master だけの変数に分ける。型は diagonal、bordered (つなぐ行だけ)、arrowhead (行と列)、staircase (隣のブロックだけを列でつなぐ)。
- 部分的な分解の池に検出器を繰り返し当てて完成させ、スコアで 1 つ選ぶ。検出器: consclass (制約の分類 (型・名前・非零の数) ごとにまとめて master に)、hrg/hrcg/hcgpartition (hMETIS)、connected (残りの連結成分)、staircase_lsp・stairheur、mastersetpart/pack/cover、isomorph、dbscan、mst など。
- スコアの既定は spfwh: max white (ブロックにも枠にも入らない面積) を最大に、master が集合分割・基数制約だけで 2 ブロック以上なら 0.5 を足す。ほかに border area・classic。文書自身が「どのスコアも十分に検証されていない」と書く。
- 集約 (同一ブロック): discretization と aggregation が有効なとき、ブロックの中と master 制約の両方で係数が同じになる変数の対応を bliss の自己同型で見つける (bliss がなければ並びまで同じときだけ)。300 行・300 列を超えるブロックでは集約を調べない。連続変数のある問題の discretization は試作扱い。

## 6. 要点 (この調べに効くところ)

- DW の下界が LP より強いのは、ブロックが整数性ギャップの大きいナップサック型 (ビンパッキング・cpmp・gap・cflp) を持つとき。ブロックが全単模、または集合分割・被覆・基数制約だけなら凸包が LP と同じで上がらない。
- 通常の MIP に時間で勝つのは、それに加えて分枝カットが大量の節点を要する問題。一般の MIPLIB では、下界は 7 割前後の問題で CPLEX の根以上だが、時間で勝つのは 1 割未満 (Bergner ら)。
- 同一ブロックが多い型 (ビンパッキング・彩色) では集約と Ryan–Foster 分枝で大差で勝つ。
- 枠が大きい (つなぐ行が多い)・ブロックが密・ブロックが 1 つで大きいものは、閉じるギャップが減るか価格付けが重い。
