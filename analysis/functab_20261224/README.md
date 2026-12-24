# 1T の上位の関数の表 (2026-12-24、MEMLP = FWcm、HEAD5 の依頼。LP と前処理はこちら、木・伝播・カットは MEMTREE)

- 版: f932366cd7 (フレームポインタと行番号付きの build)。1T・種 1。
- 問題: P58 の 58 問 (40 秒まで) と、boundgap の 36 問 (analysis/boundgap_20261224) のうち 1T・300 秒で既定のノードが多い上位 10 問 (300 秒まで):
  glass4、gmu-35-50、50v-10、reblock115、neos-4954672-berkel、csched008、neos-3024952-loue、sct2、radiationm18-12-05、neos-5107597-kakapo。
- 台本: analysis/memlp_20261224/prof.py (perf の cpu-clock)。この台では命令数・キャッシュミスの計数器が使えないので、時間の割合の表は perf、
  キャッシュミスは cachegrind の模擬で見る。
