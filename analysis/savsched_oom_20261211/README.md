# savsched1 の 4T のメモリ不足 (2026-12-11、HJZ2。HEAD5 の依頼)

発端: rel240d の分担 9 (GMaZ、BUILD b50c32e2b、16 GB の台) で、savsched1 の def_t4 種 1 が 289 秒で returncode -9 (最大 RSS 13502 MB)。
同じ問題の nolcg_t4 は 4291 MB、def_t1 は 7796 MB。

台本: `memrun.sh <問題> <秒> <スレッド> <タグ> [ENV=VAL ...]` (RSS を 2 秒ごとに `logs/<タグ>.rss` に、ソルバーのログを `logs/<タグ>.log` に。logs/ はコミットしない)。

## 1. 再現と切り分け (先端 30305022ae、4T・種 1)

| 回 | 設定 | RSS の動き | 結果 |
|---|---|---|---|
| def_t4_s1 | 既定、300 秒 | 20 秒 2.6 GB → 60 秒 4.6 GB → 以後ほぼ一定の傾き 65 MB/秒 → 200 秒 13.6 GB | 200 秒で OOM (rc 137) |
| lcgthread0_t4_s1 | `LCGTHREAD=0`、150 秒 | 70 秒 4.1 GB で頭打ち、以後 3.6 GB | 完走 |

増えているのは LCG の専用スレッドの側。根の LP を解いている間 (ログの最後は「solving the root LP」の後の PRECHAIN) に増え続ける。

## 2. 何が増えているか (診断 `ENOMOTO_MIP_LCGMEM=1` を LCG のスレッドの区切りごとにも出すようにした)

LCG のスレッドの区切り 1 回目 (90 秒・60 秒で止めた回):

- 学んだ節の溜め・受け渡し箱 (outbox) は 0 本。節は 1 本も学んでいない (衝突がない)。
- 探索役の定義域の記録 (trail、`Domain::stack`) が 3458 万項目 (2.1 GB、90 秒の回)。
  - 内訳: 整数列 8165、**連続列 3457 万**。変更のあった列 4 万、1 列の最大 1075 回。決定 1121 回。
  - 連続列の変更の理由は、ほぼ全部が**目的の伝播** (`OBJ_REASON`、1548 万中 1548 万。60 秒の回)。

つまり、LCG の探索役 (`lcg.rs` の伝播の段) が決定ごとに目的の行 `c x <= 打ち切り値` で締めるとき、
連続列には締め幅の下限がない (`tighten_le_row` に `cont_frac = 0.0`)。そのため、目的に入る連続列 (約 3 万列) のほぼ全部が、
決定のたびに少しずつ締め直される。潜りが深く (衝突なしで 1000 段を越える)、記録は「列の数 × 深さ」で増えた。
行の伝播には、連続列を幅の 30% 以上締まるときだけ採る決まり (`cont_step_frac`、`ENOMOTO_T_MIP_S3PROP_CONT_FRAC`) があるが、
目的の伝播には当てていなかった。木の目的の伝播 (`propagate_le_row_tag`) も 0.0 だが、木はノードごとに巻き戻すので深さが溜まらない。

## 3. 直し (試作 `ENOMOTO_MIP_LCGOBJSTEP`、既定は切)

LCG の探索役の目的の伝播でも、行の伝播と同じ締め幅の決まり (`Domain::cont_step()` = 定義域ごとの `cont_frac`、なければ `cont_step_frac`) を使う。
新しい定数は置かない。プロービングの融合で `cont_frac = Some(0.0)` (固定点まで締める) にした定義域では今と同じ。

savsched1 4T 種 1、300 秒 (`fix_t4_s1`):

- 最大 RSS 4.5 GB (13.6 GB で落ちていた)。300 秒で完走。
- LCG のスレッドは 6 区切り (前は 200 秒で 1 区切りも終わらなかった)。区切り 6 は決定 22840 回で、記録は 19 万項目 (16.8 MB)。

既定にしなかった理由: check_default で mik-250-20-75-4 のノード数が変わる (6173 → 6431、目的値は同じ。`LCGOBJSTEP=0` では全部一致)。
1T の LCGBANK の探索役も同じ伝播を使うので、道筋が変わる。速さへの影響は P58 などで比べてから決める。

## 4. 確かめ

- cargo test: 517 通過 (既定を入にした版で)。
- check_default: 既定 (切) で全部一致。`LCGOBJSTEP=1` では mik-250-20-75-4 だけノード数が違う (上)。
- fuzz 7 本 + cargo test を `LCGOBJSTEP=1` の 1T・4T (`ENOMOTO_MIP_THREADS=4`) で: どれも誤答 0・不一致 0、cargo test 517 通過 (`fuzz_1t.out`・`fuzz_4t.out`)。

## 5. 同じ「締め幅の下限なし」の締めが LCG の中にほかに残っていないか (HEAD5 の問い)

`lcg.rs` の探索役の伝播で `tighten_le_row(.., cont_frac = 0.0, ..)` を呼ぶ所は、目的の行のほかに 2 つある。
CP の行の伝播 (`Domain::propagate`) は `cont_step_frac` を使っているので当たらない。

- 試作 `LCGSHARE` の `p` (木から受け取った行、既定は切): `lcg.rs` の `rows` の締め。
- `LINLEARN` (既定 `1cdrg`) の学んだ線形の行: `lin.row(r)` の締め。連続列を含む学んだ行があれば、目的の行と同じ形で決定ごとに締め直しうる。
  また、どちらも締めるたびに行を表 (`table`) に写す (締めが 0 なら戻す) ので、細かい締めが多いと表も増える。
  savsched1 では学んだ節・行が 0 本で、ここは効いていない。
- そのほかの `tighten_lower`・`tighten_upper` (学んだ節の単位伝播・葉の否定・決定) は、衝突・決定 1 回につき 1 列で、連鎖しない。
- 木の目的の伝播 (`solver.rs` の `propagate_le_row_tag`) も 0.0 だが、木はノードごとに巻き戻すので深さが溜まらない。

この 2 つは、まだ変えていない (savsched1 では効いておらず、比べを汚さないため)。
同じ決まりに揃えるなら、`LCGOBJSTEP` の文字を足して同じ形で入れられる。

## 6. 比べ (HEAD5 の依頼、`plan.sh` → `res_sav.jsonl`・`res_proof.jsonl`・`res_p58.jsonl`、まとめは `summ.py`)

版 182043033e (既定の道筋は check_default 全部一致)。腕は def (既定) と os (`LCGOBJSTEP=1`)。この台で同時に 1 つ。`run.py` は最大 RSS (VmHWM) も記録する。

### 6.1 savsched1 4T、600 秒

| 種 | def | os |
|---|---|---|
| 2 | crash (OOM、最大 RSS 13611 MB) | 時間切れ 3845.9、最大 RSS 4911 MB |
| 3 | crash (OOM、最大 RSS 13618 MB) | 時間切れ 4944.9、最大 RSS 4759 MB |

### 6.2 lcgproof の 19 問 (analysis/lcgproof_20261207/picked.json)、種 1、300 秒

- 1T: 両方 optimal 10 組、時間の幾何平均の比 (os/def) 0.991。1.1 倍以上速い 2 (chromaticindex512-7 13.9→11.9、mas76 12.5→11.1)、
  遅い 1 (chromaticindex1024-7 4.7→6.2)。両方時間切れは 7 組で、暫定解は net12 だけ悪い (296 → 337)、ほかは同じ。下界は同じか mas74 で少し良い。
- 4T: 両方 optimal 13 組、比 1.031。速い 2 (mas74 95.6→71.5、neos5 36.3→32.7)、遅い 5 (wachplan 129.2→162.1、mas76 10.1→14.3、net12 7.9→9.4、
  chromaticindex512-7 19.1→21.1、mik-250-20-75-4 4.1→4.6)。両方時間切れの 4 組は暫定解・下界とも同じ。
- crash・最適値の食い違いなし。

### 6.3 P58、種 1・2、60 秒

- 1T: 両方 optimal 92 組、比 0.988。速い 5 (physiciansched6-2 の種 1・2 が 29.8→19.4・28.8→17.4 など)、遅い 5 (どれも 1.1〜1.25 倍)。
  両方時間切れ 22 組の暫定解: os が良い 4、悪い 0、同じ 18。
- 4T: 両方 optimal 96 組、比 0.971。速い 23、遅い 17 (physiciansched6-2 の 4T は 26.6→35.8・22.5→35.0、h80x6320d 30.7→47.0)。
  両方時間切れ 20 組の暫定解: os が良い 2、悪い 9、同じ 9 (4T は決定的でなく、差は小さい: blp-ar98・gen-ip002・gen-ip054・ran14x18・supportcase26 など)。
- crash・最適値の食い違いなし。最大 RSS が目立って変わった回もない。

まとめ: savsched1 の 4T の OOM は直り、ほかは中立か少し良い (1T 0.99、4T 0.97〜1.03)。1T の悪い側は net12 の 300 秒の暫定解 1 つ。

## 7. 文字 `l` (HEAD5 の依頼): LINLEARN の学んだ行・LCGSHARE p の受け取った行もそろえる

`LCGOBJSTEP` を文字の形にした (`1` = `o`、目的の行。`l` = 学んだ線形の行 (LINLEARN、既定) と試作 LCGSHARE の `p` の受け取った行)。
どちらも `tighten_le_row` に `Domain::cont_step()` を渡すだけ (目的の行と同じ)。

確かめ (版 182043033e + この変更):
- check_default: 既定で全部一致。`LCGOBJSTEP=1` でも全部一致 (3 節では mik-250-20-75-4 のノード数が違ったが、
  その後に取り込んだ他の変更 (30305022ae → 182043033e) で、1T のその問題では目的の伝播の差が道筋に出なくなった)。
- fuzz 7 本 + cargo test を `LCGOBJSTEP=ol` の 1T・4T で: 誤答 0・不一致 0、cargo test 521 通過 (`fuzz_ol_1t.out`・`fuzz_ol_4t.out`・`check_ol.out`)。

比べ: `plan2.sh` で、lcgproof の 19 問と P58 に腕 `ol` (`LCGOBJSTEP=ol`) を足す (def・os は 6 節の行をそのまま使う。
入れたビルドは 182043033e + 文字 `l` で、6 節と同じ土台。行の `commit` は push のときの取り込みの後の HEAD になっている)。
