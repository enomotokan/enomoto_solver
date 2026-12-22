# 段 2 (HNG2 の分担) の目次と段 3 の候補

段 1 の一覧 `stage1_HNG2.md` の対象 ○・? の値を、同じ判断を決める値の束にまとめ、束ごとに (a) 頻度・(b) 成果を測れるか・(c) 過去の記録・見立てを書いた。
コードは変えておらず、計測もしていない (既存のログを数えただけ)。

- `stage2_HNG2_pre.md`: 前処理・プロービング・LCG の前処理の回・対称性 (14 束)。数えたログ: noinc の P58 1T 種 1 (58 問)、treeinc の P58 1T (102 本)・4T (30 本)。
- `stage2_HNG2_root.md`: 根の段・再スタート・解探し・サブ MIP・FJ・ALNS・4T の役 (16 束)。数えたログ: noinc の P58 1T 種 1 (60 本)、解の難しい問題の 1T 600 秒
  (noinc の logs・logs_ggo5・logs_gzxc)、4T 8 本。

## 段 1 の訂正 (段 2 で分かったこと)

- 1T の外側の最初の根のサブ MIP は、ノード上限 500 ではなく、TICKS の `u` の手間の期限 min(0.07 × 残り, `SUBMIP_TIME_MAX` 6) で止まる。stage1_HNG2.md の冒頭を直した。
  4T の並列のサブ MIP は残り時間で回る (1T と 4T で効く上限が違う)。
- 前処理の LP による固定 (`LP_PROBE_*`・`PRESOLVE_WORK_LP*`) は、ROOTLPP の既定 `twx` の `x` で呼ばれない (ログでも 0 回)。
- 普通のプロービングの中だけの値 (`CLQPRB_G_MIN`・`CLQPRB_S_RHO`、EQUIV2 の全部、`PREPAR_*`、probe:32) は、主の求解では PRELCG の `P` が置き換え、サブ MIP では `!submip` で切れる。
  どちらも既定の道を通らないので、対象は × (stage2_HNG2_pre.md の束 13)。

## 段 3 の候補 (高)

| 束 | 主な値 | 理由 |
|---|---|---|
| ALNS-CP の 1 回の上限 | `LNS_CALL_MIN` 0.3、1 回 = 予算の残り × 2 | P58 の 4151 回のうち 22% が上限で止まり、17% は 0 ノード。止まる割合が問題で 3〜100% と違う。上限を広げると fast0507 で良く nexp で悪い記録 (treeinc 11.3 節)。成果は 1 回ごとに帰属できる |
| サブ MIP 1 本の上限 (1T) | `SUBMIP_TIME_MAX` 6・`SUBMIP_TIME_FRAC` 0.07・`SUBMIP_NOSOL_CAP` 250 | 解の難しい問題で多く当たる (6 手間秒 42 本、P58 は 2 本)。dano3_5 と 10teams で良い値が違う。1T と 4T で効き方が違う (印) |
| サブ MIP にするかの門 | `S4_RINSRATE` 0.5・`RRC_MIN_RATE` 0.3・`LPFACE_RATE` 0.3 | 観測した固定率が門の近くに集まり、半分・2 倍で判断が変わる回が多い (RINS 8/35・23/35、被約費用 5/36・29/36) |
| 目的の上限つきプロービングの門と見切り | `ROOT_OBJ_PROBE_MAX_GAP` 0.05・`OBJPROBE_GAP`・`GIVEUP` | 61 回のうち 20 回は半分・2 倍で判断が変わる。成果がその場で出て、STAGEEFF・ROOTLPP_EARLY と同じ形にできる |
| 入れ子の RENS の枠 | `SUBMIP_RENS_NODES_MULT` 0.1・`_TIME_FRAC` 0.15・`_TIME_MAX` 3 | cmflsp50 で 1/5 → 5/5。FKBv の「残りの手間でカットを止める」形が入った後に残る値を測る (今の値の半分・2 倍より先に) |
| プロービングの後のかけ直し | `PRR_MIN_ROW_FRAC` 0.1 (+ `PROBE_REPRESOLVE_MAX`・`PRR_MIN_FIXED`) | 58 問中 8 問で手間を払ってから捨てる。閾値の近くに drayage 2 問・bnatt500。良い向きが問題で逆の記録 (prr_harm・review2) |
| 支配された 0-1 列の固定 | `DOMCOL_MIN_FRAC` 0.1 | 見つかった固定の約 9 割をこの閾値で捨てる。rail507・air03 は得、nw04・seymour1 は害で、nw04 は 4T だけで害 (印) |
| LCG プロービングの成果 0 の間の上限 | `PRESOLVE_WORK_PROBE0` 1.15e9 | 58 問中 5 問で成果 0 のまま上限まで使う。巡ごとに ticks で数えられる。P58 では差が出にくいので ex9・ex10・irp を足す |
| 含意の組の本数の上限 | `PROBE_EDGE_CAP_MULT` 10 × 非零 | 58 問中 7 問で成果 0 の間に上限に届く。後で使われた回数で CLAUSELEN と同じ物差しが作れる |

- 段 3 の問題の組: P58 の代表 15 問だけでは、サブ MIP の上限・門・入れ子の枠がほとんど当たらない。ALNS-CP の上限で止まる割合が高い問題 (bppc4-08・neos-1456979・neos17・swath1 など) と
  低い問題、解の難しい問題 (dano3_5・doon・cmflsp50・10teams など)、前処理の束のための ex9・ex10・irp・drayage・bnatt500・rail507・nw04 を混ぜる。
- 段 3 の前に足す数えの印は、両ファイルの末尾に束ごとに書いた。既存の診断は `ENOMOTO_MIP_DEBUG_SUBMIP_STOP`・`ENOMOTO_MIP_SUBMIP_VERBOSE`・`ENOMOTO_MIP_RSTCRIT_DIAG`。

## 見込みの印 (FVQq の stage2.md の ◎/○/△ に合わせる、2026-12-23)

◎ は段 3 で先に回す 4 束。○ は回す価値があるが後 (別の作業の後・印を足してから)。△ は回さない。

| 印 | 束 (ファイルの束の番号) | 一言 |
|---|---|---|
| ◎ | root 12. ALNS-CP と木の大近傍探索 (`LNS_CALL_MIN`・1 回の予算) | 上限で止まる回が 22%、問題で 3〜100%。1 回ごとに成果を帰属できる |
| ◎ | root 11. 目的の上限つきプロービング (`ROOT_OBJ_PROBE_MAX_GAP`・`OBJPROBE_GAP`・`GIVEUP`) | 61 回中 20 回が半分・2 倍で判断が変わる。STAGEEFF と同じ物差しで閾値を足さない |
| ◎ | root 5. サブ MIP にするかの門 (`S4_RINSRATE`・`RRC_MIN_RATE`・`LPFACE_RATE`) | 固定率が門の近くに集まる。4T では並列なので両方で測る |
| ◎ | pre 3. プロービングの後のかけ直し (`PRR_MIN_ROW_FRAC` ほか) | 58 問中 8 問で手間を払って捨てる。良い向きが問題で逆の記録 |
| ○ | root 2. サブ MIP 1 本の上限 (`SUBMIP_TIME_MAX`・`_FRAC`・`NOSOL_CAP`) | 解の難しい問題で多く当たる。1T と 4T で効く上限が違う (印)。FKBv のカットの止め方と重なるので後 |
| ○ | root 3. 入れ子の RENS の枠 | FKBv の形が入ってから残る値を測る |
| ○ | pre 5. 支配された 0-1 列の固定 (`DOMCOL_MIN_FRAC`) | 得と害の問題がはっきり。nw04 は 4T だけで害 (1T と 4T で揺れる印) |
| ○ | pre 1. LCG プロービングの成果 0 の間の上限 (`PRESOLVE_WORK_PROBE0`) | 5/58 で上限まで使う。P58 で差が出にくく ex9・ex10・irp を足す必要 |
| ○ | pre 2. 含意の組の本数の上限 (`PROBE_EDGE_CAP_MULT`) | 7/58 で成果 0 のまま上限。使われた回数の印を足してから |
| ○ | root 1. ROOTCAP | 根の LP が重い 5 問だけ |
| ○ | root 9. 根の再スタートの閾値 (`GR_AUTO_MIN_FRAC` を含む。カットの側は FVQq の表で備考から参照) | 閾値の近くは 7/86、帰属が弱い |
| ○ | pre 6. 対称性の検出の手間と試行 | 上げても生成元が増えない記録が多い。手間の側だけ |
| ○ | pre 11. 早めの FJ・Local-MIP | P58 の該当 2〜3 問、主に 4T |
| △ | root 4・6・7・8・10・13・14・15・16、pre 4・7・8・9・10・12・14 | 当たらない・成果が 0 か疎い・帰属できない (各束の見立て) |
| — | pre 13. 既定の道で通らなかった値 | 対象外 (段 1 で × に訂正) |

- (a) を数える印を足すときは、FVQq の `ENOMOTO_MIP_DYNCOUNT` (src/mip/dyncount.rs、既定は切、主の木だけ) に足す。数えるだけにして、check_default で道筋が同じことを確かめる。
- 記憶の見張り (MEM2_FRAC・MEMCAP_*) は safe で対象外。FVQq の stage2.md の除外の注に名前だけ載る (HNG2 の表には置かない)。

## 中・低 (回さないもの)

- 中: ROOTCAP (P58 で当たるのは 0/60、根の LP が重い 5 問だけ)、根の再スタートの閾値 (閾値の近くは 7/86、帰属が弱い)、早めの FJ・Local-MIP の配分 (P58 の該当 2〜3 問、主に 4T)。
- 低: 暫定解なしの RENS・FP・RHBUDGET (当たる問題で成果が 0 か疎い)、内点からの丸め (値を動かすより写し違いの直しが先、noinc 5 節)、木の再スタート (判定の 9 割が新たな固定 0)、
  FJ・PRECHAIN (5 秒の窓に届かず、配分は既に成果連動)、4T の役 (4T だけ・壁時計)、サブ MIP の木の潜り (数えられず帰属できない)、対称性 (上げても生成元が増えないか遅くなる記録)、
  HNF・ORBPP・プロービングの巡の上限 (当たらない)。
