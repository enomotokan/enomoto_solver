"""FPST3 (analysis/fpst3_20261129) の P の比べの設定。名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド (run.py の TH)。
- st3: `ENOMOTO_MIP_FP_STAGE3=1` (FP が解を出さなかったら第 3 段を回す) と `ENOMOTO_MIP_FP_STAGE3_LS=a` (第 3 段を局所探索で解く)。HEUR_ADAPT は入れない。
- どちらの設定にも診断 `ENOMOTO_MIP_FP3_STATS=1` (振る舞いは変えない) を付け、標準エラーの `FP3_STATS` の行を結果に入れる (run.py)。
- st3m (5 節): `ENOMOTO_MIP_FP_STAGE3=m` (外側の求解だけで第 3 段を回す) と `FP_STAGE3_LS=a`。PLAN2 (shards_P2.json、res_P2_s*.jsonl) で既定と比べる。
- P (plan.py → shards_P.json): MIPLIB の 58 問 × 種 1〜3 × PLAN、60 秒。同じ (問題, 種) の def と st3 は同じ分担で続けて解く。"""
ST = {"ENOMOTO_MIP_FP_STAGE3": "1", "ENOMOTO_MIP_FP_STAGE3_LS": "a"}
D = {"ENOMOTO_MIP_FP3_STATS": "1"}
CFGS = {"def_t1": dict(D), "def_t4": dict(D), "st3_t1": {**D, **ST}, "st3_t4": {**D, **ST}}
P1 = {1: ("st3", CFGS["st3_t1"], True, True, "fpst3_20261129/p")}
PLAN = ["def_t1", "st3_t1", "def_t4", "st3_t4"]
STM = {"ENOMOTO_MIP_FP_STAGE3": "m", "ENOMOTO_MIP_FP_STAGE3_LS": "a"}
CFGS.update({"st3m_t1": {**D, **STM}, "st3m_t4": {**D, **STM}})
PLAN2 = ["def_t1", "st3m_t1", "def_t4", "st3m_t4"]
