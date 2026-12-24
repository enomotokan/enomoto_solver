# 前処理の内訳の取り直し (直した版、WORSE から渡った重い問題) — 2026-12-24

HEAD5 の依頼: 前処理の速さの直し (prebreak.md、ad618a149) を入れた版で、WORSE から渡った重い例の前処理の内訳を取り直し、
残りの上位を道筋一致の条件で続ける。利用者の方針「メモリ周りをギリギリまで最適化」から、列・行の全長の走査・写し・作り直し
(衝突グラフの作り直し、analysis/effaudit_20261204/root.md の E など) を先に見る。前処理の 5% か全体の 1% に届くものだけ。
FJ の手間の数え漏れは CONFLEVELS が見ているので重ねない。

## 1. やり方

- 版: 先端 78269e8f9 をフレームポインタ付きで組んだもの (/home/user/es_prof)。1T・種 1。
- `prebreak2/rec.sh`: perf record (cpu-clock 999 Hz) で、`ENOMOTO_MIP_DEBUG_PRETIME=stop`・`_FINE` を付けて根の前で止める。
- 集計は `prebreak/ana.py` (外側の presolve_mip_depth の下の見本だけ) → `prebreak2/ana_heavy5.out`。段ごとの秒は `prebreak2/pretime_heavy5.txt`。

## 2. 段ごとの秒 (PRETIME、入れ子の段は親にも入る)

| 問題 | 前処理 | 大きい段 | 衝突グラフ `clq_build` |
|---|---|---|---|
| neos-4805882-barwon | 30.3 | probe@re 26.2 (enum_rec 21.1・enum_leaf 2.1) | 0.03 |
| ex10 | 46.8 | probe@re 37.1 (enum_rec 33.6) | 0.03 |
| ns1760995 | 201.6 | probe 86.5 (enum_rec 85.8)・probe@re 41.0 (enum_rec 39.7)・clqext 49.5 | 0.23 |
| cryptanalysiskb128n5obj14 | 46.6 | fj_early 28.9 (CONFLEVELS の受け持ち)・probe@re 11.9 | 0.21 |
| neos-4322846-ryton | 43.4 | (perf で) presolve_vbclq_e 64% (VB01 のサブ MIP)・prelcg::round 20% | 0.09 |

- 衝突グラフの作り直し (effaudit の E) は、5 問とも前処理の 1% 未満 (EFFFIX の `c` で隣接を Vec にした後)。今回の基準に届かないので触らない。
- 秒の大半は行の列挙 (enumerate_rows::rec の伝播) で、数えている手間そのもの。減らすには列挙の量を変える (道筋が変わる) ので、WORSE が測る PRBEXT の天井の話になる。

## 3. 葉 (perf、前処理の見本に対して)

| 問題 | update_activity_mark | propagate_impl | その他の 1% 以上 |
|---|---|---|---|
| barwon | 39.6% | 31.3% | 葉の表の作り直し (U64Map の reserve_rehash) 3.8%、probe_replace の (u32,bool,u32,bool) の表 1.8%・並べ替え 1.3% |
| ex10 | 43.4% | 43.4% | propose_lower 3.1% |
| ns1760995 | 34.4% | 44.0% | propose_* 9.3%、ceil・floor 5.2% |
| cryptanalysis | 25.5% | 35.1% | probe_sweep 7.4%、probe_replace 3.7%、(u32,u32) の並べ替え 2.0%、ticks::total 2.0% |
| ryton | — | 43.6% | 単体法 (VB01 の中) |

メモリの写し・作り直しで 5% に届くものはない。最大の葉 `update_activity_mark` (列の行ごとの活動量の足し引き) のメモリの置き方だけ試した。

## 4. 試作: 活動量を行ごとの構造体に並べる (入れない)

- 6 本の配列 (`min_act`・`min_err`・`min_inf`・`max_*`) を `Vec<[ActSide; 2]>` (片側 24 バイト: 有限部分・補償の項・無限の項の数) にまとめた。
  更新 1 回で行ごとに触るキャッシュ線が 3 本から 1〜2 本になる見込み。式と足す順は同じ (手間は全回一致)。差分は `prebreak2/acts_aos.patch`。
- 前処理の秒 (`presolve_ab.py`、同じ台で交互に 3 回、平均。`prebreak2/presolve_ab_acts.jsonl`):

| 問題 | 前 | 試作 | 比 |
|---|---|---|---|
| neos-4805882-barwon | 21.48 | 22.59 | 1.052 |
| ex10 | 39.38 | 41.45 | 1.053 |
| ns1760995 | 132.59 | 136.96 | 1.033 |
| cryptanalysiskb128n5obj14 | 17.65 | 15.77 | 0.894 |
| neos-4322846-ryton | 13.17 | 13.74 | 1.043 |
| physiciansched3-4 | 6.94 | 6.80 | 0.981 |
| neos-2746589-doon | 7.17 | 7.23 | 1.007 |
| nw04 | 3.65 | 3.47 | 0.951 |
| neos-4165869-wannon | 6.99 | 6.97 | 0.997 |
| mzzv42z | 4.86 | 4.98 | 1.026 |

- 重い 3 問 (列挙が主) で 3〜5% 遅くなった。伝播 (propagate_impl) は行の片側の 2 つの値を続けて読むので、前の並べ方で足りていて、
  構造体にすると 1 行が 48 バイトになり線をまたぐ行が増えたのが効いたと推測 (確かめていない)。入れない。
- ryton は前の版どうしでも手間が回ごとに違う (53.27・51.08・53.34)。VB01 のサブ MIP の止めが秒によると推測 (この直しとは別)。

## 5. まとめ

- 道筋を変えずに前処理の 5% に届くメモリ周りの無駄は、この 5 問には見つからなかった。
- 残りは、列挙の量 (WORSE の PRBEXT の天井)、ryton の VB01 のサブ MIP、cryptanalysis の早い FJ (CONFLEVELS)、
  ns1760995 のクリーク行の拡張 (clqext 49.5 秒、手間を数えていない: CONFLEVELS の表でも clqext は CPU 22.3 秒 / 手間 0)。
