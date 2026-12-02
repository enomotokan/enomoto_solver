# candabl: 既定の候補 cand の部品の切り分け (親 HEAD5 の依頼)

rel240 (analysis/rel240_20261202 §8・summ_before.txt) で、既定の候補 cand (DEPDROP=s・ROWDOM=1・GFRST=1・VB_RELAX=1) は
問題によって def より大きく遅れ、また def で解けない問題を解いた。どの部品のせいかを分ける。

## 1. やり方

- 版: 固定の版 de61ce3414 (rel240 と同じ worktree `/home/user/es_rel240`。拡張は de61ce3414 の src で作ったもの、check_default 全部一致)。
- 設定 (cfg.py): def・cand と、pX (def に部品 X だけ足す)・mX (cand から X だけ外す)。X は D = DEPDROP=s、R = ROWDOM=1、G = GFRST=1、V = VB_RELAX=1。
- 計画 (plan.py → plan.json): 13 組 × 10 設定 = 130 回、600 秒。同じ (問題, スレッド, 種) の 10 設定は続けて回す。
  - 遅れ: cbs-cta 4T (種 1〜3)、neos-4738912-atrato 4T。
  - 1T で def だけ解けた: ns1830653・neos-4738912-atrato・gmu-35-40・netdiversion。
  - 4T で cand だけ解けた: CMS750_4・chromaticindex512-7・wachplan・gen-ip054・netdiversion。
- 回し方: worktree にこのフォルダーを写し、`timeout 6900 python run.py` (止まったら同じ命令で続きから) → res.jsonl。集計は `python summ.py`。

## 2. 結果

(計測中)
