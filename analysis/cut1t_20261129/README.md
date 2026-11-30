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

## 5. 段 1 の結果 (2026-11-30 00:05 UTC、84 / 84 回、`s1tab.py` → `s1tab.txt`)

秒 (旧い既定 / 新しい既定、TL = 600 秒で時間切れ)、1 スレッド、種 1〜3。比はずらし 10 秒の幾何平均 (新 / 旧)。

| 問題 | 種 1 | 種 2 | 種 3 | 比 | 新が遅い種 |
|---|---|---|---|---:|---:|
| swath3 | 85 / 399 | 173 / 345 | 134 / 310 | 2.64 | 3/3 |
| ns1208400 | 80 / TL | 113 / 172 | 247 / 246 | 2.15 | 2/3 |
| neos-933966 | 162 / TL | 238 / 185 | 76 / 133 | 1.67 | 2/3 |
| mushroom-best | 452 / TL | 272 / TL | 372 / TL | 1.66 | 3/3 |
| qap10 | 50 / 95 | 53 / 71 | 47 / 73 | 1.48 | 3/3 |
| pg5_34 | 382 / TL | 390 / 498 | 389 / TL | 1.45 | 3/3 |
| neos-3627168-kasai | 99 / 153 | 83 / 145 | 89 / 92 | 1.37 | 3/3 |
| fast0507 | 402 / TL | TL / TL | 428 / TL | 1.27 | 2/3 (残りは両方 TL) |
| rococoC10-001000 | 476 / TL | TL / TL | 497 / TL | 1.15 | 2/3 (残りは両方 TL) |
| rail507 | 361 / 535 | TL / TL | TL / TL | 1.14 | 1/3 |
| traininstance6 | 560 / TL | TL / TL | TL / 485 | 0.95 | 1/3 |
| dano3_5 | TL / TL | TL / 455 | TL / TL | 0.91 | 0/3 |
| neos-1456979 | TL / 366 | TL / 415 | TL / 343 | 0.63 | 0/3 |
| n2seq36q | 214 / 402 | 544 / 35 | 273 / 29 | 0.27 | 1/3 |

- **揺れ (種で向きが変わる・新しい既定が速い)**: n2seq36q・neos-1456979・dano3_5・traininstance6・rail507・neos-933966 (種 2 は新が速い)。
  newold (種 1) で「旧いだけ解けた」の neos-1456979・dano3_5・traininstance6 は、種 1〜3 では新しい既定のほうが解けている。
- **段 2 へ (p2.json、8 問)**: 新が速い種がなく、新が遅い種が 2 つ以上: swath3・qap10・pg5_34・mushroom-best・neos-3627168-kasai (3/3)、
  fast0507・rococoC10-001000 (2/3、残りの種は両方 TL)、ns1208400 (2/3、種 3 は 246.8 / 246.4 秒で同じ)。
  kasai の種 3 (89 / 92 秒) は差が小さいが、数え方どおり入れる。

## 6. 段 2 (`plan.py 2 10` → shards2.json、8 問 × 種 1〜3 × 15 形 = 360 回、10 分担 各 4〜5 時間の見積り)

- 形: new-def_t1 (新しい既定) と、new-<外すもの>_t1 の 14 形 (1 節の表)。どれも新しい版の venv で解く (旧い版は使わない。run.py は ES_PY_OLD も
  要るので、旧い版のない台では別の python を渡してよい)。同じ (問題, 種) の 15 回は同じ台で続けて回す。
- 割り当て: 0 Eugj、1 J2UA、2 HwBw、3 FinV、4 GtSC、5 GcYE、6 HsTC、7 Ei45、8 FcsJ、9 JJTM。
- 集計 (このあと作る): 問題ごとに、外すと新しい既定より速くなり、旧い既定の秒に近づく形を、種 1〜3 で同じ向きかで見る。

### 段 2 の組み替え (2026-11-30 03:50 UTC、takeover.json・--tail。段 1 と同じ形、2 回で 1 組)

- 分担 3・4・9 が終わった。手の空いた FinV に分担 2 (HwBw、60 回中 11 回済み) の終わりの 15 組 (30 回 = (問題, 種) の 2 つ分)、GtSC に分担 1 (J2UA、
  45 回中 12 回) の終わりの 15 組、JJTM に分担 0 (Eugj、30 回中 11 回) の終わりの 7 組 (14 回) を渡す (`{"2": 15, "1": 15, "0": 7}`)。
  分担 0 の 7 組は (問題, 種) の 15 回の区切りと 1 回ずれるので、その (問題, 種) の 1 回だけ持ち主の台で回る (比べの元の new-def と別の台になりうる)。
- 手伝いは `run.py K shards2.json res2_sK_tail.jsonl --tail` (出力の名を分ける)。持ち主は次に回し直す前に takeover.json を取り込む。

## 7. 段 2 の結果 (2026-11-30 05:00 UTC、360 / 360 回、`s2tab.py` → `s2tab.txt`)

new-def (新しい既定) と外した形の秒 (種 1 / 2 / 3)、比は new-def に対するずらし幾何平均。「○」= 3 種とも new-def より速い。旧い既定の秒は段 1。

| 問題 | 旧い既定 | new-def | 外すと戻る形 (3 種とも速い、比) | ほかに目立つ形 (3 種そろわない) |
|---|---|---|---|---|
| qap10 | 50 / 53 / 47 | 122 / 84 / 68 | **refacbal** 67 / 62 / 45 (0.68、旧い既定並み) | なし (ほかは 0.99〜1.05) |
| mushroom-best | 452 / 272 / 372 | 597 / 473 / TL | **refacbal** 259 / 253 / 500 (0.59、旧い既定並みかより速い) | なし |
| pg5_34 | 382 / 390 / 389 | 516 / 432 / TL | **restore** 386 / 301 / 322 (0.66、旧い既定並み)、**refacbal** 377 / 368 / 549 (0.83) | nra 435 / 443 / 444 (0.86、種 2 だけ遅い) |
| neos-3627168-kasai | 99 / 83 / 89 | 197 / 182 / 99 | **nra** 97 / 99 / 68 (0.59)、**alns** 89 / 119 / 60 (0.59) (どちらも旧い既定並み) | rstloose 0.98 は差が小さい (揺れの幅) |
| swath3 | 85 / 173 / 134 | 344 / 331 / 326 | **restore** 189 / 160 / 228 (0.58)、**treeeff** 162 / 215 / 232 (0.61) (旧い既定まではもどらない) | refacbal 161 / 408 / 200 (0.72、種 2 は遅い)。enum 0.97 は差が小さい |
| fast0507 | 402 / TL / 428 | TL / TL / TL | なし | **refacbal** 499 / 478 / TL (種 1・2 で解ける、旧い既定に近い) |
| rococoC10-001000 | 476 / TL / 497 | TL / TL / TL | なし | **alns** TL / 411 / 555 (種 2・3 で解ける) |
| ns1208400 | 80 / 113 / 247 | TL / 171 / 236 | なし | restore 144 / 272 / 155 (0.64、種 2 は遅い)。nra は種 1 だけ速い (145) |

- **LU_REFAC_BAL (refacbal、11-27)**: qap10・mushroom-best で外すと旧い既定並みに戻り、pg5_34・fast0507 でも大きく効く。4 問 (と swath3 の 2 種) の
  1 スレッドの遅れの一番の元。qap10 は外すと根で閉じる (0 ノード、FinV の報告)。
- **RESTORE_MAP + HL2_D2 (restore、11-29)**: pg5_34 で旧い既定並みに戻り、swath3・ns1208400 (2 種) でも速くなる。
- **NODEROWS_ADAPT + NRA_SHARE (nra、11-28)・ALNS (alns、11-27)**: kasai でどちらを外しても旧い既定並み。alns は rococoC10 でも外すと解ける
  (ただし swath3・ns1208400・mushroom-best では外すと遅くなる)。
- **TREEEFF の g (treeeff、11-29)**: swath3 で外すと速くなる (0.61)。pg5_34 では外すと遅い。
- swath3 は 1 つ外しても旧い既定 (85〜173 秒) までは戻らず、restore・treeeff・refacbal の重なりの見込み。
- ほかの形 (btran・dualeq・polish・pregd・prrtight・st3m・enum・enumz・rstloose) は、どの問題でもほぼ中立 (比 0.97〜1.07)。
- 段 1 の揺れの 6 問 (n2seq36q・neos-1456979・dano3_5・traininstance6・rail507・neos-933966) は段 2 に入れていない。
