# PROPROW s の広い比べ (HEAD5 の 2026-12-12 の依頼)

試作 `ENOMOTO_MIP_PROPROW=s` (プロービングの前に疎化を 2 つに分ける: (a) 非零が減る組み合わせで行を書き換え、1 列以下は境界に、
(b) 連続列が減るだけの組み合わせは伝播専用の行に。analysis/worse_dual_20261211/README.md の 12 節) を既定と比べる。

## 分担

| 台 | 組 | 台本 | 出力 |
|---|---|---|---|
| Gsd6 | P58 × 1T・4T × 種 1・2 × 60 秒、既定と s | `runP.sh` | res_p58_t1.jsonl・res_p58_t4.jsonl |
| HsTC・GtSC・Jwvr | M (48 問) × 4T × 種 1 × 600 秒、既定と s (3 分担) | `runM.py K` (K = 0・1・2) | res_M_sK.jsonl |

ビルドと両腕に付ける env は `shards_M.json` (`build`・`env`) と手順の通知に書く。

## 集計

- P58: `python analysis/rootlpp_20261209/summ.py analysis/proprow_20261212/res_p58_t1.jsonl D S 60` (4T も同じ。D0・S0 で回したならその名)
- M: `python analysis/proprow_20261212/ci58.py 600 def s analysis/proprow_20261212/res_M_s*.jsonl`
