# 新しい既定と旧い既定 (2026-11-27 ごろ) の MIPLIB 240 問 (段取りだけ。heurfp の 240 問が終わってから回す)

親の依頼 (2026-11-29、利用者の方針「既定の候補が溜まったら 240 問でまとめて測り直す」)。

## 1. 旧い既定の作り方 (案)

**勧め: 旧い版のコミット cd10d12f7 からビルドする** (2026-11-27 の 240 問、analysis/combo3_20261126/s2 の版)。
- 11-27 以降に既定になったものは 16 件以上 (docs/improvement_history.md の 11-27〜11-29: RETRY_ZMAX・PATHH_SLACK・ALNS・LU_REFAC_BAL・PRR_TIGHT・
  DUALEQ・RSTLOOSE・PAR4ROLE・ENUM_ADAPT (1st → 1stz)・NODEROWS_ADAPT・NRA_SHARE・PREGD・ROWCLEAN・BTRAN_OUT・研磨の A・POLISH_BG・POLISH_IPM・
  TREEEFF・RESTORE_MAP・HL2_D2 など)、src・python の変更は cd10d12f7 から 119 コミット。
- 「新しい版で追加の既定を全部 `=0`・`off`」の形は、外し忘れが起きやすく、フラグのない変更 (誤答の直し 11-28 の幅の小さい列の固定、BTRAN の書き換え、
  API の変更など) が残るので、旧い既定にはならない。`=0` で以前とぴったり同じにならない既定 (値を寄せる形など) もある。
- cd10d12f7 なら、2026-11-27 の 240 問の def の結果 (combo3 s2、同じ版) とも突き合わせられる (同じ機械で同じ値が出るかの確かめになる)。
- 旧い版は今の台本 (scripts/run_miplib_benchmark.py) で動く: cd10d12f7 の python/ に `benchmark_highs._read_our_model` がある (11-27 の計測で使った)。

もう 1 つの案 (安い形): 新しい既定だけを 240 問 × 1・4 スレッドで回し (480 回、約半分の手間)、11-27 の def の結果 (combo3 s2) と比べる。
機械と時刻が違う比べになる (combo3 s2 vsold と同じ注記) ので、判定には上の対の形を勧める。

## 2. 回し方 (対の形)

- 設定: cfg.py (`old_t1`・`old_t4`・`new_t1`・`new_t4`、どれも環境変数は足さない)。同じ (問題, スレッド) の old と new は同じ分担で続けて回す。
- ビルドを 2 つ持つ: 旧い版と新しい版を別々の worktree に置き、別々の venv に `pip install -e .` する。run.py は `ES_PY_OLD`・`ES_PY_NEW`
  (各 venv の python) で解く側を選ぶ。
- 分担: `plan.py 8` → shards.json (8 分担、各約 14.7 時間の見積り。親の許しで 6 分担より細かく分けた)。

```bash
# 旧い既定 (cd10d12f7)
git -C /home/user/enomoto_solver fetch origin ccr-1beed81b-ex0uhq
git -C /home/user/enomoto_solver worktree add --detach /home/user/es_old cd10d12f7
python3 -m venv /home/user/venv_old && /home/user/venv_old/bin/pip install maturin highspy==1.15.1 numpy
(cd /home/user/es_old && /home/user/venv_old/bin/pip install -e .)
ln -s /home/user/enomoto_solver/.miplib_cache /home/user/es_old/.miplib_cache
# 新しい既定 (ad4170bd3) と台本
git -C /home/user/enomoto_solver worktree add --detach /home/user/es_new FETCH_HEAD   # 台本 (analysis/newold_20261129) を含む先端
git -C /home/user/es_new diff --stat ad4170bd3 HEAD -- src python Cargo.toml Cargo.lock pyproject.toml   # 空でなければ:
#   git -C /home/user/es_new checkout ad4170bd3 -- src python Cargo.toml Cargo.lock pyproject.toml
python3 -m venv /home/user/venv_new && /home/user/venv_new/bin/pip install maturin highspy==1.15.1 numpy
(cd /home/user/es_new && /home/user/venv_new/bin/pip install -e .)
ln -s /home/user/enomoto_solver/.miplib_cache /home/user/es_new/.miplib_cache
# 確かめ: 新しい版は今の基準 (mik 5065、markshare 255209)、旧い版は cd10d12f7 の中の基準と一致するか
(cd /home/user/es_old && /home/user/venv_old/bin/python analysis/protoscreen_20261124/check_default.py)
# どちらの enomoto_solver を読むか: venv_old → /home/user/es_old/python/…、venv_new → /home/user/es_new/python/…
(cd /home/user/es_new && /home/user/venv_old/bin/python -c 'import enomoto_solver; print(enomoto_solver.__file__)')
(cd /home/user/es_new && /home/user/venv_new/bin/python analysis/protoscreen_20261124/check_default.py)
# 計測 (台本は新しい版の worktree のもの)
cd /home/user/es_new && ES_PY_OLD=/home/user/venv_old/bin/python ES_PY_NEW=/home/user/venv_new/bin/python \
  /home/user/venv_new/bin/python analysis/newold_20261129/run.py K
```

- 旧い版の check_default は、cd10d12f7 の ref_default.json (同じ worktree の中) と一致すること。
- 2 時間の上限で止まったら同じコマンドで回し直す (子のセッションで再開が権限で拒まれたら、親に知らせる)。setsid・nohup は使わない。
- 集計: `python analysis/newold_20261129/summ.py` (new_tN / old_tN。表の「既定」は旧い既定、「試作」は新しい既定と読む)。

## 3. 版と割り当て (2026-11-29 07:45 UTC、親の判断 (b): 今の先端で始める)

- **新しい既定: ad4170bd3** (始めるときの先端)。src・python は 3a6a53cbd (RESTORE_MAP=b・HL2_D2=r の既定化) に、既定オフの試作 POLISH_REUSE
  (da39937fb) を足しただけ。GGo5 の研磨の変更 (POLISH_REUSE) は、既定にするかが決まっていないので入れない (親の判断)。
  check_default は新しい基準 (ref_default.json: mik-250-20-75-4 **5065**、markshare_4_0 **255209** ノード、ほか 4 問) と一致すること。
- **旧い既定: cd10d12f7**。check_default は cd10d12f7 の中の ref_default.json と一致すること。
- 旧い venv の python がどちらの enomoto_solver を読むかの確かめ (計測は新しい版の worktree で回すので):
  `cd /home/user/es_new && /home/user/venv_old/bin/python -c "import enomoto_solver; print(enomoto_solver.__file__)"` → /home/user/es_old/python/…、
  venv_new なら /home/user/es_new/python/…。台本 (scripts/run_miplib_benchmark.py) は scripts/ を sys.path に足すだけなので、作業の場所の python/ は読まない。
- 割り当て (heurfp の 240 問を終えた人から順、親の許し): 0 Eugj、1 FcsJ、2 J2UA、3 HwBw、4 FinV、5 GtSC・6 GcYE (P3 の後)、7 HsTC (heurfp 分担 4 の tail の後)。
  Ei45 (越えた回の回し直しの後)・JJTM (heurfp 分担 5 の後) は、遅れた分担の tail の手伝いに回す。分担の組み替えは heurfp と同じ takeover.json・--tail。

## 4. 始めた記録 (分担ごと)

| 分担 | 人 | 始めた (UTC) | 新しい版の check_default | 旧い版の check_default | 読む先の確かめ |
|---|---|---|---|---|---|
| 0 | Eugj | 11-29 07:50 | 全部一致 (mik 5065・markshare 255209・exp-1-500-5-5 9) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319・exp 5) | es_old・es_new とも正しい |
| 3 | HwBw | 11-29 07:52 | 全部一致 (mik 5065・markshare 255209) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319) | es_old・es_new とも正しい |
| 2 | J2UA | 11-29 07:52 | 全部一致 (mik 5065・markshare 255209) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319) | es_old・es_new とも正しい |
| 4 | FinV | 11-29 07:53 | 全部一致 (mik 5065・markshare 255209) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319) | es_old・es_new とも正しい |
| 5 | GtSC | 11-29 07:52 | 全部一致 (mik 5065・markshare 255209) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319) | es_old は正しい |
| 1 | FcsJ | 11-29 08:04 | 全部一致 (mik 5065・markshare 255209・exp 9) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319・exp 5) | es_old・es_new とも正しい |
| 6 | GcYE | 11-29 08:10 | 全部一致 (mik 5065・markshare 255209) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319) | es_old は正しい |
| 7 | HsTC | 11-29 08:16 | 全部一致 (mik 5065・markshare 255209) | cd10d12f7 の基準と全部一致 (mik 3703・markshare 272319) | es_old・es_new とも正しい |

## 5. 集計のときの注記 (2026-11-29、HANG の調べ analysis/hang_20261129 の 5・6 節)

- heurfp の 240 問 (bb9540475) の 4 スレッドの crash (rail02・neos-3402454-bohle) は、どちらも台のメモリの上限 (約 14 GB) による OOM (-9)。
  - rail02 は先端 6f429ce1c (ENOMOTO_T_MIP_TAB_MEMCAP) で直ったが、newold の新しい版 ad4170bd3 はその前なので、新旧とも同じく落ちる見込み。
  - bohle の 4 スレッドは先端でも OOM。1 スレッドの 900 秒の止まり (根の interior rounding) は b486d119a で直ったが、これも ad4170bd3 の後。
- 集計では、両方とも無効な組は summ.py の「両方無効の組を除く」の行で除いて読む。

## 6. 分担の組み替え (takeover.json・--tail、heurfp と同じ形)

- 2026-11-29 20:15 UTC: 分担 5 (GtSC) が終わったので、分担 6 (GcYE、58/122 回) の終わりの 24 組を GtSC に渡す (`{"6": 24}`)。
  組の数は、残り (64 回) の見積りの時間が持ち主と手伝いで半分ずつになる数。GcYE は次に回し直す前に takeover.json を取り込む。
- 2026-11-29 20:50 UTC: 分担 3 (HwBw) が終わったので、分担 7 (HsTC、72/120 回) の終わりの 20 組を HwBw に渡す (`{"7": 20}`、残りの見積りの半分)。
- 2026-11-29 20:50 UTC: 分担 6 の持ち主 (GcYE) が持ち分を終えたので、分担 0 (Eugj、push 済み 71/120 回) の終わりの 16 組を GcYE に渡す (`{"0": 16}`。
  push 済みの数が古い見込みなので、残りの見積りの半分 (20 組) より少なめ)。
- 2026-11-29 21:10 UTC: GcYE が分担 0 の終わりの 16 組を終えた (32 回とも最適、1 回で完走) ので、分担 2 (J2UA、push 済み 71/120 回) の終わりの 18 組を GcYE に渡す (`{"2": 18}`)。
- 2026-11-29 21:40 UTC: 分担 7 の持ち主 (HsTC) が持ち分を終えた (rail02 t4 は新旧とも OOM で crash 確定) ので、分担 1 (FcsJ、push 済み 74/118 回) の終わりの 16 組を HsTC に渡す (`{"1": 16}`)。
- 2026-11-29 21:40 UTC: 分担 2 の持ち主 (J2UA) が持ち分 84 回を終えたので、分担 4 (FinV、push 済み 76/120 回) の終わりの 14 組を J2UA に渡す (`{"4": 14}`)。
