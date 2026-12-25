# rmb5t: RMB5 の `t` を抜くと P58 でどうなるか (HEAD5 の依頼 2026-12-25、XWs5)

きっかけ: neos5 の 4T の遅れの元が RMB5 の `t` だった (analysis/vsold_20261225/README.md 3.4 節)。既定を変えるかどうかの判断の材料で、既定は変えない。

- 腕: `def` = 既定 (`ENOMOTO_MIP_RMB5=wtbsgcqe`)、`not` = `t` だけ抜く (`wbsgcqe`)。比は not / def (1 未満なら抜いたほうが速い)。
- 版 `36736038e2` (作業木 `../es_c`、`cargo build --release`、lib の sha256 の頭 `2fa3205f681885f2`)。
- **`t` を抜くと戻る決め打ちの値は 2 つ**: `DEGEN_BRANCH` の重み w = 1 / (1 + 10^(−10 (r − 0.8))) の真ん中 0.8 (双対退化の度合いの平均 r がここを越えると、分枝の点数を擬似費用から退化向けの点数 (推論・打ち切り・衝突) へ移す) と、その移り方の急さの傾き 10。
- 4T: 種 3・4、300 秒、直列、232 本 (`jobs_t4.json`)。
- 1T: 種 3 を 60 秒の 2 腕で回して道筋の変わる問題を洗い出し (`jobs_t1_60.json`)、変わる問題だけ 300 秒・種 3・4。

回し方 (計測中は build・test・push をしない): `python3 analysis/rmb5t_20261225/run_ab.py analysis/rmb5t_20261225/jobs_t4.json analysis/rmb5t_20261225/res_t4.jsonl ../es_c`
