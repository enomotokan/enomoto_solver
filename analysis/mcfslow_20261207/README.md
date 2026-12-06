# 網 (MCF) の構造の検出が遅くなる件 (親 HEAD5 の依頼、利用者の承認、12-07)

EwwjY の PRELCG の F (analysis/prelcg_20261206 の 9 節) で、chromaticindex1024-7 の前処理に固定 4 本を返した後の問題では、既定の道の網の検出
(`build_prestruct` → `mcf::extract` → `extract_repaired` → `missing_node_rows`) に 31 秒かかっていた。

台本: `run.py` (組は tags.json)、`cmpdiag.py` (前の形と直した形の網の検出の比べ)。同じ機械、1T。
診断 `ENOMOTO_MIP_MCF_TIME` (既定では出さない、動きは変えない): 網の検出の段の秒と、`extract_flow` の数え (作った品種・小さいとして消した品種・入れた行の延べ数・最大の品種) を出す。

## 1. 再現と、遅い所

`ENOMOTO_MIP_PRELCG=F`、chromaticindex1024-7、1T・種 1:

| 段 | F の後 | 既定 |
|---|---|---|
| `extract_base` (元の検出) | 9.96 秒 | 0.015 秒 |
| `missing_node_rows` の `extract_flow` | 8.57 秒 | 0.005 秒 |
| 補った問題での `extract_base` | 8.25 秒 | 0.015 秒 |

3 回とも `extract_flow` (流量保存の行を品種にまとめる、SCIP の `extractFlow`) で時間を使う。1 回の中の数え:

| | F の後 | 既定 |
|---|---|---|
| 流量の候補の行 | 67583 | 67583 |
| 品種を作った回数 | 12770 | 18423 |
| 作り終えて小さいとして消した回数 | 12768 | 18422 |
| 品種に入れた行の延べ数 | 3443 万 | 1.8 万 |
| 最大の品種の行の数 | 15794 | 15 |
| 秒 | 9.9 | 0.004 |

- 品種を作り終えるたびに、行の数が `MINNODES` (3) 未満か、その時点の最大の品種の `MINCOMNODESFRACTION` (0.5) 倍未満なら消す。
  消すと、行と列は品種の外に戻る (状態は作る前と同じ)。
- F の後の問題では、品種が数千行まで育ってから小さいとして消され、同じかたまりの別の行から作り直すことを 1 万回以上繰り返す。大きさの 2 乗の手間。
- 既定の問題では品種がどれも小さい (最大 15 行) ので目立たない。
- この形は SCIP の `sepa_mcf.c` の `extractFlow` と同じ (2190 行目、作り終えたところで `nnodes < MINNODES || nnodes < MINCOMNODESFRACTION * maxnnodes`
  なら `deleteCommodity`。消した行は `rowcommodity = -1` に戻す)。
- 先に疑った「品種の裏返し (`invert_commodity`) を毎回全部の行・列にかける」は、裏返しが 0 回で外れだった (試した直しは取り下げた)。

## 2. 直し (`ENOMOTO_MIP_MCF_SKIPTRIED`、既定で使う、`=0`・`off` で前の形 (SCIP と同じ)。src/mip/mcf.rs)

- 小さいとして消した品種に入っていた行は、それ以後、品種を始める行にしない。ほかの品種が育つときに取り込むのは今までどおり。
- 消した品種は状態を元に戻すだけ (何も残さない) で、同じかたまりの別の行から始め直しても、ほぼ同じ小ささでまた消される。
- 決め打ちの値はない。結果が前と全く同じになる保証はない (別の始めの行からなら大きく育つ品種がありうる) ので、3 節で網を並べた。

F の後の chromaticindex1024-7: 品種を作った回数 12770 → 106、入れた行の延べ数 3443 万 → 22.9 万、最大の品種 15794・残した品種 2 は同じ。
網の検出は合計 27 秒 → 0.28 秒、求解は 39.5 秒 → 13.2 秒 (1T・60 秒、どちらも最適)。

## 3. 網の比べ (前処理の後の検出の診断 `ENOMOTO_MIP_MCF_REPAIR_DIAG=x`、前の形 `SKIPTRIED=0` と直した形)

19 の場合 (mcf_cuts_20261028 で網が見つかった 6 問、mcfrepair_20261130 の 10 問、chromaticindex 2 問の既定と PRELCG=F) で、検出の結果
(品種・弧・節点・矛盾の度合い・網・補った行) は 18 で同じ。

| 問題 | 網 | 検出 + 補いの秒 (前 → 直した後) |
|---|---|---|
| chromaticindex1024-7 (PRELCG=F) | なし (inconsistent、品種 2) | 26.32 → 0.19 |
| chromaticindex512-7 (PRELCG=F) | なし (品種 1) | 6.20 → 0.08 |
| neos-5049753-cuanza | なし (品種 2) | 2.57 → 1.30 |
| bab2 | なし | 0.14 → 0.03 |
| neos-2075418-temuka | なし | 0.19 → 0.22 |
| mc11・h80x6320d・beasleyC3・tavua・khb05250・fiber・nu25-pr12・lotsize・tr12-30・timtab1・exp-1-500-5-5・kasai | 見つかる (同じ網) | 0.000〜0.001 で同じ |
| chromaticindex512-7・1024-7 (既定) | なし | 0.01〜0.04 で同じ |

- 違ったのは neos-5114902-kasavu だけで、前処理の後の行の数がすでに違う (同じ設定で 2 回回しても 951333・951720 / 951216・951483 と揺れる。
  前処理が時間で区切られるため)。どの回も網は見つからない (inconsistent、品種 196)。直しによる違いではない。

## 4. 確かめ

- cargo test 466 通過。
- check_default・fuzz 7 本 × 1T・4T: `check_default.out`・`fuzz_default.out` (台本 `fuzz_default.sh`)。
