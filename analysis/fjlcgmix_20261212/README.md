# FJLCG: FJ・Local-MIP のスレッドの時間を、FJ・Local-MIP・解探し向きの LCG で成果配分する (2026-12-12、HEAD5 経由の利用者の承認)

試作 `ENOMOTO_MIP_FJLCG` (既定は切)。コードは `src/mip/fjlcg.rs` と `src/mip/prechain.rs` の worker。

## 0. きっかけと方針

- chromaticindex1024-7 では、前処理の LCG が FJ・Local-MIP より先に解 4 を見つけ、そのまま閉じた。制約がきつく実行可能な点を見つけるのが難しい
  0-1 の問題では、LCG がヒューリスティクスとして強い。
- 利用者の案は「0-1 の問題では FJ・Local-MIP のスレッドの代わりに LCG を回す」。HEAD5 から、決め打ちの判定 (0-1 かどうか) をせず成果で配る形を
  提案し、承認された。

## 1. 形 (`l`)

- 置き場: 4T の既定の FJ・Local-MIP のスレッド = PRECHAIN の連鎖の worker (既定の `PRELCG=APQJUK` の `A` で `PRECHAIN=ebLib`)。前処理の途中から
  根のカットのループの終わりまで回る。
- 腕: FJ (FJ2)・Local-MIP・解探し向きの LCG・(BLOCKLNS があればその塊の腕)。今の配分 (解がないうちは等分、解が出たら先導に 0.75) の代わりに、
  成果 ÷ 秒の Thompson 抽出で 1 切れずつ選ぶ (`fjlcg::Alloc`)。
  - 腕ごとに θ ~ Beta(成果の和 + 1, 回数 − 成果の和 + 1) を引き、θ ÷ (1 切れの秒の平均) の最大。まだ回していない腕を先に。
  - 成果: そのスレッドの最良の解の改善の相対の量 (`lcgprimal::rel_imp`、最初の解は 1)、LCG が閉じたら 1。1 切れで 1 まで。
  - 割り引き (analysis/lcgprimal_20261211 の 11 節): 新しい暫定解 (ほかのスレッド・主の解を受け取ったときも) で見込みを戻す (統計を事前に戻す)。
    問題の版が替わったときも戻す。閾値・率は置かない。
- 解探し向きの LCG (`fjlcg::PLcg`): 専用の LCG のスレッドとは別の探索役 (探す問題の定義域から作る)。
  - 暫定解がない間は LCGPRIMAL の腕 1 の target phase。phase の初めは目的の良い側の境界 (目的が 0 の列は種で上下を選ぶので、スレッドごとに違う)。
  - スレッドの最良の解ができたら、phase をそれに置く (暫定解の周り)。
  - 1 回は再スタート 1 回 (自然な単位)、手間の予算は FJ の 1 切れと同じ秒 (`ENOMOTO_T_MIP_FJ_MIX_SLICE`、`MIXSLICE` なら直前の FJ の秒)。
  - 連続列の残る葉は LP で確かめる (`lcgthread::solve_leaf`、証明の行は右辺に数値誤差の見積もりを足した安全側)。
  - 閉じたら (tainted でなく確かめられない葉もないときだけ) その腕を止める。
- 記録 (`ENOMOTO_MIP_LOG`): スレッドの終わりに `MIP: FJLCG (PRECHAIN thread k): 腕ごとの 良くした回/回 gain 成果の和 in 秒; resets 戻した回;
  LCG calls 回 solutions 解 closed 閉じた回`。

## 2. まだしていないこと (次の段)

- LCG の腕が閉じた (探す問題でスレッドの最良より良い解がない) ことを主に知らせる道。探す問題は前処理の途中の版や FJ_P3 の問題なので、
  そのまま主の証明には使えない。主の問題の版と同じとき・打ち切り値が主の暫定解と同じときに限って渡す形を考える。
- 学んだ節の共有 (今の取り決めの道: 前処理の LCG の節は `lcg_give_clauses` で worker へ。worker の LCG の節を主・前処理の LCG へ渡す道はない)。
- 1T: FJ・Local-MIP の窓の時分け (`PRECHAIN` の `Y` の一切れ、`fj_lmip_mix`) に同じ配分を当てる形。
- README 11 節 (lcgprimal) の改善の部品の配分に、この配分をまとめる。

## 3. 動作確認 (4T、120 秒、種 1)

| 問題 | 既定 | `l` | `l` の記録 |
|---|---|---|---|
| chromaticindex512-7 | 最適 4、14.9 秒 | 最適 4、14.0 秒 | 3 本のうち 2 本で LCG の腕が閉じた (FJ が先に解、LCG は解 0) |
| bnatt400 | 最適 1、8.4 秒 | 最適 1、8.4 秒 | 前処理で決まる (腕は数回ずつ) |

## 4. 計測 (`run.py`)

- 腕: `def_t4`・`l_t4`。問題の組: `p58`・`lcgproof`・`hard` (rel240d で解なし・解が悪い問題と名指し: roi5alpha10n8・CMS750_4・germanrr・
  satellites2-60-fs・bab2・trento1・chromaticindex1024-7・bnatt400)、その全部 76 問の 4 分け `shard0`〜`shard3` (`shards.json`、19 問ずつ)。
- 例: `OPENBLAS_NUM_THREADS=1 PYTHONPATH=<ビルド> python analysis/fjlcgmix_20261212/run.py s<k> def_t4,l_t4 1 shard<k> 600`

## 5. 確かめ

- `l` の 1T・4T で fuzz の一式 (対称 2 本・rcbig・comboharm の 7 本 (fuzz_objint 2 本を含む)・cargo test) が誤答 0、cargo test 523 本が通った。
- check_default は全部一致 (既定の道筋は基準と同じ)。

## 6. 計測 (4T、種 1、600 秒) の途中まで

- s0 (FPUQ、583d3491b、7ba8eda1c): 38 行、crash 0、最適値の食い違い・実行不能の取り違えなし、600 秒前の time_limit なし。
  両腕最適 16 問。time_limit 3 問: bppc4-08 (53 / 52)、neos-3555904-turama (−34.7 / −41.4)、satellites2-60-fs (def −16 / l −10、l が悪い。
  l の LCG は 3 本とも解 0、calls 15〜17、約 17 秒)。遅くなった: neos-911970 24.2 → 102.7 秒、wachplan 109 → 169、mc11 17.9 → 26.0、
  neos-1456979 250 → 282。速くなった: 10teams 4.7 → 3.4、drayage 1.7 → 0.8。
- s1 (HeYZ、b6efc709c、78da1f0e3): 38 行、crash 0、食い違いなし。時間の幾何平均 l/def 1.016。gen-ip002 は l だけ最適 (393.5 秒)。
  roi5alpha10n8 (両方上限) −39.06 → −45.99 (l が良い)。l が遅い: 30n20b8 11.8 → 21.6 秒、timtab1 16.9 → 25.0 秒。
- s2 (GtSC、4a113a6d3、de31fa676): 38 行、crash 0、食い違いなし。両腕最適 16 問。trento1 (両方上限) 5190601 → 5189731。l が遅い: blend2 0.3 → 5.5 秒、
  gen-ip054 184 → 293 秒、mas74 84 → 95 秒、CMS750_4 61 → 69 秒。
- s3 (GMaZ、583d3491b、ad029f024): 38 行、crash 0、食い違いなし。両腕最適 14 問、l だけ最適 2 問 (chromaticindex1024-7: l 28.9 秒 / def 時間切れ、
  ran14x18-disj-8: l 506 秒 / def 時間切れ)、def だけ最適 0 問。

### まとめ (76 問、4T、種 1、600 秒)
- 両腕最適 59 問 (最適値の食い違いなし)、l だけ最適 3 問 (chromaticindex1024-7・gen-ip002・ran14x18-disj-8)、def だけ最適 0 問。
- どちらかが解いた 64 問の時間の幾何平均 l / def は 1.024 (600 秒で頭打ち、1 秒未満は 1 秒)。
- 1.5 倍を超えて違った問題: l が速い chromaticindex1024-7 (600 → 28.9)・gen-ip002 (600 → 393.5)・neos-2978193-inde (29.1 → 18.6)・
  supportcase26 (385.9 → 210.2)・drayage-25-23 (1.7 → 1.0)。l が遅い neos-911970 (24.2 → 102.7)・blend2 (1 → 5.5)・bnatt400 (4.1 → 10.2)・
  physiciansched6-2 (8.1 → 21.7)・30n20b8 (11.8 → 21.6)・gen-ip054 (184 → 293)・wachplan (109 → 169)。
- 見立て: 解ける問題の数は増える (3 問、うち 2 問はきっかけの型 (chromaticindex) と同じ 0-1 の制約のきつい問題)。代わりに、FJ・Local-MIP で
  早く解が出る問題で、LCG の切れが根までの時間を食う形の遅れがある (時間の幾何平均で 2.4%)。遅れの多くは根が短い問題 (blend2・bnatt400・
  physiciansched6-2) なので、LCG の 1 回 (再スタート 1 回) が FJ の 1 切れより長い時の手間の数え方を確かめたい。

## 7. 遅れの件 (HEAD5 の判断: 手間の数え方を直してから GAPALLOC の腕に)

- blend2 (4T、60 秒): 既定 2.47 秒、l 2.52 秒 (計測の 0.3 → 5.5 秒は再現しない)。
- neos-911970 (4T、200 秒、2 回ずつ): 既定 30.7・18.0 秒、l 37.5・29.3 秒。FJ・Local-MIP のスレッドは全部で 0.07〜0.66 秒しか回らず、LCG の腕が
  使ったのは 0.02〜0.16 秒。遅れは LCG の手間ではなく、早い時刻に出た解 (LCG の腕の解を含む) が違って木の道筋が変わったため (既定自身も 2 回で
  30.7 秒と 18.0 秒)。LCG の 1 回の手間の数え方の直しは要らない見込み。根の短い問題の遅れは 4T の揺れと道筋の違いとして扱う。
