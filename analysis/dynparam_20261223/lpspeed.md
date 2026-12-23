# 候補 U: 木の中の LP の速さの値 (H7if、HEAD5 の依頼 2026-12-23)

対象 (stage2.md の最後の行、別枠): `ENOMOTO_T_MIP_LU_MAX_UPD` 64・`SYNTH_CLOCK_FACTOR` 16・`ENOMOTO_T_MIP_NODELP_HEAVY` 100・`ENOMOTO_T_MIP_NODELP_BG_MIN` 16。
成果は LP の速さで、物差しは「再分解までの 1 反復あたりの手間 (FTRAN/BTRAN の伸び) と再分解の手間の損益分岐」(HEAD5)。

## 1. 下調べ: 既定の道で通るか

- `SYNTH_CLOCK_FACTOR` (16、`src/params.rs`): **既定では通らない。** 2026-11-27 から既定の `ENOMOTO_LU_REFAC_BAL=k` (`basis_kernel.rs` の `refac_bal_due`) が、
  再分解を「分解 1 回の手間 B と、分解してからの求解の手間の累計 S_k」の釣り合いで決めている
  (直近の 1 反復の手間 × k ≥ B + S_k、つまり分解を含めた 1 反復あたりの平均が最小になる所。係数・閾値なし)。
  `SYNTH_CLOCK_FACTOR` は `REFAC_BAL=0` のときの合成の時計 (`synth_clock_should_refactor_density`) でだけ使う。→ 型 (d) で閉じる (判断を変える場面が既定にない)。
  - これはすでに HEAD5 の言う物差しそのもの (損益分岐) で、HiGHS の「合成の時計の手間が分解の手間に達したら」(係数 1、更新 50 回以上、`HEkk::updateFactor`) より
    釣り合いの点を直に狙う形になっている。
- `ENOMOTO_T_MIP_LU_MAX_UPD` (64、`src/simplex/mip_lp.rs`): 同じ基底の手元の LU を次の LP (ノードの LP・強分枝の子など) に渡すとき、
  FT 更新がこの回数以上なら渡さず分解し直させる。渡した LU を受けた求解では、釣り合いの記録 (`BasisKernel::bal_hist`) が空から始まる
  (分解してからの手間の推移が途切れる) ので、求解をまたぐと釣り合いが効きにくい。その歯止めとして 64 がある形。
  - HiGHS (1.16.1 の源): MIP の LP (`HighsLpRelaxation`) は分解をノードの LP をまたいで持ち越し、更新の数も合成の時計の累計も続ける。
    渡すときの上限に当たるものはない (`simplex_update_limit` 5000 は 1 回の求解の中の安全網)。
- `NODELP_HEAVY` (100)・`NODELP_BG_MIN` (16) (`solver.rs`): スレッドのノードの LP の平均の反復が 100 以上になったら (16 回解いてから)、
  一度だけ BFRT の組の進め方 (`NODELP_BFRT_GROUP=h`、既定) に切り替え、戻らない。100 未満の間は `NODELP_PERTURB=phg` の `g` で摂動・前向き Harris も使わない。

## 2. 当たる頻度 (P58 × 種 1、1T・60 秒、`ENOMOTO_MIP_DYNCOUNT=1`、`res_lpspeed_dc_H7if.jsonl`)

数えは DYNCOUNT に足した (数えるだけ。check_default は DYNCOUNT=1 でも 6 問とも一致)。LU の数えは `TwoStageLp` の全ての LP
(強分枝の子・サブ MIP も含む) で、ノードの LP の数えは主の木・深さ 1 以上だけ。

- `LU_MAX_UPD`: **当たる。** 58 問の合計で、同じ基底の LU を渡す場面 109 万回のうち、渡した 102 万回 (うち更新 32〜63 回 = 半分なら渡さない 37 万回)、
  上限で渡さなかった 6.9 万回 (うち 64〜127 回 = 2 倍なら渡す 6.8 万回)。49 問で、半分か 2 倍で判断の変わる場面が 5% 以上ある。
  上限で渡さなかった割合の高い問題: cvs16r128-89 0.40・mzzv42z 0.40・ran14x18-disj-8 0.30・30n20b8 0.30・graph20-20-1rand 0.29・neos-860300 0.26・
  neos-1456979 0.25・qiu 0.23・p200x1188c 0.23・mc11 0.21。gen-ip054・mas74・mas76・blend2・fiber はほぼ 0 (更新が少ないうちに次の LP へ)。
- `NODELP_HEAVY`・`BG_MIN`: **ほとんど当たらない (型 (d))。** ノードの LP を 16 回以上解いた 36 問のうち、
  重いの印が立ったのは 4 問 (30n20b8・cvs16r128-89・neos-1456979・neos-911970)。平均が 50〜200 の帯 (半分・2 倍で判断が変わる所) に 5% 以上の LP があるのは
  30n20b8 (100〜200 に 75%、2 倍なら印が立たない)・neos-860300 (50〜100 に 84%、半分なら立つ)・neos-1456979 (始めの 16〜31 回で 100 を超えて印が立ち、
  その後の平均は 50 未満) の 3 問。BG_MIN の窓 (8〜31 回目で平均 100 以上) に入る LP があるのは 6 問で、どれも 2〜24 回。
  → 閉じる提案 (成果型にしても判断が変わる問題が 3〜5 問しかない)。なお、両腕の手間を移動平均で比べる試作 `NODELP_BFRT_GROUP=c` がすでにある。

## 3. 試作 `ENOMOTO_MIP_LUWARM=1` (既定は切、bff9b2d1d)

- 再分解の釣り合いの記録を、求解の器 (`BasisKernel::bal_hist`) でなく因子 (`FtLu::bal_hist`) に持たせる。LU を次の LP に渡しても記録が続くので、
  求解をまたいでも釣り合い (分解を含めた 1 反復あたりの平均が最小の所) で分解し直す。あわせて渡すときの上限 64 を外す。
  HiGHS と同じく「分解をノードの LP をまたいで持ち越し、手間の釣り合いだけで分解し直す」形。新しい値は足さない。手間は今の `synth_tick` (演算の数) のまま。
- check_default: 切で 6 問とも一致 (`check_default_luwarm_off.txt`)。`LUWARM=1` では qnet1 (15 → 16)・mik-250-20-75-4 (11023 → 10147) の道筋が変わる
  (目的値は同じ。2 回解いて同じ = 1T で決定的。`check_default_luwarm.txt`)。

## 4. 比べ (1T・300 秒・種 1〜3、`jobs_lpspeed.json` → `res_lpspeed_H7if.jsonl`)

- 腕: `lpspeed_half` (`LU_MAX_UPD=32`)・`lpspeed_def`・`lpspeed_dbl` (128)・`lpspeed_dyn` (`LUWARM=1`)。DET1T は付けない。同じ (問題, 種) の 4 腕は同じ台で続けて。
- 問題: 当たる 12 問 (neos5・pk1・mas76・timtab1・eil33-2・mc11・roll3000・qiu・binkar10_1・noswot・mik-250-20-75-4・h80x6320d) と、
  当たりの少ない対照 3 問 (nw04・exp-1-500-5-5・beavma)。

### 4.1 種 1 (H7if、`python3 lpspeed_ana.py 1`)

- (秒 + 10) の相乗平均の比 (15 問): half/def 1.022、dbl/def 1.005、**dyn/def 0.937**。ノード数が def と同じ組を 1 とみた比: 1.018・1.001・**0.915** (同じ組は 3 問、どれも対照の 3 問)。
- 道筋が同じ組は対照の 3 問だけで、当たる 12 問は 4 腕ともノード数が違う (LU の渡し方が変わると LP の解 (退化した最適解のどれか) が変わる)。
  そのため「道筋が同じ問題での 1 反復あたりの秒の比」(HEAD5) は、この 12 問では取れない。代わりに、ログから 1 反復あたりの手間を腕ごとに出した。
- 1 反復あたりの LU の手間 (主の TICKS の `lu` ÷ 双対単体法の反復、RANGECHK の行。全ての LP): dyn/def は問題で上下する
  (pk1 2184/2273・eil33-2 5783/6042・mc11 17938/19922・noswot 4393/4500 は減る、neos5 8747/8156・mas76 3470/3168・qiu 9624/8764・roll3000 43297/37966 は増える)。
  ノードの LP の 1 反復あたりの秒も同じく上下する (neos5 20.2/20.4 μs、qiu 61.3/76.2、eil33-2 139.8/114.1、timtab1 43.4/36.1)。
  → 持ち越しで 1 反復が軽くなる、とははっきり言えない。dyn の得 (neos5 154 → 96 秒・pk1 56 → 49・noswot 11.0 → 9.7・qiu 29 → 21・mc11 73 → 41) は、
  主にノード数の減り (neos5 26.5 万 → 18.6 万・pk1 21.1 万 → 16.8 万) から来ている。種 2・3 で向きがそろうかを見る。
- 数値の害: polish の回数 ÷ 千反復は、dyn で少し増える問題がある (mc11 4.2 → 6.1、h80x6320d 0.7 → 1.3、timtab1 0.6 → 0.9)。ほかはほぼ同じ。
  数値で捨てた双対証明 (`rejected as numerically unreliable`) は dyn で増えない (binkar10_1 106 → 76、ほかは 0〜1)。
  特異・解き直しを直に数える行はログにない (要るなら数えを足す)。
- 同じ道筋の揺れ: nw04 は 4 腕とも同じ道筋 (ノード 0、根のカットまで同じ) なのに、dyn だけ 15.3 → 25.3 秒 (分離の秒まで一様に 1.5 倍)。台の揺れで、LU とは関係ない。

- fuzz (`analysis/orbgrp_20261209/fuzz_default_og.sh` に `ENOMOTO_MIP_LUWARM=1`、bff9b2d1d): 1T・4T とも 15 本すべて bad 0
  (`fuzz_luwarm_t1.out`・`fuzz_luwarm_t4.out`)。

(種 2 HJZ2・種 3 Ei45 は計測中)
