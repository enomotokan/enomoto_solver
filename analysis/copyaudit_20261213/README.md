# 無駄なコピーの洗い出し (2026-12-13、HEAD5 の依頼)

作業中。計る (valgrind の DHAT で割り当て・コピーの多い所) → 読む (src/mip・src/simplex の毎ノード・毎反復の写し) → 一覧 → 道筋を変えない直し。

## 道具

- perf はこの台になく、入れる操作は許されなかったので、valgrind 3.22 の DHAT (heap と copy) を使う。
- 計測用の作業木 `/home/user/es_prof` (commit しない) で、`CARGO_PROFILE_RELEASE_DEBUG=line-tables-only` と
  `MIMALLOC_SIZE_LIMIT = 0` (全部システムの割り当て器にして DHAT が数えられるようにする) でビルドした。道筋は変わらない (p0201 で 18 ノード・7615 が既定と同じ)。
- `prof.sh` (1 問を valgrind で解く)、`batch.sh` (並べて回す)、`dhat_top.py` (このクレートの最初の呼び出し元ごとに集める)。
- valgrind の下では約 55 倍遅い。上限は valgrind の下の壁時計で 1800 秒 (ふだんの 30 秒ほどの仕事)。
