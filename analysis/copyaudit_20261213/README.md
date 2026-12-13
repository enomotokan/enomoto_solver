# 無駄なコピーの洗い出し (2026-12-13、HEAD5 の依頼)

手順: 計る (valgrind の DHAT で割り当て・コピーの多い所) → 読む (src/mip・src/simplex の毎ノード・毎反復の写し) → 一覧 → 道筋を変えない直し。
POOLSHARE (木の写しごとのカットプールの複製) は済みなので除いた。

## 道具

- perf はこの台になく、入れる操作は許されなかったので、valgrind 3.22 の DHAT (heap と copy) を使う。
- 計測用の作業木 `/home/user/es_prof` (commit しない) で、`CARGO_PROFILE_RELEASE_DEBUG=line-tables-only` と
  `MIMALLOC_SIZE_LIMIT = 0` (全部システムの割り当て器にして DHAT が数えられるようにする) でビルドした。道筋は変わらない (p0201 で 18 ノード・7615 が既定と同じ)。
- `prof.sh` (1 問を valgrind で解く)、`batch.sh` (並べて回す)、`dhat_top.py` (このクレートの最初の呼び出し元ごとに集める)、
  `dhat_callers.py` (1 箇所をさらに上の呼び出し元で分ける)。
- valgrind の下では約 55 倍遅い。上限は valgrind の下の壁時計で 1800 秒 (ふだんの 30 秒ほどの仕事)。

## 計った結果 (1T、4ea33f7d4、`dhat_h1/`)

8 問: 根が重い (nw04・physiciansched6-2・30n20b8・mzzv42z)、木が長い (neos5・misc07・timtab1)、前処理が重い (ns1116954)。

| 問題 | 総割り当て | 上位 |
|---|---|---|
| neos5 | 34.1 GB / 6031 万回 | lu.rs:1823 FtLu の clone 7.9%、cuts.rs:524 6.8%、cuts.rs:2025 5.8%、cuts.rs:1521 4.1% |
| misc07 | 34.9 GB / 3329 万回 | lu.rs:1823 5.8%、lu.rs:3803 EtaFile clone 4.7%、cuts.rs:524 4.5% |
| timtab1 | 28.5 GB / 8185 万回 | cuts.rs:524 11.6%、cuts.rs:2025 9.2%、cuts.rs:1521 3.1% |
| nw04 | 29.8 GB / 1252 万回 | separation.rs:10753 13.2%、cuts.rs:524 13.0%、cuts.rs:1521 11.9%、cuts.rs:554 7.9% |
| 30n20b8 | 18.1 GB / 589 万回 | separation.rs:10753 14.0%、cuts.rs:524 12.1%、cuts.rs:1521 7.7% |
| mzzv42z | 15.4 GB / 1819 万回 | cuts.rs:524 13.4%、cuts.rs:1521 7.3%、lcg.rs:1641 5.3% |
| physiciansched6-2 | 14.8 GB / 2197 万回 | cuts.rs:524 10.1%、separation.rs:10753 7.6%、cuts.rs:1521 7.5% |
| ns1116954 | 1.7 GB / 823 万回 | fj.rs:471 16.2%、fj.rs:465 7.9% |

8 問の割合の和: cuts.rs:524 71.5%、cuts.rs:1521 44.8%、separation.rs:10753 44.5%、cuts.rs:554 29.7%、cuts.rs:1118 16.9%、
cuts.rs:2025 16.3%、lu.rs:1823 15.3%、lu.rs:1867・1368 各 12.5% ほど、lu.rs:3803 9.7%。

neos5 の FtLu の clone 102391 回のうち 97166 回はノードの LP を解く所 (mip_lp.rs の `Arc::try_unwrap` が失敗して写す)。
兄弟ノードの LU の控え (`sib_lu`) を LP を解く間ずっと持っていたため Arc が共有のままだった。

EX0U (FnawU、wasteaudit) の gdb の抜き取りでは、葉が malloc/free/memcpy の割合は mzzv42z 2/39、nw04 3/60、swath1 11/74、
neos-860300 3/58、app1-2 12/101 (swath1・app1-2 の呼び出し元は path_aggregation_highs・cmir_terms・snf_relaxation_with・substitute)。
割り当てそのものの時間は多くの問題で数 % で、大きな得は期待できない。

## 一覧

頻度: N = ノードごと、R = 分離の 1 回ごと (根では 1 巡に数百〜数千回)、I = 単体法の反復ごと。重さは上の 8 問の割合の和。

| 場所 (4ea33f7d4) | 写すもの | 頻度 | 重さ | 直し方 | 道筋 | 状態 |
|---|---|---|---|---|---|---|
| solver.rs:21023 付近 `sib_lu` | 兄弟の LU の控えを持ったまま LP を解き、FtLu 全体 (lu.rs:1822/1823、EtaFile lu.rs:3801/3803) を写す | N | 15.3% + 9.7% (neos5・misc07 で 1 位) | 使ったら `take()` で手放す | 変わらない | **直した** |
| cuts.rs:524 substitute の terms | 行の項を毎回新しい Vec に | R | 71.5% | 中で作って返すので残し、int_coef だけ使い回し | 変わらない | 一部 |
| cuts.rs:554 int_coef | 整数の項を毎回新しい Vec に | R | 29.7% | thread_local の `SUBST_INT` を使い回す | 変わらない | **直した** |
| cuts.rs:1521 cmirdelta_extend | 候補を作らない場合も整数の項を collect | R | 44.8% | `cmirdelta::extra_is_empty` で先に抜ける | 変わらない | **直した** |
| separation.rs:10753 finish_cut | touched・mag・dense を毎回確保 | R | 44.5% | thread_local の `FINISH_WS` を使い回す | 変わらない | **直した** |
| lcg.rs:2510/2555 理由の表 | 締める前に行を写し、締まらなければ捨てる | 伝播ごと | 小〜中 | 締めたときだけ行を入れる | 変わらない | **直した** |
| cuts.rs:1118 MirEval::new | 作業用の配列 | R | 16.9% | 使い回し | 変わらない | 残り |
| cuts.rs:2025/2038 snf_relaxation_with | items | R | 16.3% | 使い回し | 変わらない | 残り |
| separation.rs:9849/9856/9919 | 表の行の touched・base・neg | R | 数 % | 使い回し | 変わらない | 残り |
| lu.rs:1867・1368・3103 | 分解の作業配列 (with_counts・peel_column_singletons・factorize_bordered) | 再分解ごと | 各 12.5% ほど | 分解器に持たせて使い回す | 変わらない | 残り |
| fj.rs:465/471 fj_build | FJ の行を 1 本ずつ Vec に | 前処理 1 回 | ns1116954 で 24% | 平らな配列に | 変わらない | 残り |
| lcg.rs:1641 probe_sweep | side[v] に入れる結果 | 探り 1 回 | mzzv42z 5.3% | 保存されるので必要 | - | 不要 |
| domain.rs:1924–1933、702 analyze_multi_bumps | 作業配列・root_bounds | 衝突ごと | 小 | 使い回し | 変わらない | 残り |
| lcg.rs:2734 付近 ProofLookup | `table.get(i).cloned()`・`prm.obj.to_vec()` で所有の Vec を返す | 衝突ごと | 小 | 借用か Cow | 変わらない | 残り |
| solver.rs:24058 `node.changes.clone()` | ノードの変更の列 | N | 小 | `mem::take` | 変わらない | 残り |
| slope_intercept_dual.rs:6386 LAST_DSE | `dse.w.clone()` | 再分解ごと | 小 | `mem::take` | 変わらない | 残り |
| slope_intercept_dual.rs:4470–4512 ColCache::build | 列の配列 | 再構築ごと | 小 | 使い回し | 変わらない | 残り |
| solver.rs:29292/29347 並列の強分枝 | 子ごとに TwoStageLp 全体を clone | 強分枝 1 回 | 4T のみ | 行列を Arc で共有 | 変わらない (並列の順は今のまま) | 残り (大きめの作業) |
| separation.rs:10733・cuts.rs:1534 | cmirdelta の診断用の大域 `Mutex<HashSet>` | R | 小 (4T で競合の恐れ) | 診断を切るときは触らない | 変わらない | 残り |
| `ENOMOTO_MIP_SEP_NO_ROWCLONE` | 分離で行を写す | R | 未計測 | 既定にする | 変わるか未確認 (比べる必要あり) | 報告のみ |
| cmirdelta の 20 秒の壁時計の予算 | - | - | - | - | もともと非決定 (コピーとは別) | 報告のみ |

## 直したもの (1cd299263、土台 5a5240b61)

1. solver.rs: 兄弟の LU の控え `sib_lu` を `take()` し、採ったらすぐ手放す。LuCache の Arc が単独になり、LP の解き始めの FtLu 全体の写しがなくなる。
2. lcg.rs: LCG の理由の表は、行を締めたとき (`Done(nn)`、nn > 0) だけ行を入れる。前は毎回写して、締まらなければ捨てていた。
3. separation.rs: finish_cut の作業用 Vec (touched・mag・dense) を thread_local の `FINISH_WS` で使い回す。
4. cuts.rs: substitute の int_coef を thread_local の `SUBST_INT` で使い回す。
   cmirdelta_extend は候補を作らないとき (`cmirdelta::extra_is_empty`) に整数の項を集めずに抜ける。

どれも値を変えないので道筋は変わらない。

## 確かめ

- cargo test (push_checked の設定): 532 通過、0 失敗、20 無視。
- check_default: 6 問すべて一致 (mik 22831、markshare 342452、qnet1 16 など)。
- fuzz 一式 (`fuzz_all.sh`、TAGS=d、1T・4T と symrestart 1T・4T): bad 0、mismatches 0 (`fuzz_d_t1.out`・`fuzz_d_t4.out`・`fuzz_symrestart_d.out`)。
  前からある「refbad 1」の行は前と同じ。
- P58 1T 300 秒: 直した版 `res_caF.jsonl`、直す前 `res_caB.jsonl` (下を参照)。

## P58 1T 300 秒の比べ (`cmp_caF_caB.txt`)

直した版 1cd299263 (`res_caF.jsonl`) と直す前 5a5240b61 (`res_caB.jsonl`)。同じ台で 1 本ずつ順に回した。

- 終わった 48 問は状態・ノード数・目的値がすべて一致。最適値の食い違い 0、300 秒より前の time_limit 0。
- 違うのは time_limit の 10 問のノード数だけ (assign1-5-8・blp-ar98・bppc4-08・cvs16r128-89・gen-ip002・gen-ip054・mas74・
  neos-1456979・ran14x18-disj-8・supportcase26)。tgdet (同じ版を 2 回) で出た 9 問に mas74 を足した組で、時間で打ち切る所が違うだけ。
  終値は neos-1456979 (207 → 209) と supportcase26 (1802.23 → 1797.99) だけ違う。
- 時間比 (直した / 直す前): 48 問の幾何平均 1.041 (中央 1.054、範囲 0.67–1.34)。直す前 10 秒以上の 23 問では 1.015。
  速くなったのは timtab1 0.73・swath1 0.73・rout 0.82・roll3000 0.91、遅くなったのは eil33-2 1.20・neos-911970 1.18・misc07 1.15 など。
- 同じ版を 2 回回したとき (tgdet) の比の範囲は 0.76–1.68 (中央 1.10) で、今回の差はこの揺れの中に入る。
  time_limit の問題のノード数も 10 問中 8 問で直した版が少なく、得があるとは言えない。

まとめ: 直しは道筋を変えず、確かめはすべて通ったが、1T の時間には測れるほどの得は出なかった。
DHAT で見えた割り当ての量は大きいものの、EX0U の抜き取りどおり割り当ての時間そのものは数 % で、mimalloc がよく吸収しているとみる。
残りの項目 (一覧の「残り」) も同じ程度の重さなので、時間を縮めるための優先度は低い。大きめに効く見込みがあるのは 4T の強分枝の TwoStageLp の clone だけ。

## 遅くなっていないかの確かめ (利用者の指摘、P58 1T の比 1.041 について)

揺れのない物差しとして命令数を、揺れを抑えた時間として交互の計測を使った。

### 命令数 (`ir.sh`、`ir_all.txt`)

cachegrind (キャッシュの模擬なし) で 1T・種 1・ノード上限 2000 で解く。両方の版で解の値・下界・ノード数はすべて同じ
(valgrind の下では壁時計の予算の効き方がふだんと違うので、ふだんの解き方とは別の道筋だが、前後の版では同じ)。

| 問題 | 直す前の命令数 | 直した版 |
|---|---|---|
| timtab1 | 399.7 億 | −2.6% |
| neos5 | 169.9 億 | −2.7% |
| misc07 | 249.9 億 | −1.4% |
| eil33-2 | 2880 億 | −1.4% |
| pk1 | 139.9 億 | −1.7% |
| mzzv42z | 2065 億 | −1.2% |
| nw04 | 1504 億 | −1.6% |
| mas76 | 95.9 億 | −0.8% |
| neos-911970 | 529.9 億 | −0.7% |
| swath1 | 3836 億 | −0.3% |

10 問すべてで直した版のほうが少ない。

### 交互の時間 (`abab.sh`、`abab1.jsonl`・`abab2.jsonl`、まとめ `abab_sum.txt`)

同じ台で 1 本ずつ、問題ごとに 直す前・直した版 を A B A B A B の順に 3 回ずつ (1T・種 1・上限 600 秒)。全部で道筋は同じ。

- 中央値の比 (直した / 直す前) の幾何平均は 10 問で 1.001。問題ごとに 0.968 (timtab1) 〜 1.042 (misc07)。
- misc07 の直した版は 42.8・45.3・47.2 秒と 1 本の中の揺れが比の差より大きい。

### まとめ

遅くはなっていない。命令数は 0.3〜2.7% 減ったが、時間では交互に回しても差が揺れの中に埋もれる。
P58 1T の 1.041 は、2 回の計測を時間をずらして 1 回ずつ回したための台の揺れとみる。4 つの直しを 1 つずつ外す切り分けは要らないので行わない。

## 並列の強分枝で子ごとに LP 全体を写す手間 (solver.rs の PARSB、HEAD5 の依頼で 2026-12-13 に測った)

- PARSB の統計の行に、作業の糸で子ごとに `base.clone()` にかかった秒の合計 `child clones` を足した (表示だけで、動きは変わらない)。
- 4T、上限 60 秒、種は既定。秒は 4 本の糸の合計。

| 問題 | 解いた子 | 糸の解く時間 | 子の写し | 割合 | 1 回の強分枝の壁時計の合計 |
|---|---|---|---|---|---|
| neos-1456979 | 286 | 15.34 s | 0.257 s | 1.7% | 8.73 s |
| cvs16r128-89 | 192 | 14.00 s | 0.117 s | 0.8% | 5.94 s |
| leo1 | 406 | 12.58 s | 0.844 s | 6.7% | 7.37 s |
| nexp-150-20-8-5 | 196 | 13.60 s | 0.304 s | 2.2% | 7.65 s |
| 30n20b8 | 40 | 1.63 s | 0.090 s | 5.5% | 0.59 s |
| physiciansched6-2 | 40 | 1.97 s | 0.040 s | 2.0% | 0.68 s |
| mas74 | 24 | 0.01 s | 0.003 s | - | 0.04 s |

- 写しは 4 本の糸で同時に走る。いちばん多い leo1 でも、壁時計にすると 0.2 秒ほどで、60 秒の求解の 0.4% にとどまる。
- 結論: 行列を Arc で共有して写しを軽くする作業 (大きめ) に見合う得はない。見送る。
