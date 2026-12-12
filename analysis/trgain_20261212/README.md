# TRGAIN: 木の中の再スタートの守り R の代わりの入口の 3 腕比べ (HEAD5 の 2026-12-12 の依頼)

背景は analysis/worse_dual_20261211/README.md の 8 節。graphdraw-domain の 0.2.1 からの後退は、TREEEFF の `f` の既定化 (12-09) で
木の中の再スタートが守り R に止められるようになったため。`f` は wachplan などの再スタートの害を止めた (analysis/treef_20261209)。

## 腕 (analysis/rootlpp_20261209/run.py の CFGS)

- `D`: 今の既定 (TREEEFF=rpshgf)。
- `Fno`: `ENOMOTO_MIP_TREEEFF=rpshg` (`f` なし)。
- `TR`: `ENOMOTO_MIP_TRGAIN=r` (f のまま、守り R の代わりに「木の秒が根のやり直しの秒 × S に届くまで止め、S を再スタートの後の木の
  速さで学ぶ」入口。src/mip/trgain.rs)。

## 分担 (どれも OPENBLAS_NUM_THREADS=1、計測の間はビルドしない)

| 分担 | 問題 | スレッド | 上限 | 種 | 結果のファイル | 見込み |
|---|---|---|---|---|---|---|
| 1 | P58 + lcgproof (69 問) | 1T | 60 秒 | 1 | res_t1_s1.jsonl | 約 3.5 時間 |
| 2 | P58 + lcgproof (69 問) | 4T | 60 秒 | 1 | res_t4_s1.jsonl | 約 3.5 時間 |
| 3 | 再スタートの組 rst (下) | 4T | 300 秒 | 1・2 | res_rst_t4.jsonl | 約 3.5 時間 |
| 4 | 再スタートの組 rst | 1T | 300 秒 | 1 | res_rst_t1.jsonl | 約 1.8 時間 |

rst = wachplan・neos-911970・mc11・eil33-2・csched008・rococoC10-001000 (analysis/treef_20261209 の組) と graphdraw-domain。

回し方 (リポジトリの根から、分担 1 の例。結果まで出た組は飛ばすので、止まったら同じ行で続きから):

    export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1
    RP_OUT=../trgain_20261212/res_t1_s1.jsonl python analysis/rootlpp_20261209/run.py D,Fno,TR 1 1 60
    # 分担 3: RP_PROBS=wachplan,neos-911970,mc11,eil33-2,csched008,rococoC10-001000,graphdraw-domain RP_OUT=../trgain_20261212/res_rst_t4.jsonl python analysis/rootlpp_20261209/run.py D,Fno,TR 4 1,2 300

集計: `python analysis/rootlpp_20261209/summ.py <結果> D TR 60` (と `D Fno`)。

## 進み

- H7if の台で分担 1 から回す (LCGZERO の 4T の取り直しの後)。分担 2〜4 は rel240d の台が空き次第。
