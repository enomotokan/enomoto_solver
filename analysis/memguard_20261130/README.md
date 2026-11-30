# MEMGUARD・TAB_MEMCAP・DL_SLOW の既定化の P の比べ (2026-11-30)

- 何を比べるか: 既定 (def、d3fd6fbe69 以降、3 つの直しが入った形) と、3 つを切った前の形 (old)。analysis/hang_20261129 の 6・8 節。
- 台: analysis/nodewarm_20261129 の run.py・plan.py・summ.py の写し。設定は cfg.py (summ.py の基準は cfg.py の BASE = old)。
- 分担: `python plan.py 4 shards_P.json` → 58 問 × 種 1〜3 × {old_t1, def_t1, old_t4, def_t4}、60 秒、696 回、4 分担 (各約 1.6 時間)。
- 回し方: `cd analysis/memguard_20261130 && python run.py K shards_P.json res_P_sK.jsonl` (K = 0〜3)。2 時間の上限で止まったら同じ命令で続きから。
- 集計: `python summ.py 'res_P_s*.jsonl'`
