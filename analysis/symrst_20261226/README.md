# 再スタートで対称性がどれだけ失われるか (12-26, boot 6ed1dad3, seed 1, 300 s)

- 対象: 240 問 + P58 のうち、presolve 後に生成元か packing orbisack がある 73 問 (scan.jsonl)。
- 版: 既定は es_sym 8dade779c0 (SYMBRK_DIAG=1)。TREERENT は 87fcea21bf の "g" (Eug が直した版)。Eug の腕は RR2FIX=Shb も付けていたが、ここでは TREERENT=g だけ。
- 表は `python3 tab.py res.jsonl` と `python3 tab.py res_trent.jsonl` で出す。H→A→B は「直前 → 渡した後 → 固定を軌道で広げた後」、P は保持、Q は追加行なし、K は再スタート後の軌道固定が保った数。`*` は前の段に節点があった段。

## 1T 既定 (73 問)
- 再スタートしたのは 7 問: co-100, glass4, mas74 (2), mas76 (3), mushroom-best, neos-4738912-atrato, wachplan (5)。
- 失ったのは 2 問だけ。
  - wachplan: H5→A1→B1, P0, Q1, K0。固定で 5 本中 4 本が壊れ、カット行で残りの 1 本も消える。後の 4 段は 0 本。
  - mushroom-best: 8→8→8, P1, Q8, K1。カット行のせいで失う。
- 他の再スタートした問題は何も失わない。

## 4T (38 問: 1T で再スタートした問題、wachplan、それに 1T の時間切れのうち木に入って再スタート推定のあった問題)
- 再スタートしたのは 7 問。
- mushroom-best は P3, K6 (1T は K1)。uccase12 は 2 回再スタートし 28→26 本、orbitope の固定は 6381 本 (1T は 411 本)。wachplan は再スタートせず optimal。
- 他は何も失わない。

## TREERENT=g の 1T (15 問)
| 問題 | 既定 | g |
|---|---|---|
| wachplan | 再スタート 5 回で生成元 5→0、time 300、n 5136 | 再スタート 0 回で 5 本とも残る (OF 19621 本)、time 300、n 13488 |
| mas74 | 再スタート 2 回、time 300、bd 11400 | 3 回 (TREERENT で 2 回)、optimal 286.9 s |
| uccase12 | 再スタート 0 回 | 1 回、H28→A26→B26 で K28 |
| milo-v12-6-r2-40-1 | 再スタート 0 回 | 1 回、1→1→1 で bd 315187→311337 に悪化 |
| neos-4738912-atrato | K2 | P1, K1 |
| mushroom-best, co-100 | 既定と同じ形 | 既定と同じ形 |
| 残り 8 問 | 再スタート 0 回 | 0 回 |
- 結論: wachplan の生成元が消えるのは木の中の ROOTRESTART2 の再スタート (実測費用 0.66 s で sigmoid 0.548) が原因。g はこれを断り、生成元が残る。
- g の再スタートでは生成元はほぼ失われない (uccase12 で 28→26、atrato で K が 2→1)。

## uccase12 1T が固定 7213 本でも再スタートしない理由
- ログ 223 行: `ROOTRESTART2 end: next stage 79.07s x shrink 0.7951 vs restart cost 67.98s (estimated) … sigmoid 0.480 -> restart false`。
- `rr2_value` は w·s ≥ c のときだけ再スタートする。ここでは 79.07×0.7951 = 62.9 < 67.98。
- つまり推定が割に合わないから断っている。他の門が止めているのでも、門が欠けているのでもない。
- 固定の本数は判定を起こすきっかけにすぎず、判定は仕事量だけで決まる。
- ただし差は小さく、費用は推定値。Eug の README §9 にある実測 ≈ 推定 ×0.42 を当てると費用は約 29 s で、再スタートする側になる。
