# MEMGUARD・TAB_MEMCAP・DL_SLOW の既定化の P の比べ (2026-11-30)

- 何を比べるか: 既定 (def、d3fd6fbe69 以降、3 つの直しが入った形) と、3 つを切った前の形 (old)。analysis/hang_20261129 の 6・8 節。
- 台: analysis/nodewarm_20261129 の run.py・plan.py・summ.py の写し。設定は cfg.py (summ.py の基準は cfg.py の BASE = old)。
- 分担: `python plan.py 4 shards_P.json` → 58 問 × 種 1〜3 × {old_t1, def_t1, old_t4, def_t4}、60 秒、696 回、4 分担 (各約 1.6 時間)。
- 回し方: `cd analysis/memguard_20261130 && python run.py K shards_P.json res_P_sK.jsonl` (K = 0〜3)。2 時間の上限で止まったら同じ命令で続きから。
- 集計: `python summ.py 'res_P_s*.jsonl'`

## 結果 (2026-11-30、696 / 696 回、`summ_P.txt`)

- 版はどの分担も 73e40f18b6 (分担 0 は HANG、1 は H7if、2 は JhRi、3 は Gw2y)。crash・取得失敗 0。

| スレッド | 比 def / old [95% 区間] (58 問 × 種 3) | 解けた数 old → def | 全種 1.25 倍超の遅れ | 食い違い |
|---|---|---|---|---|
| 1 | 1.001 [0.999, 1.003] | 124 → 124 | なし | 0 |
| 4 | 0.997 [0.983, 1.010] | 141 → 141 | なし | 0 |

- 中立 (区間の上端 1.003・1.010)。P の問題はメモリに余裕があり、写しの勘定はどこでも写しを断らないので、道筋は同じ (4 スレッドの比の幅は並列のゆらぎ)。
  問題単位で 1.1 倍を越えたのは 4 スレッドの noswot 1.13・timtab1 1.14・h80x6320d 1.14 (どれも全種そろってではない)。
- Gw2y の分担 3 の見方: 最大 RSS の差 150 MB 超の組なし。
