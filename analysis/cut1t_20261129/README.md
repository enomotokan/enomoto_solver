# newold の 1 スレッドで解けた数が減った原因の切り分け (2026-11-29、親の依頼・利用者の承認)

analysis/newold_20261129 7 節: 1 スレッドで新しい既定は解けた数が 91 → 86 (旧い既定だけ 9 問)、大きな遅れ (ns1208400 6.84・neos-933966 4.16・
swath3 4.14 ほか)。どの既定のせいか、揺れか仕組みの害かを見分ける。

## 1. 版と、11-27 以降に既定になったもの

- 新しい版: **cd1bf502f** の src (先端。FP_STAGE3=m (st3m)・POLISH_REUSE=b・止まらない件の直し (IPM_ORDER_DETACH・IPM_HEUR_GDL・TAB_MEMCAP) を含む)。
  check_default は新しい版の ref_default.json と全部一致すること。
- 旧い版: **cd10d12f7** (newold と同じ。11-27 の 240 問の def)。
- 11-27 以降の既定: cd10d12f7 と新しい版の src の `env_def!` の既定の差 (と `PRR_TIGHT` の既定 o) を docs/improvement_history.md の 11-27〜11-29 と突き合わせた。
  cfg.py の `OFF` が外すもの (`=0`・`off` で以前の形):

| 名前 | 外す環境変数 | 既定にした日 |
|---|---|---|
| enum | ENUM_ADAPT=0 (1st・z の全部) | 11-28 |
| enumz | ENUM_ADAPT=1st + ROWCLEAN=0 (z と ROWCLEAN だけ) | 11-28 |
| nra | NODEROWS_ADAPT=0 + NRA_SHARE=0 | 11-28 |
| pregd | PREGD=0 | 11-28 |
| btran | LU_BTRAN_OUT=0 | 11-28 |
| polish | POLISH_PRESOLVE・OVERRUN240・POLISH_BG・POLISH_IPM・POLISH_REUSE を全部 0 | 11-29 |
| treeeff | TREEEFF=rpsh (g だけ外す) | 11-29 |
| restore | RESTORE_MAP=0 + HL2_D2=0 | 11-29 |
| st3m | FP_STAGE3=0 + FP_STAGE3_LS=0 | 11-29 |
| rstloose | RSTLOOSE=0 | 11-28 |
| dualeq | DUALEQ=0 | 11-28 |
| prrtight | PRR_TIGHT=0 | 11-27 |
| refacbal | LU_REFAC_BAL=0 | 11-27 |
| alns | ALNS=0 | 11-27 |

- 外さないもの: PAR4ROLE (2 スレッド以上でだけ働く)、IPM_ORDER_BUSY・IPM_ORDER_DETACH・IPM_HEUR_GDL・TAB_MEMCAP (止まらない・メモリの安全網の直し)、
  フラグのない変更 (11-28 の誤答の直し (幅の小さい列の固定)、BTRAN の書き換えなど)。どの形を外しても戻らない問題は、これらか組み合わせの見込み。

## 2. 段取り (2 段)

- **段 1** (`plan.py 1 8` → shards.json、84 回、8 分担 各約 1.2 時間): 問題 14 (旧い既定だけ解けた 9 問: ns1208400・neos-933966・pg5_34・
  traininstance6・mushroom-best・rococoC10-001000・fast0507・dano3_5・neos-1456979、と 1.25 倍超の遅れの上位から swath3・n2seq36q・qap10・rail507・
  neos-3627168-kasai) × 種 1〜3 × {old_t1, new_t1}、1 スレッド、600 秒。同じ (問題, 種) の old と new は同じ台で続けて回す。
  → 種をまたいで new が遅い (3 種とも同じ向き) 問題を p2.json に書く。
- **段 2** (`plan.py 2 K` → shards2.json): p2.json の問題 × 種 1〜3 × {new-def_t1 と new-<外すもの>_t1 の 14 形}、新しい版だけ。
  → 問題ごとに「どれを外すと旧い既定の時間に戻るか」の表。

## 3. 回し方 (分担 K)

newold の worktree (es_old・venv_old = cd10d12f7、es_new・venv_new) を使う。新しい版は作り直す (計測中はしない)。

```bash
cd /home/user/es_new && git fetch origin ccr-1beed81b-ex0uhq
git checkout FETCH_HEAD -- analysis/cut1t_20261129 analysis/protoscreen_20261124
git checkout cd1bf502f -- src python Cargo.toml Cargo.lock pyproject.toml
/home/user/venv_new/bin/pip install -e .
/home/user/venv_new/bin/python analysis/protoscreen_20261124/check_default.py      # 全部一致 (新しい版の基準)
# 段 1
ES_PY_OLD=/home/user/venv_old/bin/python ES_PY_NEW=/home/user/venv_new/bin/python /home/user/venv_new/bin/python analysis/cut1t_20261129/run.py K
#   → analysis/cut1t_20261129/res_sK.jsonl
# 段 2 (出力の名を分ける)
ES_PY_OLD=/home/user/venv_old/bin/python ES_PY_NEW=/home/user/venv_new/bin/python /home/user/venv_new/bin/python analysis/cut1t_20261129/run.py K \
  analysis/cut1t_20261129/shards2.json analysis/cut1t_20261129/res2_sK.jsonl
```

- es_old・venv_old がない人は analysis/newold_20261129/README.md 2 節のとおり作る (check_default は cd10d12f7 の中の基準と全部一致)。
- 2 時間の上限で止まったら同じコマンドで回し直す (setsid・nohup は使わない)。区切りごとに push。
- 割り当て (段 1): 0 Eugj、1 J2UA、2 HwBw、3 FinV、4 GtSC、5 GcYE、6 HsTC、7 Ei45。

## 4. 始めた記録 (段 1、2026-11-29 22:45〜22:51 UTC)

- 8 分担とも始まった (0 Eugj・1 J2UA・2 HwBw・3 FinV・4 GtSC・5 GcYE・6 HsTC・7 Ei45)。
- 新しい版 (src などを cd1bf502f) の check_default は 8 人とも全部一致 (mik-250-20-75-4 5065・markshare_4_0 255209・exp-1-500-5-5 9。
  newold の新しい版 ad4170bd3 と同じ値)。旧い版は newold の es_old・venv_old (cd10d12f7、基準と全部一致) をそのまま使う。Ei45 は新しく組み、
  cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319・exp 5)。
