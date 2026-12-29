# FVQq の台を閉じる前に残した差分 (2026-12-29、HEAD5 の依頼)

台の上の作業木 (worktree) のうち、src に commit していない差分があった 4 つを、`git diff HEAD` のまま残した。どの仕事の差分かは確かめていない
(どれも前の試作か計測用の版とみる。要らなければ捨ててよい)。土台の版は `list.txt` の 2 列目。

- `es_bis.patch` (b70b20a49a): compsplit・heuristics・mod・solver と、analysis/slow_coll_20261219/subouter の削除
- `es_ecn.patch` (4035ff2f7f): heur_subfix・pairrow・prelcg・separation
- `es_tip.patch` (7d30b476f9): mod・solver
- `es_v021src.patch` (74c9e60926): mod

ほかの作業木 (es_brceil・es_f4・es_nc・es_nc7・es_ol・es_push・es_sbs・es_tonight・es_v031) は、commit していない差分がない (未追跡は .miplib_cache など)。
