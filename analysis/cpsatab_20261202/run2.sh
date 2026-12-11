#!/bin/bash
# 2 節: 部品を外す試し。11 問 × 種 1〜3 × 設定 × 4 ワーカー × 60 秒 → res2.jsonl (既定は res1.jsonl の 4 ワーカーの行、同じ機械)
# 途中から再開できる (one.py が済んだ行を飛ばす)。2 時間の上限で止まったら同じ命令を走らせ直す
cd "$(dirname "$0")"
P="comp07-2idx comp21-2idx splice1k1 supportcase6 neos-662469 nursesched-medium-hint03 square47 highschool1-aigio mzzv11 30n20b8 proteindesign122trx11p8"
I='ignore_subsolvers:'
declare -A C
C[nolns]='use_lns:false'
C[nocst]="${I}\"rnd_cst_lns\" ${I}\"graph_cst_lns\" ${I}\"graph_arc_lns\" ${I}\"graph_dec_lns\""
C[novar]="${I}\"rnd_var_lns\" ${I}\"graph_var_lns\""
C[nofjls]='use_feasibility_jump:false num_violation_ls:0'
C[lin0]='linearization_level:0'
C[lin2]='linearization_level:2'
C[nocore]="${I}\"core\""
C[nonolp]="${I}\"no_lp\""
for c in nolns nocst novar nofjls lin0 lin2 nocore nonolp; do
  for s in 1 2 3; do for p in $P; do python one.py res2.jsonl $p 4 $s 60 $c ${C[$c]}; done; done
done
