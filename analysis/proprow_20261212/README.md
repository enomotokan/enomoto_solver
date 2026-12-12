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

## 結果: M (48 問、4T、600 秒、種 1、ビルド e1f94ec501、HsTC・GtSC・Jwvr)

- s / 既定: **0.967 [0.897, 1.043]**、解けた 40 / 40、答えの食い違い 0、crash 0。
- 速い: csched008 581.5 → 220.3 秒、ran14x18-disj-8 529 → 320、gen-ip054 473 → 293、neos-662469 373 → 241、rocI-4-11 139 → 99、
  neos-1456979 時間切れ → 435 秒。
- 遅い: fiball 36.1 → 103.1 秒 (2.46)、fast0507 243 → 426 (1.72)、tbfp-network 427 秒 → 時間切れ (1.40)、traininstance6 1.24、
  neos-933966 1.22、istanbul-no-cutoff 1.20、neos-4738912-atrato 1.18。
- 種 1 だけなので、1 問ずつの差は揺れを含む。
