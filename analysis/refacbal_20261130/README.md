# LU_REFAC_BAL を外した形の MIPLIB 240 問 (2026-11-30、親の依頼・利用者の承認)

analysis/cut1t_20261129 7 節: newold の 1 スレッドの遅れ (qap10・mushroom-best・pg5_34・fast0507・swath3 の 2 種) の一番の元は
`ENOMOTO_LU_REFAC_BAL` (11-27 に既定 `k`)。これを外した形 (`=0`、前の形) を、今の先端の既定と 240 問で比べる。

## 1. 設定と版

- cfg.py: `def_t1`・`def_t4` (今の既定) と `nobal_t1`・`nobal_t4` (既定 + `ENOMOTO_LU_REFAC_BAL=0`)。同じ (問題, スレッド) の def と nobal は
  同じ分担で続けて回す (同じ機械・同じビルド)。
- 版: **2bfa82393** の src (先端。メモリの直し TAB_MEMCAP・MEMGUARD・DL_SLOW、REFAC_DEADLINE、st3m、POLISH_REUSE を含む)。
  check_default は先端の ref_default.json と全部一致すること。
- 分担: `plan.py 10` → shards.json (10 分担、各約 11.8 時間の見積り、960 回)。割り当て: 0 Eugj、1 J2UA、2 HwBw、3 FinV、4 GtSC、5 GcYE、
  6 HsTC、7 Ei45、8 FcsJ、9 JJTM (cut1t と同じ 10 人)。

## 2. 回し方 (分担 K)

newold・cut1t の es_new・venv_new を作り直して使う (計測中はビルドしない)。

```bash
cd /home/user/es_new && git fetch origin ccr-1beed81b-ex0uhq
git checkout FETCH_HEAD -- analysis/refacbal_20261130 analysis/protoscreen_20261124 analysis/final_20261118 analysis/combo_20261124
git checkout 2bfa82393 -- src python Cargo.toml Cargo.lock pyproject.toml
/home/user/venv_new/bin/pip install -e .
/home/user/venv_new/bin/python analysis/protoscreen_20261124/check_default.py       # 全部一致
/home/user/venv_new/bin/python analysis/refacbal_20261130/run.py K                   # → analysis/refacbal_20261130/res_sK.jsonl
```

- 2 時間の上限で止まったら同じコマンドで回し直す (setsid・nohup は使わない)。区切りごとに push。分担の組み替えは takeover.json・`--tail`。
- 集計: `summ.py` (nobal_tN / def_tN。表の「既定」は今の既定、「nobal」は REFAC_BAL を外した形)。いつもの目安に加えて、
  1T で newold の旧いほうだけ解けた 9 問と cut1t の 8 問が戻るか、4T で refacbal の既定化のときに効いていた問題の効きが残るかを見る。

## 3. 始めた記録 (2026-11-30 05:47〜05:48 UTC)

- 10 分担とも始まった (0 Eugj・1 J2UA・2 HwBw・3 FinV・4 GtSC・5 GcYE・6 HsTC・7 Ei45・8 FcsJ・9 JJTM)。
- 10 人とも es_new の src などを 2bfa82393 にそろえて venv_new を作り直し、check_default は全部一致
  (air03 0・neos8 0・exp-1-500-5-5 9・qnet1 4・mik-250-20-75-4 5065・markshare_4_0 255209 ノード。cd1bf502f と同じ値)。
- FcsJ の行の commit 欄は worktree の HEAD (f70b6833b) になる (中身は 2bfa82393 のビルド)。
