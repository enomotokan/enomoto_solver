# memcap の使えるメモリの見積もりから返せるページキャッシュを引く (2026-12-14、HEAD5 の依頼)

## まとめ

- 穴: `memcap_limit` (src/mip/solver.rs) は「cgroup の上限 − 使用量」を使えるメモリにしていたが、v1 の `memory.usage_in_bytes`・
  v2 の `memory.current` にはページキャッシュが入る。ビルドや大きな mps を読んだ後 (キャッシュが数 GB) は使える量を数 GB 低く見積もり、
  `ENOMOTO_MIP_MEMCAP` の段階 3 (0.9 × 上限) で早く止めていた (状態 `memory_limit`。2026-12-12 より前は `time_limit` と同じに見えた)。
  analysis/memcap_a_20261104.md の 6 番・「次の手」(1) で既に書いていた穴。
- 直し: 各階層の「上限 − (使用量 − 返せるページキャッシュ)」の最小にする。返せるページキャッシュは memory.stat の
  v1 `total_inactive_file` (階層の合計。usage_in_bytes も階層の合計)・v2 `inactive_file`。固定の数は足さない。
  上限のある階層を自分の cgroup から根まで全部見て最小を取る (以前は v1 は自分の階層だけ、v2 は根の `memory.max` だけを見ていた)。
  cgroup がなければ今まで通り MemAvailable だけ。`mem2_budget` (`ENOMOTO_MIP_MEM2` の `b`、既定では使わない) も同じ関数を使う。
- 見せた: 上限 11 GB の子 cgroup に返せるページキャッシュを 4.4 GB 詰めて supportcase12 を 4T・200 秒で解くと、
  直す前は見積もり 7716 MB で 37 秒に段階 3 → `memory_limit`、直した後は 9489 MB で止まらず `time_limit` (暫定解 -7321.97 → -7370.15)。
- 確かめ: cargo test (新しい 3 本を含む。push_checked で全部)、check_default 全部一致、fuzz 1T・4T 22 本とも bad 0 (5 節)。
- 過去の `memory_limit`: 記録のある 13 行の見積もりは 6.3〜11.8 GB (上限 14.3 GB)。centralrnd の 8 行 (6.3〜6.7 GB) はほぼ確実にこの穴で、
  notsolved4t の 5 行 (10.0〜11.8 GB) も止まった RSS (9.2〜11.1 GB) が 0.9 × 14.3 GB = 12.9 GB より下なので、この穴がなければ止まらなかった
  見込み (別の大きなプロセスが同じ cgroup にいなかったなら)。4 節。

## 1. 直しの中身 (src/mip/solver.rs)

- `cgroup_avail()` → `cgroup_avail_at(root, /proc/self/cgroup の中身)`:
  - v1 (`N:memory:/path` の行がある): `root/memory/path` から `root/memory` まで上へたどり、`memory.limit_in_bytes` < 1e18 の階層で
    `上限 − max(0, memory.usage_in_bytes − memory.stat の total_inactive_file)` の最小。
  - v1 の行がなく v2 (`0::/path`): `root/path` から `root` まで、`memory.max` (`max` は数として読めず上限なし) と `memory.current`・
    `memory.stat` の `inactive_file` で同じ形。
  - どの階層にも上限がなければ `None` (今まで通り MemAvailable だけを使う)。
- v1 を先に見るのは v1 と v2 が混ざった機械 (この機械も `0::/` がある) で v2 の側に中身がないため ([`crate::memguard`] と同じ順)。
- active_file は引かない (HEAD5 の指示通り inactive_file だけ。docker・kubelet の working set と同じ考え)。
  そのため直した後も、active_file の分だけ見積もりは控えめに出る (下の 3 節の 9489 MB は親の階層の active_file 約 2.4 GB などが残った分)。
- 単体の試し (`cgroup_avail_tests`、一時ディレクトリに偽の cgroup の木を作る):
  - `v1_subtracts_inactive_file`: 葉 上限 1000・使用 700・inactive 500 → 800。親に 上限 950・使用 900・inactive 100 を置くと親が小さく 150。
    memory.stat がなく親に上限がなければ 1000 − 700 = 300 (引くものがなければ以前と同じ)。
  - `v2_subtracts_inactive_file`: `max` 2000・current 1500・inactive 1100 → 1600。根に 4000・3000・2500 を置いた `0::/` → 3500。
  - `no_limit_is_none`: v1 の上限なし (2^63 近く) と v2 の `max` → `None`。/proc/self/cgroup が空 (cgroup なし) → `None`。

## 2. 3 通りの動き

| 場合 | 見るもの | 確かめ |
|---|---|---|
| v1 (この機械) | `memory/<path>` から上の各階層の limit_in_bytes・usage_in_bytes・total_inactive_file | 単体の試し + 3 節の実際の解き |
| v2 | `<path>` から上の各階層の memory.max・memory.current・inactive_file | 単体の試し (この機械に v2 の memory はない) |
| cgroup なし | (なし) → MemAvailable だけ | 単体の試し (空の /proc/self/cgroup) |

## 3. ページキャッシュを大きくした状態での前後 (`demo.sh`)

`bash analysis/memcap_cache_20261214/demo.sh <ラベル> 11 4500 supportcase12 200`: 今の cgroup の下に子 cgroup `demo` を作って上限 11 GB を付け、
.miplib_cache の大きな mps (supportcase12 以外、合わせて 4.5 GB まで) をいったんキャッシュから追い出し (posix_fadvise DONTNEED) てから
その cgroup の中で 1 回読む (キャッシュはその cgroup に付き、1 回だけ読んだので inactive_file に入る)。それから同じ cgroup の中で
`scripts/run_miplib_benchmark.py --worker-ours` で 4T・200 秒で解く。ENOMOTO_* は付けない。前 = e0809be28 の作り、後 = 4f3582b0f の作り
(どちらもこの機械、ほかの計測なし)。

| | 解く前の子 cgroup | 見積もり (`MEMCAP: limit`) | 段階 1/2/3 に入った時刻 | 最大 RSS | 状態 | 暫定解 |
|---|---|---|---|---|---|---|
| 前 | 使用 4599 MB、うち inactive_file 4597 MB | 7716 MB | 6.5 / 9.0 / **37.0** 秒 | 6966 MB | **memory_limit** | -7321.97 |
| 後 | 使用 4599 MB、うち inactive_file 4491 MB | 9489 MB | 21.5 / 65.5 / なし | 7951 MB | time_limit (200 秒) | -7370.15 |

- 前は、使用量にキャッシュ 4.6 GB が入って「11 GB − 使用量」が低く出た。キャッシュは解いている間にカーネルが返していた
  (解いた後の子 cgroup のキャッシュ 4.6 → 2.1 GB) ので、実際にはまだ使えた。
- 後の見積もり 9489 MB が 11 GB より下なのは、親の階層 (上限 14.3 GB) の返せない使用量 (active_file など) が効いて親が最小になったため。
- ログは `demo_before.log`・`demo_after.log` (標準エラー)、`demo_*.out` (結果の JSON)。
- 先に試した nw04 は木に入らない (見張りのスレッドが立たない)、30n20b8 は段階 2 の手当てで伸びが止まり段階 3 に届かなかったので、
  過去に memory_limit で止まった supportcase12 を使った。

## 4. 過去の memory_limit の行はこの穴のせいか

- 状態 `memory_limit` の行は 32 (sublcg3 19・centralrnd 8・notsolved4t 5)。どれも 2026-12-12 以降 (それより前は `time_limit` と区別しない)。
- 記録に `MEMCAP: tid 0 limit` がある 13 行:
  - centralrnd 8 行 (supportcase12 6 行・neos-848589 2 行): 見積もり 6297〜6691 MB、止まった RSS 5.9〜6.7 GB。本当の上限 14.3 GB より
    7 GB 以上低い。同じ時期の同じ問題 (notsolved4t、見積もり 10438 MB) は 600 秒まで止まらず最大 RSS 7.7 GB だったので、
    **この穴で止まったと見る** (3 節で同じことを再現した)。
  - notsolved4t 5 行 (turia・s100・splice1k1・proteindesign122trx11p8・square41): 見積もり 10003〜11844 MB、止まった RSS 9.2〜11.1 GB。
    0.9 × 14.3 GB = 12.9 GB より下なので、キャッシュを引いていれば段階 3 に届かなかった見込み。ただしその先も伸びれば
    12.9 GB で止まるか、カーネルに落とされる (rel240d の savsched1・rail02 は 13.4〜13.5 GB で落ちている)。
- sublcg3 の 19 行は見積もりの記録がない (最大 RSS 5.7〜10.0 GB)。どれも 1 台で 1 つずつ解いたので、段階 3 (0.9 × 見積もり) で
  止まったのなら見積もりは 6.3〜11.1 GB で、14.3 GB より 3〜8 GB 低い。ほかのプロセスがいなければこの穴のせいと見るのが自然。
- rel240d (2026-12-09、`memory_limit` の状態がまだない): 記録に見積もりがないが、`time_limit` なのに 600 秒より前に終わった行が
  6 つあり (supportcase12 def_t4 141 秒・turia def_t4 179 秒・nolcg_t4 409 秒・co-100 v021_t4 529 秒・square41 def_t4 566 秒・
  s100 nolcg_t4 568 秒、最大 RSS 5.6〜7.9 GB)、これらは段階 3 で止まったもの (見積もり ≈ RSS / 0.9 = 6.2〜8.7 GB) と見られる。
- 止まらなかった行にも効いていた見込み: 記録のある 5179 行の見積もりは 3536 行が 12 GB 未満、299 行が 8 GB 未満。見積もりが低いと
  段階 1・2 (DSE 重み・基底を捨てる、深さ優先に寄せる) も早く入る。

## 5. 確かめ

- cargo test: push_checked で全部 (新しい単体の試し 3 本は先に単独で通した)。
- check_default: 全部一致 (既定の道筋は基準と同じ。6 問ともメモリの段階に入らない大きさなので見積もりは効かない)。
- fuzz (`T="1 4" L=analysis/memcap_cache_20261214/fuzz_logs bash analysis/rootlp_iter_20261211/fuzz.sh`): 結果は `fuzz.out`。
  11 種 × 1T・4T の 22 本とも bad 0 (tiny の REFBAD 1 は既知の種 134、HiGHS 側の誤り)。
