# 再スタートの後に前の暫定解が渡らない件と、試作 ENOMOTO_MIP_RSTINC (2026-12-22〜23)

**結論: RSTINC は既定にしない (閉じる、HEAD5 の判断)。試作が働いた 15 組で得がないため。** 時間の比は働いた組で 1.018 [0.988, 1.060]、
24 組全体で 1.014 [0.972, 1.064]。はっきり良くなった問題はない。初めに見えた drayage-25-23 の 3 倍の遅れは試作の損ではなく、
測った版 e6e4f4f7e に TINYSTEP の直し (331c8294c) が入っていなかったための不具合だった (先端で回し直すと 1.07〜1.40 倍、0.2〜1.1 秒の差)。
P58 は測っていない (狙いの 8 問で得がないので、HEAD5 の判断で測らずに閉じた)。コード (`rstinc_on`・`rstinc_diag`・`ENOMOTO_MIP_RSTINC_DIAG`) は次の片付けで消す。

HEAD5 の依頼 (analysis/rstnofj_20261222 の README §6 の続き): 再スタートの後の回で、前の暫定解がなぜ渡らないか、何が失われるか、
ほかの問題でどれだけ起きるかを調べ、抜けで直しが小さければつまみの裏で試作して既定と比べる。

## 1. なぜ渡らないか (src/mip/mod.rs、src/mip/solver.rs の `maybe_restart`)

再スタートの後の求解では、前の暫定解 (`RESTART_SOL` → `start`) を前処理の後の空間に写し (`xr = x/d`、`hnfsubst::forward`)、
`prob.is_feasible(&xr, 1e-6)` なら開始解 (`START_SOL`) にする。外れると「the start solution is not feasible in the presolved problem; dropped」
で捨てる (`restart_ref_for` が真なら RINS の参照解 `REF_SOL` としてだけ残す)。診断 `ENOMOTO_MIP_RSTINC_DIAG` (diag.py) で外れ方を見ると 2 つの型があった。

- (A) 再スタートの問題そのものが暫定解を除いている (打ち切り値から出た境界)。設計どおり。
  - rococoC10-001000: 列 0 (目的値の列) の上限 12207 < 12208。csched008: 木の打ち切り値による固定で 2 列。
- (B) 再スタートの問題は受け付けるが、前処理の双対の簡約 (打ち切り値を使わない) が、暫定解が使う列を 0 に固定する。抜け。
  - tr12-30: 連続列 60 本 (前処理で自由列 1040 → 892、後処理の段 148)。neos-4954672-berkel: 2 列。drayage-25-23: 13 列。

経緯: clone が浅く 2026-12-14 (dc54c1613) より前の log は辿れない。docs/improvement_history.md の 2026-10-21 に、捨てた解を RINS の参照解に
残す RESTART_REF を全体には入れなかった記録、analysis/gfr_split_20261021.md §4.3 に `accepting_start` の直しがある。

## 2. 何が失われるか

- 打ち切り値 (`prune_limit().min(cutoff)`) は子に渡るので、刈り・被約費用の固定は変わらない。外側の `maybe_restart` で良い方の解を採るので、最後の答えから元の解は消えない。
- 失われるのは子の中の暫定解。暫定解を使う発見法 (RINS・ALNS・局所分枝) がそれを持たず、`incumbent.is_none()` の門 (FJ の解なしの延長、
  暫定解が要る再スタートの判定、初めの発見法など) が「解なし」側に入る。子の中でさらに再スタートすると、渡す解がない (csched008・sct2 で none が続く)。

## 3. 頻度

rstnofj の既定のログ (count.py): 再スタートした回 224 のうち、受け付け 168、捨て 48、参照解として残す 3、暫定解なし 5 (捨ては 51 回、23%)。
捨てが起きた問題: csched008、drayage-25-23、ic97_potential、neos-4954672-berkel、rococoC10-001000、sct2、tr12-30 (ほぼ毎回の種)、turia (後の方の再スタート)、mc11・lotsize (4T)。

## 4. 試作 ENOMOTO_MIP_RSTINC (既定は切、4f24ad3ae)

再スタートの後の回 (サブ MIP でない) で、写した暫定解が前処理の後の問題で外れたら、TPRE の直しと同じ `fj::fj2_search_from` を
その解から回す (手間は nnz×1024 まで)。実行可能で目的値が元以下なら開始解にし、だめなら今までどおり捨てる。型 (B) は直り
(tr12-30・berkel・drayage で 0.006〜0.016 秒、同じ目的値)、型 (A) は直せない (FJ の手間は使う)。

## 5. 測り方

- run.py: 上の 8 問 (count.py で捨てが出た 1T の問題) × 種 1〜3 × 1T × 600 秒。同じ (問題, 種) の def → rinc (ENOMOTO_MIP_RSTINC=1) を同じ台で続けて回す。
- 台: Fnaw (分担 0 と分担 1 の種 1・2、res_0_Fnaw・res_1_Fnaw) と FVbj (種 3 の 7 組、handoff.json、res_hand_FVbj)。.so は e6e4f4f7e。
- 種 2 の rococoC10・csched008・ic97 は、途中で取り込んだ scripts/run_miplib_benchmark.py の中間の版 (47d9fb8c2、標準エラーを最後にまとめて書く) で
  ログの時刻が壊れたので、27088ebf1 (tee の版) でやり直した (前の行は old_bufstderr_res_1_Fnaw.jsonl・logs/old_bufstderr/)。
  そのため res_*.jsonl の src の欄は .so の版 (e6e4f4f7e) と違う値の行がある。
- drayage-25-23 は TINYSTEP 入りの先端 6e32eae62 で回し直した (`run.py only tip Fnaw drayage-25-23` → res_only_tip_Fnaw.jsonl・logs_tip/)。parse.py はこの行で置き換える。
- parse.py → parse.md・parse.json: primal integral (z* は同じ問題の全行の最良、0〜600 秒)、解探しの手間 (heur ticks・ALNS-CP の呼び出し・sub-MIP の数・RSTINC の FJ の秒)、
  試作の働き (rinc の腕で used as the start solution の回があれば「働いた」、直せず捨てただけなら「捨てただけ」、RSTINC の行がなければ「出番なし」)、
  時間の比 ((時間+1) の幾何平均、時間切れは 600 秒、組を引き直すブートストラップの 95%)。

## 6. 結果

- 組 24。解けた数 def 8 / rinc 7。
- 両方解けた 7 組の秒の比 (rinc/def) の幾何平均 1.015 (drayage-25-23 s1 1.074, drayage-25-23 s2 1.088, drayage-25-23 s3 1.400, neos-4413714-turia s1 0.914, neos-4413714-turia s2 0.990, rococoC10-001000 s1 0.996, rococoC10-001000 s3 0.750)。
- 両方時間切れの 16 組: 最後の解が rinc で良い / 悪い = 3 / 3、PI の和 def 855.56 / rinc 884.44 秒。
- RSTINC で直して使った回がある組 15: 最後の解が rinc で良い / 悪い = 3 / 2、PI の和 def 721.69 / rinc 694.64 秒。
- 解探しの手間の和 (全組): heur ticks def 19364776376 / rinc 15803667823、ALNS-CP の呼び出し def 4106 / rinc 3884、sub-MIP def 4224 / rinc 4017、RSTINC の FJ の秒の和 0.668 (23 回)。
- 試作の働き (rinc の腕): 働いた 15 組、捨てただけ 5 組、出番なし 4 組。働いた組だけの時間の比 1.018 [0.988, 1.060]、働かなかった組 (捨てただけ・出番なし) 1.009 [0.909, 1.131]。 (drayage-25-23 は TINYSTEP 入りの先端で回し直した行)
- 時間の比 (rinc/def、(時間+1) の幾何平均、時間切れは 600 秒): 24 組で 1.014 [0.972, 1.064] (組を引き直すブートストラップの 95%)。

| 問題 | 種 1 def → rinc | 種 2 def → rinc | 種 3 def → rinc |
|---|---|---|---|
| csched008 | TL 600.0s 175 → TL 600.0s 174 [働いた] | TL 600.0s 175 → TL 600.0s 175 [出番なし] | TL 600.0s 174 → TL 600.0s 174 [働いた] |
| drayage-25-23 | opt 1.8s 101282.647 → opt 2.0s 101282.647 [働いた] | opt 2.3s 101282.647 → opt 2.5s 101282.647 [働いた] | opt 2.7s 101282.647 → opt 3.8s 101282.647 [働いた] |
| ic97_potential | TL 600.0s 3947 → TL 600.0s 3947 [出番なし] | TL 600.0s 3945 → TL 600.0s 3949 [出番なし] | TL 600.0s 3947 → TL 600.0s 3946 [働いた] |
| neos-4413714-turia | opt 278.8s 45.37016702 → opt 254.9s 45.37016702 [働いた] | opt 327.8s 45.37016702 → opt 324.6s 45.37016702 [働いた] | opt 413.4s 45.37016702 → TL 600.7s 57.96914197 [出番なし] |
| neos-4954672-berkel | TL 600.0s 2619985 → TL 600.0s 2642364 [働いた] | TL 600.0s 2639871 → TL 600.0s 2612829 [働いた] | TL 600.0s 2635666 → TL 600.0s 2657290 [働いた] |
| rococoC10-001000 | opt 510.3s 11460 → opt 508.2s 11460 [捨てただけ] | TL 600.0s 11460 → TL 600.0s 11460 [捨てただけ] | opt 531.9s 11460 → opt 398.9s 11460 [捨てただけ] |
| sct2 | TL 600.0s -230.9891623 → TL 600.0s -230.9891623 [捨てただけ] | TL 600.0s -230.9891623 → TL 600.0s -230.9891623 [働いた] | TL 600.0s -230.9891623 → TL 600.1s -230.9891623 [捨てただけ] |
| tr12-30 | TL 600.0s 130596 → TL 600.0s 130596 [働いた] | TL 600.0s 130596 → TL 600.0s 130596 [働いた] | TL 600.0s 130596 → TL 600.0s 130596 [働いた] |

- 働いた 15 組の primal integral の和は def 721.7 → rinc 694.6 秒。最後の解は rinc で良い 3 組 (csched008 s1 175 → 174、ic97 s3 3947 → 3946、berkel s2)、悪い 2 組 (berkel s1・s3)、ほかは同じ。
- heur ticks はログの最後の TICKS 行 (再スタートの後の回の分だけのことがある) なので、手間の比べには ALNS-CP の呼び出しと sub-MIP の数を使う (どちらも rinc で増えていない)。
- turia s3 の rinc の時間切れ (57.97) は、RSTINC の行が 1 本もない組 (前の暫定解はもともと受け付けられている) で、再スタート 1 の前から rinc が 23 秒遅く、
  時間で決まる予算の違いで再スタート 2 の後の LP face の解が分かれた揺れ。rococoC10 s3 の 0.750 も「捨てただけ」の組で、試作の得ではない。
- drayage-25-23 (e6e4f4f7e) の 3 倍: s1 の rinc で、再スタート 1 の後の根の終わりに下界と暫定解が 101282.647 で一致 (相対ギャップ 2e-14) しても根を閉じず、
  木を 1700 ノード回して再スタート 2 をした。目的値の刻みが 1e-14 と判定されて刈りの上限が暫定解とほぼ同じになる、TINYSTEP で直した不具合と同じ形
  (HEAD5 の見立て)。def は丸めがたまたま合って閉じていた。先端では 1.8→2.0、2.3→2.5、2.7→3.8 秒。

## 7. check_default・fuzz (run_check.sh、Fnaw、e6e4f4f7e の .so)

- check_default: 既定と RSTINC=1 で同じ結果 (mik-250-20-75-4 が基準と違うのは両方同じ。rstnofj と同じ)。
- fuzz 一式 (RSTINC=1): 1T・4T とも全部 bad 0 (fuzz_rinc_t1.out・fuzz_rinc_t4.out)。

## 8. ファイル

count.py (再スタートの回の分類)、diag.py (RSTINC_DIAG で 1 本回す)、run.py、run_check.sh、parse.py、res_*.jsonl、logs/、logs_tip/、
run_p58.py・jobs_p58t{1,4}.json (P58 の台本、回していない)。
