# rel240f: 240 問を今日の既定がそろった先端の既定 1 腕で回す (2026-12-23、HEAD5 の依頼、Gkoa)

前の rel240 (rel240d・rel240e) の結果と並べて、今の既定の位置を見る。

- 腕: `def_t1`・`def_t4` (版 `cfg.BUILD` の既定、環境変数なし) の 1 腕だけ。HiGHS・SCIP・前の版・PyPI 0.2.1 は入れない。
- 種 1、600 秒、240 問 (`problems.json`、rel240d・rel240e と同じ)。480 回。
- 4 分担 (`shards.json`): `plan.py 4 --arms1=def --arms4=def` で作り、各分担の中で 1T の回を全部先に、続けて 4T に並べ替えた。
  - 見積りは rel240e の def の実時間で、各分担 12.1 時間 (FcsJ が空いたので 3 分担から 4 分担に分け直した、HEAD5 の依頼)。
- 台と分担: Gkoa=0・HNG2=1・HsTC=2・FcsJ=3。
- 台本は rel240e の写し (`run.py`・`plan.py`・`summ.py`)。`cfg.py` だけ腕を def にした。計測中の印・プレフライト・台の識別は rel240e_prep の README のとおり。
- 版 `cfg.BUILD` = `6e171bfd53` (GZRx が RHDIVE の rhd0 を既定にした先端、HEAD5 の知らせ 2026-12-23 11:44 UTC)。

## 1. 各台の手順 (リポジトリの根から)

```
# 1. 取り込みとビルド (計測中の印があれば build_checked は止まる)
git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
bash scripts/build_checked.sh
git rev-parse HEAD        # cfg.BUILD 以降であること (run.py が src・python・Cargo.*・pyproject.toml が BUILD と同じかを確かめる)
# 取り込んだ先端で src などが BUILD より新しくなって run.py が「cfg.BUILD と違う」で止まるときは、
# 別の作業木を BUILD で作り、そこでビルドして回す:
#   git worktree add --detach ../es_rel240f <BUILD> && cd ../es_rel240f && bash scripts/build_checked.sh

# 2. 計測の前の確かめ (OK であること。drop_caches はしない)
PYTHONPATH=<highspy 1.16.1 の置き場> bash scripts/preflight.sh

# 3. 計測 (K は分担の番号。6900 秒の上限で止まったら同じコマンドで続きから)
PYTHONPATH=<highspy 1.16.1 の置き場> timeout 6900 python3 analysis/rel240f_20261223/run.py K
#   → analysis/rel240f_20261223/res_sK.jsonl
```

- 計測の間は、ビルド・push・作業木の src・python を変える取り込みをしない (run.py の印で push_checked・build_checked が止まる)。
- 約 6900 秒ごと (run.py が止まったとき) に、`git add -f analysis/rel240f_20261223/res_sK.jsonl` でコミットし、push_checked で push してから続ける。
- 全部終わったら同じように push し、Gkoa に知らせる (集計は `summ.py`)。

## 2. 回した記録 (2026-12-23〜24)

- 版はどの行も `cur-6e171bfd5` (BUILD)。4 台 (2.30GHz の型 2 台・2.10GHz の型 2 台、どれも 4 コア 16 GB)、2026-12-23 12:06 〜 12-24 01:55 UTC。
- 分担 0 (Gkoa、2.30GHz)・1 (HNG2、2.30GHz)・2 (HsTC、2.10GHz) は持ち主が全部回した。分担 3 (FcsJ、2.10GHz) は 0〜105 番を FcsJ、
  終わりの 16 回 (106〜121 番、def_t4) を Gkoa が `run.py 3 --tail` で 2.30GHz の台で回した (takeover.json {"3": 16}、res_s3_tail.jsonl)。
- Gkoa は初め分担 1 の終わり 15 回も引き取ったが、HNG2 がもう回し終えていたので 11 回で止めた。その行は res_dup_s1_tail.jsonl に残す
  (res_s*.jsonl の集計には入らない。同じ版を同じ型の別の台で回し直した 11 回で、res_s1 の def_t4 との比 (秒 + 10) は 0.951 [0.872, 1.036])。
- 480 回そろい、crash・killed・not_solved は 0。

## 3. rel240d の腕との比べ (`summ_cmp.py` → summ_cmp.txt)

比は分子 / 分母の (秒 + 10) の相乗平均の比、[ ] は問題ごとの log の比の 95% 区間 (種 1 つ)。1 より小さければ rel240f の既定が速い。
解けない回は 600 秒で数える。rel240d は 2026-12-11 08:36 〜 12-12 11:43 UTC、同じ 2 つの型の台 (2.10GHz 148 問・2.30GHz 92 問)、
HiGHS は highspy 1.16.1 (threads = 1 / 4、mip_rel_gap = 0、parallel は既定の choose で 4T は木を 4 本)、rel240d の既定は b50c32e2b。

| 対 | スレッド | M 186 問 | 240 問全部 | 解けた数 (240 問) |
|---|---|---|---|---|
| rel240f def / rel240d HiGHS | 1T | 0.840 [0.731, 0.966] | 0.872 [0.779, 0.976] | 102 対 105 |
| rel240f def / rel240d HiGHS | 4T | 0.696 [0.604, 0.802] | 0.747 [0.664, 0.839] | 124 対 111 |
| rel240f def / rel240d def | 1T | 0.956 [0.887, 1.031] | 0.943 [0.887, 1.003] | 102 対 95 |
| rel240f def / rel240d def | 4T | 0.949 [0.878, 1.025] | 0.945 [0.884, 1.012] | 124 対 117 |

- 片方だけ解けた問題 (240 問、HiGHS との対): 1T は当方だけ 14・HiGHS だけ 17、4T は当方だけ 23・HiGHS だけ 10 (一覧は summ_cmp.txt)。
- 食い違い (solu.json との不一致、rel240d の HiGHS・既定の最適値との不一致、最適と実行不能の衝突): 0 件。
- 台と日が違う比べである: 同じ問題の 2 つの回の台の型が同じ問題 (約 130 問) だけで見た比は、HiGHS との対で 1T 0.897 [0.766, 1.050]・
  4T 0.763 [0.650, 0.896]、rel240d の既定との対で 1T 0.982 [0.901, 1.070]・4T 0.970 [0.884, 1.065]。台の型が違う問題では比がどれも小さく出る。
  台の型の組 (rel240f の台, rel240d の台) ごとの比 (問題数) は下のとおりで、どちらの型が速いという向きはそろっていない
  (問題の組が組ごとに違うので、台の差と問題の差が分けられない。物差しで見る):

  | 対 | (2.10, 2.10) | (2.10, 2.30) | (2.30, 2.10) | (2.30, 2.30) |
  |---|---|---|---|---|
  | def / rel240d def 1T | 0.990 (78) | 0.951 (43) | 0.871 (70) | 0.970 (49) |
  | def / rel240d def 4T | 0.968 (71) | 0.960 (34) | 0.899 (77) | 0.973 (58) |
  | def / rel240d HiGHS 1T | 0.896 (78) | 0.769 (43) | 0.894 (70) | 0.898 (49) |
  | def / rel240d HiGHS 4T | 0.785 (71) | 0.768 (34) | 0.711 (77) | 0.737 (58) |
- 物差し (HiGHS を今の台で 20 問ほど測り直して rel240d の値とのずれを見る): FcsJ が回す (HEAD5 12-24)。res_highs.jsonl ができれば summ_cmp.py の (4) に出る。
